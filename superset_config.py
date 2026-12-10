"""Изолированная конфигурация Superset команды 27, доступного через SSH."""

from pathlib import Path

STATE = Path(__file__).resolve().parent / '.runtime'
SECRET_KEY = (STATE / 'secret.key').read_text().strip()
SQLALCHEMY_DATABASE_URI = 'sqlite:///' + str(STATE / 'metadata.db')
SQLALCHEMY_ENGINE_OPTIONS = {'connect_args': {'timeout': 30}}
WTF_CSRF_ENABLED = True
AUTH_ROLE_PUBLIC = 'Public'
PUBLIC_ROLE_LIKE = 'Gamma'
TALISMAN_CONFIG = {'force_https': False,
                  'session_cookie_secure': False,
                  'content_security_policy_nonce_in': ['script-src'],
                  'content_security_policy': {
    'base-uri': ["'self'"],
    'default-src': ["'self'"],
    'img-src': ["'self'", 'data:', 'blob:'],
    'worker-src': ["'self'", 'blob:'],
    'connect-src': ["'self'", 'https://api.mapbox.com', 'https://events.mapbox.com'],
    'object-src': ["'none'"],
    'style-src': ["'self'", "'unsafe-inline'"],
    'script-src': ["'self'", "'strict-dynamic'"],
}}
SESSION_COOKIE_SECURE = False  # HTTP только на loopback внутри SSH-туннеля.
ENABLE_PROXY_FIX = False
FEATURE_FLAGS = {'DASHBOARD_RBAC': False, 'ENABLE_TEMPLATE_PROCESSING': False}
CACHE_CONFIG = {'CACHE_TYPE': 'SimpleCache', 'CACHE_DEFAULT_TIMEOUT': 60}
DATA_CACHE_CONFIG = {'CACHE_TYPE': 'SimpleCache', 'CACHE_DEFAULT_TIMEOUT': 60}
FILTER_STATE_CACHE_CONFIG = {'CACHE_TYPE': 'FileSystemCache', 'CACHE_DIR': str(STATE / 'filter-cache'), 'CACHE_DEFAULT_TIMEOUT': 86400}
EXPLORE_FORM_DATA_CACHE_CONFIG = {'CACHE_TYPE': 'FileSystemCache', 'CACHE_DIR': str(STATE / 'explore-cache'), 'CACHE_DEFAULT_TIMEOUT': 86400}
SQLLAB_TIMEOUT = 60
SUPERSET_WEBSERVER_TIMEOUT = 120
