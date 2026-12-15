"""Настройки приложения."""
import os
import secrets

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'doc', 'docx'}
MAX_CONTENT_LENGTH = 10 * 1024 * 1024   # 10 МБ


def cheie_secreta():
    """SECRET_KEY из переменной окружения; если не задан - создаётся один раз и хранится в файле .secret_key
    (он в .gitignore, поэтому в репозиторий не попадает)."""
    k = os.environ.get('SECRET_KEY', '').strip()
    if k:
        return k
    cale = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.secret_key')
    try:
        with open(cale, encoding='utf-8') as f:
            k = f.read().strip()
        if k:
            return k
    except OSError:
        pass
    k = secrets.token_hex(32)
    try:
        with open(cale, 'w', encoding='utf-8') as f:
            f.write(k)
    except OSError:
        pass
    return k
