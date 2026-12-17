import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'eduforge-dev-key-change-in-prod'
    ASTRA_API_KEY = os.environ.get('ASTRA_API_KEY', '')
    ASTRA_API_URL = 'https://vvient.com/backend/v1/astra-core/chat/completions'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or f'sqlite:///{os.path.join(BASE_DIR, "eduforge.db")}'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    EXPORT_FOLDER = os.path.join(BASE_DIR, 'exports')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    SESSION_TIMEOUT_HOURS = 24
    MAX_CONTEXT_TOKENS = 20000
    EXPORT_URL_EXPIRY_MINUTES = 30
