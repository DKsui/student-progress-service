"""Exercise the built production container over its private loopback HTTP port.

Run only against a fresh disposable container; this creates synthetic accounts.
The forwarded HTTPS headers emulate the trusted TLS proxy, not a public HTTP app.
"""
import http.client
import json
import re
import time
from http.cookies import SimpleCookie


class Session:
    def __init__(self):
        self.cookies = {}
        self.csrf = ''

    def request(self, method, path, body=None, content_type='application/json', headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', 8000, timeout=10)
        request_headers = {'Host': 'kontur.example', 'X-Forwarded-Proto': 'https',
                           'Origin': 'https://kontur.example', 'X-Real-IP': '192.0.2.10'}
        if self.cookies:
            request_headers['Cookie'] = '; '.join(f'{key}={value}' for key, value in self.cookies.items())
        if self.csrf:
            request_headers['X-CSRFToken'] = self.csrf
        if body is not None:
            request_headers['Content-Type'] = content_type
            if content_type == 'application/json':
                body = json.dumps(body).encode()
        request_headers.update(headers or {})
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        payload = response.read()
        response_headers = dict(response.getheaders())
        for header, value in response.getheaders():
            if header.lower() == 'set-cookie':
                cookie = SimpleCookie(value)
                for key, morsel in cookie.items():
                    if morsel['max-age'] == '0':
                        self.cookies.pop(key, None)
                    else:
                        assert morsel['secure'], 'Production session/CSRF cookies must be Secure'
                        self.cookies[key] = morsel.value
        connection.close()
        return response.status, payload, response_headers

    def api(self, path, body=None):
        status, payload, _ = self.request('GET' if body is None else 'POST', '/api/' + path, body)
        assert status == 200, f'{path}: expected 200, got {status}: {payload[:300]!r}'
        data = json.loads(payload)
        if 'csrf' in data:
            self.csrf = data['csrf']
        return data


def main():
    anonymous = Session()
    for attempt in range(60):
        try:
            if anonymous.request('GET', '/api/bootstrap')[0] == 200:
                break
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(1)
    else:
        raise AssertionError('Production container did not become ready in 60 seconds')

    first = anonymous.api('bootstrap')
    assert first['user'] is None and not first['demo_profiles']
    assert all(not first['dataset'][key] for key in ['users', 'classes', 'memberships', 'reports', 'catalog'])
    assert first['dataset']['subjects'], 'Fresh installation needs reference subjects'
    status, page, headers = anonymous.request('GET', '/')
    assert status == 200 and b'<html' in page
    assert headers.get('X-Content-Type-Options') == 'nosniff'
    assert 'frame-ancestors' in headers.get('Content-Security-Policy', '')
    asset_urls = re.findall(r'(?:src|href)="((?:\./|/)?assets/[^\"]+)"', page.decode())
    assert asset_urls, 'Built HTML must reference compiled assets'
    for url in asset_urls:
        assert anonymous.request('GET', '/' + url.removeprefix('./').lstrip('/'))[0] == 200
    status, manifest, _ = anonymous.request('GET', '/manifest.webmanifest')
    assert status == 200
    manifest = json.loads(manifest)
    assert manifest['display'] == 'standalone' and manifest['icons']
    for icon in manifest['icons']:
        assert anonymous.request('GET', '/' + icon['src'].removeprefix('./').lstrip('/'))[0] == 200
    assert anonymous.request('GET', '/sw.js')[0] == 200
    for private_path in ['/api/missing', '/media/missing', '/.env', '/secret.key', '/db.sqlite3']:
        assert anonymous.request('GET', private_path)[0] == 404

    teacher, student = Session(), Session()
    teacher.api('bootstrap')
    teacher.api('register', {'email': 'teacher@release.example', 'password': 'RiverGardenLantern62!',
                            'role': 'teacher', 'first_name': 'Учитель', 'last_name': 'Проверка'})
    teacher_data = teacher.api('bootstrap')
    assert teacher_data['dataset']['catalog'] == [], 'Default release must not seed demo works'
    classroom = teacher.api('classes', {'name': 'Проверка релиза', 'subject_id': 'math'})
    assert len(classroom['invite_code']) == 32
    work = teacher.api('tests', {'title': 'Доли', 'topic': 'Дроби', 'subject_id': 'math',
                               'description': 'Посмотрите материал и ответьте.',
                               'questions': [{'title': 'Половина от восьми?', 'options': [
                                   {'id': 'a', 'text': '4'}, {'id': 'b', 'text': '3'}], 'correct_option': 'a'}]})
    # Generate a tiny valid image using the same installed image library as the runtime.
    import io
    from PIL import Image
    image = io.BytesIO()
    Image.new('RGB', (4, 4), 'green').save(image, 'PNG')
    boundary = 'KonturReleaseSmokeBoundary'
    multipart = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="material.png"\r\n'
                 'Content-Type: image/png\r\n\r\n').encode() + image.getvalue() + f'\r\n--{boundary}--\r\n'.encode()
    status, attachment, _ = teacher.request('POST', f'/api/tests/{work["id"]}/attachments', multipart,
                                          f'multipart/form-data; boundary={boundary}')
    assert status == 200, f'Material upload returned {status}'
    attachment = json.loads(attachment)
    assert anonymous.request('GET', attachment['url'])[0] == 401
    student.api('bootstrap')
    student.api('register', {'email': 'student@release.example', 'password': 'MapleOrbitWindow73!',
                            'role': 'student', 'first_name': 'Ученик', 'last_name': 'Проверка',
                            'invite_code': classroom['invite_code']})
    student.api('bootstrap')
    assert student.request('GET', attachment['url'])[0] == 404
    assert teacher.api('assign', {'test_id': work['id'], 'class_id': classroom['id']})['created'] == 1
    assigned = student.api('bootstrap')['dataset']['reports'][0]['tests'][0]
    assert assigned['attachments'][0]['id'] == attachment['id']
    assert 'correct_option' not in json.dumps(assigned)
    assert student.request('GET', attachment['url'])[0] == 200
    status, fragment, _ = student.request('GET', attachment['url'], headers={'Range': 'bytes=0-7'})
    assert status == 206 and fragment == b'\x89PNG\r\n\x1a\n'
    attempt = student.api(f'work/{assigned["assignment_id"]}/start', {})
    student.api(f'attempt/{attempt["id"]}/submit', {'answers': {assigned['tasks'][0]['id']: 'a'}})
    report = teacher.api('bootstrap')['dataset']['reports'][0]
    assert report['progress']['tests_completed'] == 1
    assert report['tests'][0]['tasks_correct'] == 1
    student.api('logout', {})
    assert student.request('GET', attachment['url'])[0] == 401
    print('Release smoke passed: empty install, built assets, PWA, secure sessions, invite, private work/material, submission, logout.')


if __name__ == '__main__':
    main()
