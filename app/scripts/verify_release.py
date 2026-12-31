"""Exercise the built app through Gunicorn and production settings on localhost."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--full', action='store_true', help='Also exercise teacher/student and private attachments on port 8000')
    args = parser.parse_args()
    if args.full and args.port != 8000:
        parser.error('--full uses the container smoke port 8000')
    if not (ROOT / 'app/dist/index.html').is_file():
        parser.error('Build the frontend first: cd app && npm run build')
    with tempfile.TemporaryDirectory(prefix='kontur-release-') as tmp:
        env = os.environ.copy()
        env.update(KONTUR_ENV='production', KONTUR_DATA_DIR=tmp, KONTUR_DB=str(Path(tmp) / 'db.sqlite3'),
                   KONTUR_DEMO='0', KONTUR_HTTPS='1', KONTUR_PUBLIC_URL='https://kontur.example',
                   KONTUR_ALLOWED_HOSTS='kontur.example', KONTUR_CSRF_TRUSTED_ORIGINS='https://kontur.example',
                   KONTUR_TRUST_PROXY='1', KONTUR_TRUSTED_PROXIES='127.0.0.1/32')
        manage = [sys.executable, str(ROOT / 'app/backend/manage.py')]
        for command in [['migrate', '--noinput'], ['init_app'], ['check', '--deploy', '--fail-level', 'ERROR']]:
            run = subprocess.run(manage + command, env=env, capture_output=True, text=True)
            if run.returncode:
                raise RuntimeError(run.stdout + run.stderr)
        if (ROOT / 'app/backend/school/management/commands/seed_demo.py').exists():
            denied = subprocess.run(manage + ['seed_demo'], env=env, capture_output=True)
            assert denied.returncode != 0, 'Production allowed demo seeding'
        server = subprocess.Popen([sys.executable, '-m', 'gunicorn', '--chdir', str(ROOT / 'app/backend'),
            'config.wsgi:application', '--bind', f'127.0.0.1:{args.port}', '--workers', '1', '--threads', '4',
            '--access-logfile', '/dev/null', '--error-logfile', '/dev/null'], env=env)

        def request(path):
            return urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{args.port}{path}',
                headers={'Host': 'kontur.example', 'X-Forwarded-Proto': 'https'}), timeout=4)

        try:
            for _ in range(50):
                try:
                    request('/api/bootstrap').close()
                    break
                except OSError:
                    if server.poll() is not None:
                        raise RuntimeError('Gunicorn exited')
                    time.sleep(.1)
            else:
                raise RuntimeError('Gunicorn did not become ready')
            with request('/api/bootstrap') as result:
                data = json.load(result)
                assert data['user'] is None and data['demo_profiles'] == []
                assert all(data['dataset'][key] == [] for key in ['users', 'classes', 'catalog', 'reports'])
                assert 'no-store' in result.headers['Cache-Control']
            for path in ['/', '/manifest.webmanifest', '/sw.js', '/icons/icon-192.png', '/offline.html']:
                with request(path) as result:
                    assert result.status == 200 and result.headers['Content-Security-Policy']
            for path in ['/api/not-found', '/media/private.bin', '/../backend/config/settings.py']:
                try:
                    request(path)
                except urllib.error.HTTPError as error:
                    assert error.code == 404
                else:
                    raise AssertionError(path)
            if args.full:
                subprocess.run([sys.executable, str(ROOT / 'app/scripts/smoke_release.py')], env=env, check=True)
            print('PASS: production migrations, empty startup, demo disabled, Gunicorn, public-only static files, API no-store.')
            print('Local proxy-header simulation only: real Docker/Caddy/TLS still require deployment verification.')
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == '__main__':
    main()
