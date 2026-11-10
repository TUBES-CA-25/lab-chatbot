"""
Konfigurasi aplikasi chatbot.
Nilai bisa di-override lewat environment variable atau file .env
"""
import os
from datetime import timedelta

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv opsional
    pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _env_bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# Flask Configuration
DEBUG = _env_bool('FLASK_DEBUG', False)
TESTING = _env_bool('FLASK_TESTING', False)
SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
SESSION_LIFETIME = timedelta(hours=int(os.getenv('SESSION_LIFETIME', '1')))
HOST = os.getenv('HOST', '127.0.0.1')
PORT = int(os.getenv('PORT', '5000'))

# Chatbot Configuration
# Ambang kemiripan (0-100) agar sebuah kata dianggap typo dari keyword, mis. "jadwl" -> "jadwal"
FUZZY_THRESHOLD = int(os.getenv('FUZZY_THRESHOLD', '85'))
MAX_INPUT_LENGTH = int(os.getenv('MAX_INPUT_LENGTH', '500'))
MAX_CONVERSATION_HISTORY = int(os.getenv('MAX_HISTORY', '100'))
# Path relatif dihitung dari folder proyek, bukan dari folder tempat app dijalankan
KB_FILE = os.path.join(BASE_DIR, os.getenv('KB_FILE', 'knowledge_base.json'))

# Logging Configuration
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO').upper()
LOG_DIR = os.getenv('LOG_DIR', os.path.join(BASE_DIR, 'logs'))
LOG_FILE = os.getenv('LOG_FILE', 'chatbot.log')

# Rate limiting
RATE_LIMIT_ENABLED = _env_bool('RATE_LIMIT', True)
MAX_REQUESTS_PER_MINUTE = int(os.getenv('MAX_REQUESTS', '30'))
