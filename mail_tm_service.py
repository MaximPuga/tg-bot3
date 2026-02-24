import httpx
import asyncio
from typing import List, Dict, Optional, Any
from bs4 import BeautifulSoup
import re
import logging
import random
import string

logger = logging.getLogger(__name__)

class MailTMService:
    def __init__(self):
        self.base_url = "https://api.mail.tm"
        self.session = None
        
    async def get_session(self):
        """Получает сессию для работы с API"""
        if not self.session:
            self.session = httpx.AsyncClient(
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
            )
        return self.session
    
    async def get_domains(self) -> List[str]:
        """Получает доступные домены"""
        try:
            session = await self.get_session()
            response = await session.get(f"{self.base_url}/domains")
            response.raise_for_status()
            domains_data = response.json()
            return [domain['domain'] for domain in domains_data['hydra:member']]
        except Exception as e:
            logger.error(f"Error getting domains: {e}")
            # Возвращаем домены по умолчанию
            return ["mail.tm", "maroof.cc", "kzccv.com"]
    
    async def create_account(self) -> Optional[Dict[str, Any]]:
        """Создает новый аккаунт"""
        try:
            domains = await self.get_domains()
            if not domains:
                return None
                
            domain = random.choice(domains)
            username = ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))
            email = f"{username}@{domain}"
            password = ''.join(random.choices(string.ascii_letters + string.digits, k=12))
            
            session = await self.get_session()
            
            # Создаем аккаунт
            account_data = {
                "address": email,
                "password": password
            }
            
            response = await session.post(
                f"{self.base_url}/accounts",
                json=account_data
            )
            response.raise_for_status()
            
            # Получаем JWT токен
            auth_data = {
                "address": email,
                "password": password
            }
            
            auth_response = await session.post(
                f"{self.base_url}/token",
                json=auth_data
            )
            auth_response.raise_for_status()
            
            token_data = auth_response.json()
            
            return {
                "email": email,
                "password": password,
                "token": token_data.get('token'),
                "id": token_data.get('id')
            }
            
        except Exception as e:
            logger.error(f"Error creating account: {e}")
            return None
    
    async def get_messages(self, token: str) -> List[Dict[str, Any]]:
        """Получает список сообщений"""
        try:
            session = await self.get_session()
            response = await session.get(
                f"{self.base_url}/messages",
                headers={'Authorization': f'Bearer {token}'}
            )
            response.raise_for_status()
            data = response.json()
            return data.get('hydra:member', [])
        except Exception as e:
            logger.error(f"Error getting messages: {e}")
            return []
    
    async def get_message(self, message_id: str, token: str) -> Optional[Dict[str, Any]]:
        """Получает полное содержание сообщения"""
        try:
            session = await self.get_session()
            response = await session.get(
                f"{self.base_url}/messages/{message_id}",
                headers={'Authorization': f'Bearer {token}'}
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
        
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            for script in soup(["script", "style"]):
                script.decompose()
            text = soup.get_text()
            text = re.sub(r'\s+', ' ', text).strip()
            return text
        except:
            return html_content
    
    async def close(self):
        """Закрывает сессию"""
        if self.session:
            await self.session.aclose()
            self.session = None
