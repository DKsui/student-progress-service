"""Private teaching materials: bounded uploads, verified types, authorized reads."""
import io
import os
import re
import secrets
import shutil
import struct
import unicodedata
import warnings
import wave
from pathlib import Path
from django.conf import settings
from django.core.files.uploadhandler import FileUploadHandler, StopUpload
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.http import FileResponse, JsonResponse, StreamingHttpResponse
from django.utils.http import content_disposition_header
from django.views.decorators.cache import never_cache
from PIL import Image, UnidentifiedImageError
from .models import Assignment, Attachment, Test, User
from .services import attachment_json
from .views import ApiError, api, find, teacher

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_TEST_BYTES = 100 * 1024 * 1024
MAX_OWNER_BYTES = 500 * 1024 * 1024
MAX_ATTACHMENTS = 10


class LimitedUploadHandler(FileUploadHandler):
    """Apply a bound before Django can spool an entire large upload to disk."""
    def __init__(self, request=None):
        super().__init__(request)
        self.received = 0

    def receive_data_chunk(self, raw_data, start):
        self.received += len(raw_data)
        if self.received > MAX_FILE_BYTES:
            self.request.upload_too_large = True
            raise StopUpload(connection_reset=True)
        return raw_data

    def file_complete(self, file_size):
        return None


def storage_root():
    root = Path(getattr(settings, 'MEDIA_ROOT', '') or settings.LOCAL_DIR / 'uploads')
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def stored_path(name):
    # Never use user-supplied filenames as paths, even for existing database rows.
    if not re.fullmatch(r'[0-9a-f]{48}\.bin', name):
        raise ValueError('Invalid private storage name')
    return storage_root() / name


def remove_stored_file(name):
    try:
        stored_path(name).unlink(missing_ok=True)
    except OSError:
        # A failed cleanup is inert private data; do not break a committed request.
        import logging
        logging.getLogger(__name__).exception('Could not remove private attachment')


def clean_name(name, extension):
    base = unicodedata.normalize('NFKC', str(name)).replace('\\', '/').rsplit('/', 1)[-1]
    base = ''.join(c for c in base if not unicodedata.category(c).startswith('C'))
    stem = base.rsplit('.', 1)[0].strip(' .')[:150] or 'Материал'
    return stem + extension


def mp3_frame_length(data, offset):
    if offset + 4 > len(data):
        return 0
    head = int.from_bytes(data[offset:offset + 4], 'big')
    if head >> 21 != 0x7FF:
        return 0
    version, layer = (head >> 19) & 3, (head >> 17) & 3
    bitrate_index, sample_index = (head >> 12) & 15, (head >> 10) & 3
    if version == 1 or layer != 1 or bitrate_index in (0, 15) or sample_index == 3:
        return 0
    rates = [44100, 48000, 32000]
    sample_rate = rates[sample_index] // (1 if version == 3 else 2 if version == 2 else 4)
    bitrates = ([0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320]
                if version == 3 else [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160])
    return (144000 if version == 3 else 72000) * bitrates[bitrate_index] // sample_rate + ((head >> 9) & 1)


def valid_mp3(data):
    offset = 0
    if data.startswith(b'ID3') and len(data) >= 10:
        if data[3] not in (2, 3, 4) or any(b > 127 for b in data[6:10]):
            return False
        offset = 10 + sum(b << (7 * (3 - i)) for i, b in enumerate(data[6:10]))
        if data[3] == 4 and data[5] & 0x10:
            offset += 10
    length = mp3_frame_length(data, offset)
    return bool(length and offset + length <= len(data) and
                (offset + length == len(data) or mp3_frame_length(data, offset + length)))


def valid_mp4(data):
    position, boxes = 0, set()
    while position + 8 <= len(data):
        size = int.from_bytes(data[position:position + 4], 'big')
        kind = data[position + 4:position + 8]
        header = 8
        if size == 1:
            if position + 16 > len(data):
                return False
            size = int.from_bytes(data[position + 8:position + 16], 'big')
            header = 16
        elif size == 0:
            size = len(data) - position
        if size < header or position + size > len(data):
            return False
        if kind == b'ftyp':
            if size < header + 8:
                return False
            brands = data[position + header:position + size]
            if not any(brand in brands for brand in [b'isom', b'iso2', b'iso6', b'mp41', b'mp42', b'avc1', b'M4V ']):
                return False
        boxes.add(kind)
        position += size
    return position == len(data) and {b'ftyp', b'moov', b'mdat'} <= boxes


def validate_material(upload):
    data = upload.read(MAX_FILE_BYTES + 1)
    if not data or len(data) > MAX_FILE_BYTES:
        raise ApiError('Файл должен быть непустым и не больше 20 МБ.', 413)
    mime, kind, extension = '', '', ''
    image_signature = (data.startswith(b'\x89PNG\r\n\x1a\n') or data.startswith(b'\xff\xd8\xff')
                       or (data.startswith(b'RIFF') and data[8:12] == b'WEBP'))
    if image_signature:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as original:
                    fmt = original.format
                    if fmt not in ['JPEG', 'PNG', 'WEBP'] or original.width * original.height > 25000000:
                        raise ApiError('Изображение должно быть JPEG, PNG или WebP, до 25 мегапикселей.')
                    if getattr(original, 'is_animated', False):
                        raise ApiError('Добавьте обычное изображение; анимацию загрузите как видео.')
                    original.verify()
                with Image.open(io.BytesIO(data)) as original:
                    from PIL import ImageOps
                    has_alpha = 'A' in original.getbands() or 'transparency' in original.info
                    cleaned = ImageOps.exif_transpose(original).convert('RGBA' if has_alpha else 'RGB')
                    cleaned.info.clear()
                    target = io.BytesIO()
                    cleaned.save(target, format=fmt)
                    data = target.getvalue()
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError,
                Image.DecompressionBombWarning):
            raise ApiError('Изображение повреждено или превышает допустимый размер.')
        mime, kind, extension = {'JPEG': ('image/jpeg', 'image', '.jpg'),
                                  'PNG': ('image/png', 'image', '.png'),
                                  'WEBP': ('image/webp', 'image', '.webp')}[fmt]
    elif data.startswith(b'RIFF') and data[8:12] == b'WAVE':
        try:
            with wave.open(io.BytesIO(data)) as recording:
                if recording.getnchannels() not in (1, 2) or not recording.getnframes() or recording.getframerate() > 192000:
                    raise ApiError('WAV должен содержать моно- или стереозапись до 192 кГц.')
                expected = recording.getnframes() * recording.getnchannels() * recording.getsampwidth()
                if expected > MAX_FILE_BYTES or len(recording.readframes(recording.getnframes())) != expected:
                    raise ApiError('WAV повреждён или слишком велик.')
        except (wave.Error, EOFError, struct.error):
            raise ApiError('Не удалось прочитать WAV.')
        mime, kind, extension = 'audio/wav', 'audio', '.wav'
    elif valid_mp3(data):
        mime, kind, extension = 'audio/mpeg', 'audio', '.mp3'
    elif valid_mp4(data):
        mime, kind, extension = 'video/mp4', 'video', '.mp4'
    elif data.startswith(b'\x1a\x45\xdf\xa3') and b'webm' in data[:4096] and b'\x18\x53\x80\x67' in data[:4096] and len(data) > 64:
        mime, kind, extension = 'video/webm', 'video', '.webm'
    elif re.match(rb'%PDF-(1\.[0-7]|2\.0)[\r\n ]', data[:12]) and b'%%EOF' in data[-2048:]:
        mime, kind, extension = 'application/pdf', 'document', '.pdf'
    else:
        raise ApiError('Поддерживаются JPEG, PNG, WebP, MP3, WAV, MP4, WebM и PDF. Содержимое файла должно соответствовать формату.', 415)
    if len(data) > MAX_FILE_BYTES:
        raise ApiError('После обработки файл превышает 20 МБ.', 413)
    return data, mime, kind, clean_name(upload.name, extension)


@never_cache
def upload_attachment(request, test_id):
    stored = None
    try:
        if request.method != 'POST':
            raise ApiError('Метод не поддерживается.', 405)
        if not request.user.is_authenticated:
            raise ApiError('Войдите в аккаунт.', 401)
        teacher(request)
        if request.content_type != 'multipart/form-data':
            raise ApiError('Ожидается файл multipart/form-data.', 415)
        try:
            declared_size = int(request.META.get('CONTENT_LENGTH') or 0)
        except ValueError:
            raise ApiError('Некорректный размер запроса.')
        if declared_size > MAX_FILE_BYTES + 1024 * 1024:
            raise ApiError('Файл должен быть не больше 20 МБ.', 413)
        uploads = request.FILES.getlist('file')
        if getattr(request, 'upload_too_large', False):
            raise ApiError('Файл должен быть не больше 20 МБ.', 413)
        if len(uploads) != 1 or len(request.FILES) != 1:
            raise ApiError('Выберите один файл.')
        # Ownership is checked before decoding untrusted images.
        find(Test.objects.filter(id=test_id, owner=request.user))
        data, mime, kind, name = validate_material(uploads[0])
        with transaction.atomic():
            User.objects.select_for_update().get(pk=request.user.pk)
            test = find(Test.objects.select_for_update().filter(id=test_id, owner=request.user))
            if Assignment.objects.filter(test=test).exists():
                raise ApiError('В назначенную работу нельзя добавлять материалы.', 409)
            if test.attachments.count() >= MAX_ATTACHMENTS:
                raise ApiError('К работе можно прикрепить не больше 10 файлов.', 409)
            test_size = test.attachments.aggregate(total=Sum('size'))['total'] or 0
            owner_size = Attachment.objects.filter(test__owner=request.user).aggregate(total=Sum('size'))['total'] or 0
            if test_size + len(data) > MAX_TEST_BYTES or owner_size + len(data) > MAX_OWNER_BYTES:
                raise ApiError('Лимит материалов: 100 МБ на работу и 500 МБ на преподавателя.', 409)
            total_size = Attachment.objects.aggregate(total=Sum('size'))['total'] or 0
            total_limit = getattr(settings, 'UPLOAD_TOTAL_BYTES', 2 * 1024 * 1024 * 1024)
            free_reserve = getattr(settings, 'UPLOAD_MIN_FREE_BYTES', 512 * 1024 * 1024)
            if total_size + len(data) > total_limit or shutil.disk_usage(storage_root()).free - len(data) < free_reserve:
                raise ApiError('Хранилище сервера заполнено. Обратитесь к администратору.', 409)
            storage_name = secrets.token_hex(24) + '.bin'
            stored = stored_path(storage_name)
            descriptor = os.open(stored, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(data)
            attachment = Attachment.objects.create(test=test, storage_name=storage_name,
                name=name, mime=mime, kind=kind, size=len(data))
            result = attachment_json(attachment)
        stored = None
        return JsonResponse(result)
    except ApiError as error:
        return JsonResponse({'error': error.message}, status=error.status)
    except IntegrityError:
        return JsonResponse({'error': 'Работа была изменена. Повторите действие.'}, status=409)
    finally:
        if stored is not None:
            stored.unlink(missing_ok=True)


def ranged_chunks(stream, length):
    try:
        remaining = length
        while remaining:
            chunk = stream.read(min(64 * 1024, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk
    finally:
        stream.close()


@never_cache
def download_attachment(request, attachment_id):
    try:
        if request.method not in ('GET', 'HEAD'):
            raise ApiError('Метод не поддерживается.', 405)
        if not request.user.is_authenticated:
            raise ApiError('Войдите в аккаунт.', 401)
        attachment = find(Attachment.objects.select_related('test').filter(id=attachment_id))
        allowed = attachment.test.owner_id == request.user.id
        if request.user.role == 'student':
            allowed = Assignment.objects.filter(test=attachment.test, student=request.user).exists()
        if not allowed:
            raise ApiError('Материал не найден или недоступен.', 404)
        try:
            stream = stored_path(attachment.storage_name).open('rb')
        except (OSError, ValueError):
            raise ApiError('Файл недоступен. Обратитесь к преподавателю.', 404)
        size = os.fstat(stream.fileno()).st_size
        range_header = request.headers.get('Range', '')
        if range_header:
            match = re.fullmatch(r'bytes=(\d{0,20})-(\d{0,20})', range_header)
            start, end = 0, size - 1
            valid = bool(match and any(match.groups()))
            if valid:
                first, last = match.groups()
                if first:
                    start, end = int(first), min(int(last), size - 1) if last else size - 1
                else:
                    suffix = int(last)
                    start = max(0, size - suffix)
                    valid = suffix > 0
                valid = valid and 0 <= start <= end < size
            if not valid:
                stream.close()
                response = JsonResponse({'error': 'Запрошенный фрагмент недоступен.'}, status=416)
                response['Content-Range'] = f'bytes */{size}'
                return response
            stream.seek(start)
            response = StreamingHttpResponse(ranged_chunks(stream, end - start + 1), status=206, content_type=attachment.mime)
            response['Content-Length'] = str(end - start + 1)
            response['Content-Range'] = f'bytes {start}-{end}/{size}'
        else:
            response = FileResponse(stream, content_type=attachment.mime)
            response['Content-Length'] = str(size)
        response['Accept-Ranges'] = 'bytes'
        response['Content-Disposition'] = content_disposition_header(attachment.kind == 'document', attachment.name)
        response['X-Content-Type-Options'] = 'nosniff'
        response['Content-Security-Policy'] = "default-src 'none'; sandbox"
        if request.method == 'HEAD':
            stream.close()
            response.streaming_content = []
        return response
    except ApiError as error:
        return JsonResponse({'error': error.message}, status=error.status)


@api('POST')
@transaction.atomic
def delete_attachment(request, attachment_id):
    teacher(request)
    attachment = find(Attachment.objects.select_related('test').filter(id=attachment_id, test__owner=request.user))
    Test.objects.select_for_update().get(pk=attachment.test_id)
    if Assignment.objects.filter(test_id=attachment.test_id).exists():
        raise ApiError('Материал назначенной работы нельзя удалить.', 409)
    storage_name = attachment.storage_name
    attachment.delete()
    transaction.on_commit(lambda: remove_stored_file(storage_name))
    return {'ok': True}
