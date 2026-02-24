import asyncio
import logging
import os
from typing import Dict, Any, Optional
from datetime import datetime

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.enums import ParseMode
from dotenv import load_dotenv

from mail_service import MailService
from mail_tm_service import MailTMService
from database import Database

# Загрузка переменных окружения
load_dotenv()

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Инициализация бота и диспетчера
bot = Bot(token=os.getenv('BOT_TOKEN'))
dp = Dispatcher()

# Инициализация сервисов
mail_service = MailService()
mail_tm_service = MailTMService()
db = Database(db_path=os.getenv('DATABASE_PATH', 'bot.db'))

# Словарь для отслеживания задач проверки почты
checking_tasks: Dict[int, asyncio.Task] = {}

def get_main_keyboard() -> InlineKeyboardMarkup:
    """Создает основную клавиатуру бота"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📧 Сгенерировать почту", callback_data="generate_email"),
            InlineKeyboardButton(text="📬 Проверить почту", callback_data="check_mail")
        ],
        [
            InlineKeyboardButton(text="🗑️ Удалить ящик", callback_data="delete_mailbox")
        ]
    ])
    return keyboard

@dp.message(Command("start"))
async def cmd_start(message: Message):
    """Обработчик команды /start"""
    await message.answer(
        "👋 Добро пожаловать в Telegram-бот для работы с временной почтой!\n\n"
        "С помощью этого бота вы можете:\n"
        "• 📧 Создавать временные email адреса\n"
        "• 📬 Получать входящие письма\n"
        "• 📎 Скачивать вложения\n\n"
        "Нажмите на кнопку ниже для начала работы:",
        reply_markup=get_main_keyboard()
    )

@dp.message(Command("new"))
async def cmd_new(message: Message):
    """Обработчик команды /new"""
    await generate_email(message)

@dp.callback_query(F.data == "generate_email")
async def generate_email(callback: CallbackQuery):
    """Генерирует новый email адрес"""
    user_id = callback.from_user.id
    
    try:
        # Останавливаем предыдущую задачу проверки, если она есть
        if user_id in checking_tasks:
            checking_tasks[user_id].cancel()
            del checking_tasks[user_id]
        
        # Создаем аккаунт через MailTM
        account = await mail_tm_service.create_account()
        
        if not account:
            await callback.message.answer(
                "❌ Не удалось создать почтовый ящик. Попробуйте еще раз.",
                reply_markup=get_main_keyboard()
            )
            return
        
        email = account['email']
        token = account['token']
        
        # Сохраняем данные в базу
        await db.set_user_email(user_id, email)
        await db.save_user_token(user_id, token)
        
        await callback.message.answer(
            f"✅ Ваш временный email адрес:\n\n"
            f"📧 `{email}`\n\n"
            f"Теперь вы можете использовать этот адрес для регистрации на сайтах. "
            f"Бот будет автоматически проверять входящие письма каждые 5 секунд.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_main_keyboard()
        )
        
        # Запускаем задачу проверки почты
        await start_mail_checking(user_id)
        
    except Exception as e:
        logger.error(f"Error generating email: {e}")
        await callback.message.answer(
            "❌ Произошла ошибка при генерации email. Попробуйте еще раз.",
            reply_markup=get_main_keyboard()
        )
    
    await callback.answer()

@dp.callback_query(F.data == "check_mail")
async def manual_check_mail(callback: CallbackQuery):
    """Ручная проверка почты"""
    user_id = callback.from_user.id
    await check_and_notify_user(user_id)
    await callback.answer()

@dp.callback_query(F.data == "delete_mailbox")
async def delete_mailbox(callback: CallbackQuery):
    """Удаляет текущий почтовый ящик"""
    user_id = callback.from_user.id
    
    try:
        # Останавливаем задачу проверки
        if user_id in checking_tasks:
            checking_tasks[user_id].cancel()
            del checking_tasks[user_id]
        
        # Удаляем email из базы данных
        await db.clear_user_email(user_id)
        
        await callback.message.answer(
            "🗑️ Ваш почтовый ящик удален.\n\n"
            "Вы можете создать новый, нажав кнопку 'Сгенерировать почту'.",
            reply_markup=get_main_keyboard()
        )
        
    except Exception as e:
        logger.error(f"Error deleting mailbox: {e}")
        await callback.message.answer(
            "❌ Произошла ошибка при удалении ящика. Попробуйте еще раз.",
            reply_markup=get_main_keyboard()
        )
    
    await callback.answer()

async def start_mail_checking(user_id: int):
    """Запускает фоновую задачу проверки почты"""
    if user_id in checking_tasks:
        return
    
    task = asyncio.create_task(mail_checking_loop(user_id))
    checking_tasks[user_id] = task

async def mail_checking_loop(user_id: int):
    """Цикл проверки почты"""
    while True:
        try:
            await check_and_notify_user(user_id)
            await asyncio.sleep(5)  # Проверка каждые 5 секунд
        except asyncio.CancelledError:
            logger.info(f"Mail checking stopped for user {user_id}")
            break
        except Exception as e:
            logger.error(f"Error in mail checking loop: {e}")
            await asyncio.sleep(10)  # Ждем дольше при ошибке

async def check_and_notify_user(user_id: int):
    """Проверяет почту и уведомляет пользователя о новых сообщениях"""
    try:
        # Получаем токен пользователя
        token = await db.get_user_token(user_id)
        if not token:
            return
        
        # Проверяем сообщения через MailTM
        messages = await mail_tm_service.get_messages(token)
        
        if not messages:
            return
        
        # Получаем ID уже сохраненных сообщений
        saved_message_ids = await db.get_saved_message_ids(user_id)
        
        # Обрабатываем новые сообщения
        for message_info in messages:
            message_id = message_info.get('id')
            
            if str(message_id) not in saved_message_ids:
                # Получаем полное содержание сообщения
                full_message = await mail_tm_service.get_message(str(message_id), token)
                
                if full_message:
                    # Очищаем тело сообщения от HTML
                    clean_body = mail_tm_service.clean_html(full_message.get('text', '') or full_message.get('html', ''))
                    
                    # Сохраняем сообщение в базу
                    message_data = {
                        'id': message_id,
                        'from': full_message.get('from', {}).get('address', 'Unknown'),
                        'subject': full_message.get('subject', 'No subject'),
                        'body': clean_body
                    }
                    await db.save_message(user_id, message_data)
                    
                    # Формируем сообщение для пользователя
                    text = (
                        f"📬 Новое письмо!\n\n"
                        f"📤 От: {message_data['from']}\n"
                        f"📝 Тема: {message_data['subject']}\n\n"
                        f"📄 Текст:\n{clean_body[:1000]}{'...' if len(clean_body) > 1000 else ''}"
                    )
                    
                    # Отправляем сообщение пользователю
                    try:
                        await bot.send_message(
                            user_id,
                            text,
                            reply_markup=get_main_keyboard()
                        )
                    
                    except Exception as e:
                        logger.error(f"Error sending message to user {user_id}: {e}")
        
        # Обновляем время последней проверки
        await db.update_last_checked(user_id)
        
    except Exception as e:
        logger.error(f"Error checking mail for user {user_id}: {e}")

async def main():
    """Основная функция"""
    # Инициализируем базу данных
    await db.init_db()
    
    # Запускаем бота
    logger.info("Starting bot...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Bot error: {e}")