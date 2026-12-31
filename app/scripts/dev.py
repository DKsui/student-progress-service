"""Одна команда запускает Django API и Vite; --isolated создаёт временную тестовую БД."""
import argparse
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

APP = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--port', type=int, default=5173)
parser.add_argument('--api-port', type=int, default=8001)
parser.add_argument('--isolated', action='store_true')
parser.add_argument('--preview', action='store_true')
parser.add_argument('--demo', action='store_true', help='Явно включить учебные профили и банк работ')
parser.add_argument('--empty', action='store_true', help='Пустая временная база с --isolated вместо демо')
args = parser.parse_args()
if args.empty and (not args.isolated or args.demo):
    parser.error('--empty применяется только с --isolated и без --demo')
python = APP.parent / '.venv/bin/python'
python = str(python) if python.exists() else sys.executable
env = os.environ.copy()
env['KONTUR_API_PORT'] = str(args.api_port)
env['KONTUR_DEMO'] = '1' if args.demo or (args.isolated and not args.empty) else '0'
if env.get('KONTUR_ENV') != 'production':
    env['KONTUR_CSRF_TRUSTED_ORIGINS'] = f'http://127.0.0.1:{args.port},http://localhost:{args.port}'
children = []
temporary = None


def interrupt(*_):
    raise KeyboardInterrupt


try:
    for port in (args.port, args.api_port):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(('127.0.0.1', port))
            except OSError:
                raise SystemExit(f'Порт {port} занят. Остановите предыдущий сервер (Ctrl+C).')
    if args.isolated:
        temporary = tempfile.TemporaryDirectory(prefix='kontur-e2e-')
        env['KONTUR_DB'] = str(Path(temporary.name) / 'test.sqlite3')
        env['KONTUR_DATA_DIR'] = temporary.name
    manage = [python, str(APP / 'backend/manage.py')]
    subprocess.run(manage + ['migrate', '--noinput'], env=env, check=True)
    subprocess.run(manage + ['init_app'], env=env, check=True)
    if env['KONTUR_DEMO'] == '1':
        subprocess.run(manage + ['seed_demo'], env=env, check=True)
    children.append(subprocess.Popen(manage + ['runserver', f'127.0.0.1:{args.api_port}', '--noreload'], env=env))
    for _ in range(100):
        try:
            urllib.request.urlopen(f'http://127.0.0.1:{args.api_port}/api/bootstrap', timeout=.5).close()
            break
        except OSError:
            if children[0].poll() is not None:
                raise SystemExit('Не удалось запустить API.')
            time.sleep(.1)
    else:
        raise SystemExit('API не ответил вовремя.')
    vite = [str(APP / 'node_modules/.bin/vite')]
    if args.preview:
        vite.append('preview')
    vite += ['--host', '127.0.0.1', '--port', str(args.port)]
    if args.isolated:
        vite.append('--bypass-lock')
    children.append(subprocess.Popen(vite, cwd=APP, env=env))
    signal.signal(signal.SIGTERM, interrupt)
    while all(child.poll() is None for child in children):
        time.sleep(.25)
except KeyboardInterrupt:
    pass
finally:
    for child in reversed(children):
        if child.poll() is None:
            child.terminate()
    for child in children:
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
    if temporary:
        temporary.cleanup()
