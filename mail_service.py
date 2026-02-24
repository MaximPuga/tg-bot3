import httpx
import asyncio
from typing import List, Dict, Optional, Any
from bs4 import BeautifulSoup
import re
import logging

logger = logging.getLogger(__name__)

class MailService:
    def __init__(self):
        self.base_url = "https://www.1secmail.com/api/v1"
        self.alternative_url = "https://api.mail.tm"
        
    async def generate_random_email(self, count: int = 1) -> List[str]:
        """Генерирует случайные email адреса"""
        # Пробуем сначала основной API
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.base_url}?action=genRandomMailbox&count={count}",
                    timeout=10.0
                )
                response.raise_for_status()
                return response.json()
        except Exception as e:
            logger.warning(f"Primary API failed: {e}")
            
        # Если основной API не работает, генерируем email вручную
        import random
        import string
        domains = ["1secmail.com", "1secmail.org", "1secmail.net"]
        emails = []
        
        for _ in range(count):
            login = ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))
            domain = random.choice(domains)
            emails.append(f"{login}@{domain}")
        
        return emails
    
    async def check_messages(self, login: str, domain: str) -> List[Dict[str, Any]]:
        """Проверяет входящие сообщения для указанного email"""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.base_url}?action=getMessages&login={login}&domain={domain}"
                )
                response.raise_for_status()
                return response.json()
        except Exception as e:
            logger.error(f"Error checking messages: {e}")
            return []
    
    async def get_message(self, login: str, domain: str, message_id: int) -> Optional[Dict[str, Any]]:
        """Получает полное содержание сообщения"""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.base_url}?action=readMessage&login={login}&domain={domain}&id={message_id}"
                )
                response.raise_for_status()
                return response.json()
        except Exception as e:
            logger.error(f"Error getting message: {e}")
            return None
    
    def clean_html(self, html_content: str) -> str:
        """Очищает HTML от тегов и форматирует текст"""
        if not html_content:
            return ""
        
        # Используем BeautifulSoup для очистки HTML
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # Удаляем скрипты и стили
        for script in soup(["script", "style"]):
            script.decompose()
        
        # Получаем текст
        text = soup.get_text()
        
        # Удаляем лишние пробелы и переносы строк
        text = re.sub(r'\s+', ' ', text).strip()
        
        return text
    
    def parse_email_address(self, email: str) -> tuple:
        """Разделяет email на login и domain"""
        try:
            login, domain = email.split('@')
            return login, domain
        except ValueError:
            raise ValueError("Invalid email format")
    
    async def download_attachment(self, login: str, domain: str, message_id: int, filename: str) -> Optional[bytes]:
        """Скачивает вложение из письма"""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.base_url}?action=download&login={login}&domain={domain}&id={message_id}&file={filename}"
                )
                response.raise_for_status()
                return response.content
        except Exception as e:
            logger.error(f"Error downloading attachment: {e}")
            return None
