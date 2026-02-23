import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'your-secret-key-here'
    # Prefer DATABASE_URL (Supabase/Postgres in production). Fallback to SQLite for local dev.
    _db_url = os.environ.get('DATABASE_URL')
    if _db_url and _db_url.startswith('postgres://'):
        # SQLAlchemy expects postgresql://
        _db_url = _db_url.replace('postgres://', 'postgresql://', 1)
    # On Vercel, project filesystem is read-only. Use /tmp if no DATABASE_URL.
    if _db_url:
        SQLALCHEMY_DATABASE_URI = _db_url
    elif os.environ.get('VERCEL') == '1':
        SQLALCHEMY_DATABASE_URI = 'sqlite:////tmp/database.db'
    else:
        SQLALCHEMY_DATABASE_URI = 'sqlite:///database.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True
    }
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size
