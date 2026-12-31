"""Serve the built public shell only; uploaded files never live in this directory."""
import mimetypes
import re
from pathlib import Path
from django.http import FileResponse, Http404
from django.views.decorators.http import require_safe

DIST = Path(__file__).resolve().parents[2] / 'dist'


@require_safe
def serve_spa(request, path=''):
    relative = path or 'index.html'
    target = (DIST / relative).resolve()
    if not target.is_relative_to(DIST.resolve()) or not target.is_file() or any(part.startswith('.') for part in Path(relative).parts):
        raise Http404
    content_type = mimetypes.guess_type(target.name)[0] or 'application/octet-stream'
    if target.suffix == '.webmanifest':
        content_type = 'application/manifest+json'
    response = FileResponse(target.open('rb'), content_type=content_type)
    immutable = relative.startswith('assets/') and re.search(r'-[A-Za-z0-9_-]{8,}\.', target.name)
    response['Cache-Control'] = 'public, max-age=31536000, immutable' if immutable else 'no-cache'
    response['X-Content-Type-Options'] = 'nosniff'
    if relative == 'sw.js':
        response['Service-Worker-Allowed'] = '/'
    return response
