"""
图书馆管理系统配置文件
"""
import os
from datetime import timedelta

class Config:
    """基础配置"""
    # 基础路径
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    
    # 密钥配置 — 优先从环境变量读取，其次从持久化文件，最后自动生成并保存
    _KEY_FILE = os.path.join(BASE_DIR, ".secret_key")
    _env_key = os.environ.get("SECRET_KEY")
    if _env_key:
        SECRET_KEY = _env_key
    elif os.path.exists(_KEY_FILE):
        with open(_KEY_FILE, "r") as _f:
            SECRET_KEY = _f.read().strip()
    else:
        SECRET_KEY = os.urandom(32).hex()
        with open(_KEY_FILE, "w") as _f:
            _f.write(SECRET_KEY)
    
    # 数据库配置
    DB_PATH = os.path.join(BASE_DIR, "library.db")
    
    # 文件上传配置
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "bmp"}
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8MB
    
    # 会话配置
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_SECURE = False  # 生产环境设为True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    
    # 日志配置
    LOG_LEVEL = "INFO"
    LOG_FILE = os.path.join(BASE_DIR, "app.log")
    
    # 安全配置
    CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None
    
    # 分页配置
    ITEMS_PER_PAGE = 20
    
    # 默认系统设置
    DEFAULT_LIBRARY_NAME = "智慧图书馆管理系统"
    DEFAULT_BORROW_DAYS = 30
    DEFAULT_RENEW_TIMES = 1
    DEFAULT_FINE_PER_DAY = 0.5
    DEFAULT_MAX_BORROW = 5

class DevelopmentConfig(Config):
    """开发环境配置"""
    DEBUG = True
    TESTING = False
    LOG_LEVEL = "DEBUG"

class ProductionConfig(Config):
    """生产环境配置"""
    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = True
    LOG_LEVEL = "WARNING"

class TestingConfig(Config):
    """测试环境配置"""
    TESTING = True
    DB_PATH = ":memory:"  # 使用内存数据库
    WTF_CSRF_ENABLED = False

# 配置字典
config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}

def get_config(env=None):
    """获取配置对象"""
    if env is None:
        env = os.environ.get('FLASK_ENV', 'default')
    return config.get(env, config['default'])