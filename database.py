import aiosqlite
import logging
from typing import Optional, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)

class Database:
    def __init__(self, db_path: str = "bot.db"):
        self.db_path = db_path
        
    async def init_db(self):
        """Инициализирует базу данных"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    email_login TEXT,
                    email_domain TEXT,
                    full_email TEXT,
                    token TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_checked TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            await db.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    message_id TEXT,
                    sender TEXT,
                    subject TEXT,
                    body TEXT,
                    received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                )
            """)
            
            await db.commit()
            logger.info("Database initialized successfully")
    
    async def set_user_email(self, user_id: int, email: str):
        """Устанавливает email для пользователя"""
        try:
            login, domain = email.split('@')
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("""
                    INSERT OR REPLACE INTO users (user_id, email_login, email_domain, full_email)
                    VALUES (?, ?, ?, ?)
                """, (user_id, login, domain, email))
                await db.commit()
                logger.info(f"Set email {email} for user {user_id}")
        except Exception as e:
            logger.error(f"Error setting user email: {e}")
    
    async def get_user_email(self, user_id: int) -> Optional[str]:
        """Получает email пользователя"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT full_email FROM users WHERE user_id = ?", (user_id,)
            ) as cursor:
                result = await cursor.fetchone()
                return result[0] if result else None
    
    async def get_user_email_parts(self, user_id: int) -> Optional[tuple]:
        """Получает login и domain пользователя"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT email_login, email_domain FROM users WHERE user_id = ?", (user_id,)
            ) as cursor:
                result = await cursor.fetchone()
                return result if result else None
    
    async def clear_user_email(self, user_id: int):
        """Удаляет email пользователя"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
            await db.execute("DELETE FROM messages WHERE user_id = ?", (user_id,))
            await db.commit()
            logger.info(f"Cleared email for user {user_id}")
    
    async def save_message(self, user_id: int, message_data: Dict[str, Any]):
        """Сохраняет сообщение в базу данных"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT OR IGNORE INTO messages 
                (user_id, message_id, sender, subject, body)
                VALUES (?, ?, ?, ?, ?)
            """, (
                user_id,
                str(message_data.get('id', '')),
                str(message_data.get('from', '')),
                str(message_data.get('subject', '')),
                str(message_data.get('body', ''))
            ))
            await db.commit()
    
    async def get_saved_message_ids(self, user_id: int) -> set:
        """Получает ID сохраненных сообщений"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT message_id FROM messages WHERE user_id = ?", (user_id,)
            ) as cursor:
                result = await cursor.fetchall()
                return {row[0] for row in result}
    
    async def save_user_token(self, user_id: int, token: str):
        """Сохраняет токен пользователя"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE users SET token = ? WHERE user_id = ?
            """, (token, user_id))
            await db.commit()
    
    async def get_user_token(self, user_id: int) -> Optional[str]:
        """Получает токен пользователя"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT token FROM users WHERE user_id = ?", (user_id,)
            ) as cursor:
                result = await cursor.fetchone()
                return result[0] if result else None
    
    async def update_last_checked(self, user_id: int):
        """Обновляет время последней проверки"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE users SET last_checked = CURRENT_TIMESTAMP WHERE user_id = ?",
                (user_id,)
            )
            await db.commit()
