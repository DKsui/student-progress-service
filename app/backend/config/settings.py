"""Local development and explicitly configured HTTPS self-hosting settings."""
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import urlsplit
from django.core.exceptions import ImproperlyConfigured


def env_list(name, default=''):
    return [value.strip() for value in os.environ.get(name, default).split(',') if value.strip()]


BASE_DIR = Path(__file__).resolve().parents[1]
LOCAL_DIR = Path(os.environ.get('KONTUR_DATA_DIR', BASE_DIR / '.local'))
LOCAL_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
PRODUCTION = os.environ.get('KONTUR_ENV') == 'production'
PUBLIC_URL = os.environ.get('KONTUR_PUBLIC_URL', '').rstrip('/')
HTTPS = os.environ.get('KONTUR_HTTPS') == '1'
DEMO_MODE = os.environ.get('KONTUR_DEMO', '0') == '1'
ALLOWED_HOSTS = env_list('KONTUR_ALLOWED_HOSTS', '127.0.0.1,localhost,[::1]')
if 'test' in sys.argv:
    ALLOWED_HOSTS.append('testserver')
if PRODUCTION:
    url = urlsplit(PUBLIC_URL)
    if not HTTPS or url.scheme != 'https' or not url.netloc or url.path or url.query or url.fragment:
        raise ImproperlyConfigured('Production requires KONTUR_HTTPS=1 and an HTTPS KONTUR_PUBLIC_URL origin.')
    if '*' in ALLOWED_HOSTS or url.hostname not in ALLOWED_HOSTS:
        raise ImproperlyConfigured('KONTUR_ALLOWED_HOSTS must explicitly include the public hostname.')
    if DEMO_MODE:
        raise ImproperlyConfigured('Demo accounts are disabled in production.')

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    secret_path = LOCAL_DIR / 'secret.key'
    if not secret_path.exists():
        try:
            fd = os.open(secret_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, 'w') as stream:
                stream.write(secrets.token_urlsafe(64))
        except FileExistsError:
            pass
    SECRET_KEY = secret_path.read_text()
if PRODUCTION and len(SECRET_KEY) < 50:
    raise ImproperlyConfigured('DJANGO_SECRET_KEY must contain at least 50 characters.')
DEBUG = False
ROOT_URLCONF = 'config.urls'
INSTALLED_APPS = ['django.contrib.auth', 'django.contrib.contenttypes',
                  'django.contrib.sessions', 'school']
MIDDLEWARE = ['school.security.TrustedProxyMiddleware',
              'django.middleware.security.SecurityMiddleware',
              'school.security.SecurityHeadersMiddleware',
              'django.contrib.sessions.middleware.SessionMiddleware',
              'django.middleware.common.CommonMiddleware',
              'django.middleware.csrf.CsrfViewMiddleware',
              'django.contrib.auth.middleware.AuthenticationMiddleware',
              'school.security.DemoIsolationMiddleware',
              'django.middleware.clickjacking.XFrameOptionsMiddleware']
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3',
    'NAME': os.environ.get('KONTUR_DB', str(LOCAL_DIR / 'db.sqlite3')),
    'OPTIONS': {'timeout': 20, 'transaction_mode': 'IMMEDIATE'}}}
AUTH_USER_MODEL = 'school.User'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 15}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
LANGUAGE_CODE = 'ru-ru'
TIME_ZONE = 'Europe/Moscow'
USE_TZ = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SECURE = HTTPS
CSRF_TRUSTED_ORIGINS = env_list('KONTUR_CSRF_TRUSTED_ORIGINS', PUBLIC_URL if PRODUCTION else '')
CSRF_FAILURE_VIEW = 'school.views.csrf_failure'
SECURE_SSL_REDIRECT = HTTPS
SECURE_HSTS_SECONDS = 31536000 if HTTPS else 0
# An operator must audit every subdomain before opting into these policies.
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'no-referrer'
X_FRAME_OPTIONS = 'DENY'
TRUST_PROXY = os.environ.get('KONTUR_TRUST_PROXY') == '1'
TRUSTED_PROXIES = env_list('KONTUR_TRUSTED_PROXIES', '127.0.0.1/32,::1/128')
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https') if TRUST_PROXY else None
USE_X_FORWARDED_HOST = False
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
MAX_USERS = int(os.environ.get('KONTUR_MAX_USERS', '1000'))
UPLOAD_TOTAL_BYTES = int(os.environ.get('KONTUR_UPLOAD_TOTAL_MB', '2048')) * 1024 * 1024
UPLOAD_MIN_FREE_BYTES = int(os.environ.get('KONTUR_MIN_FREE_MB', '512')) * 1024 * 1024
if min(MAX_USERS, UPLOAD_TOTAL_BYTES, UPLOAD_MIN_FREE_BYTES) <= 0:
    raise ImproperlyConfigured('User and storage limits must be positive.')
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
FILE_UPLOAD_HANDLERS = ['school.uploads.LimitedUploadHandler',
    'django.core.files.uploadhandler.MemoryFileUploadHandler',
    'django.core.files.uploadhandler.TemporaryFileUploadHandler']
DATA_UPLOAD_MAX_NUMBER_FILES = 1
DATA_UPLOAD_MAX_NUMBER_FIELDS = 100
MEDIA_ROOT = LOCAL_DIR / 'uploads'
# No public MEDIA_URL: attachments are streamed through an authorized API route.
FILE_UPLOAD_PERMISSIONS = 0o600
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o700
PASSWORD_RESET_TIMEOUT = 60 * 60
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', '1') == '1'
EMAIL_USE_SSL = os.environ.get('EMAIL_USE_SSL', '0') == '1'
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', '')
PASSWORD_RESET_AVAILABLE = bool(EMAIL_HOST and DEFAULT_FROM_EMAIL and PUBLIC_URL)
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured('Choose either EMAIL_USE_TLS or EMAIL_USE_SSL, not both.')
sys.path.insert(0, str(BASE_DIR.parents[1] / 'src'))
