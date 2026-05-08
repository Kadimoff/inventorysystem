import hashlib
import hmac
import json
import re
import secrets
from urllib import error, request as urlrequest
from urllib.parse import quote, urlencode

from django.conf import settings
from django.core.cache import cache


class MatrixError(Exception):
    pass


class MatrixConfigError(MatrixError):
    pass


class MatrixUnavailableError(MatrixError):
    pass


class MatrixRequestError(MatrixError):
    def __init__(self, message, *, status=0, errcode='', detail=''):
        super().__init__(message)
        self.status = int(status or 0)
        self.errcode = (errcode or '').strip()
        self.detail = (detail or '').strip()


_SESSION_CACHE_TTL_SECONDS = 300
_LOGIN_COOLDOWN_SECONDS = 12


def is_matrix_enabled():
    return bool(getattr(settings, 'MATRIX_ENABLED', False))


def _matrix_base_url():
    return (getattr(settings, 'MATRIX_BASE_URL', '') or '').rstrip('/')


def _matrix_server_name():
    return (getattr(settings, 'MATRIX_SERVER_NAME', '') or '').strip()


def _matrix_shared_secret():
    return (getattr(settings, 'MATRIX_SHARED_SECRET', '') or '').strip()


def _matrix_timeout():
    return int(getattr(settings, 'MATRIX_REQUEST_TIMEOUT_SECONDS', 8))


def _matrix_password_pepper():
    return (getattr(settings, 'MATRIX_PASSWORD_PEPPER', '') or '').strip()


def _matrix_service_access_token():
    return (getattr(settings, 'MATRIX_SERVICE_ACCESS_TOKEN', '') or '').strip()


def _matrix_service_user_id():
    return (getattr(settings, 'MATRIX_SERVICE_USER_ID', '') or '').strip()


def _session_cache_key_for_user(user):
    return f'matrix:session:v1:{user.id}:{_matrix_server_name()}'


def _login_cooldown_cache_key_for_user(user):
    return f'matrix:login:cooldown:v1:{user.id}:{_matrix_server_name()}'


def _require_matrix_config():
    if not is_matrix_enabled():
        raise MatrixConfigError('Matrix servisi deaktivdir.')
    if not _matrix_base_url():
        raise MatrixConfigError('MATRIX_BASE_URL təyin edilməyib.')
    if not _matrix_server_name():
        raise MatrixConfigError('MATRIX_SERVER_NAME təyin edilməyib.')
    if not _matrix_shared_secret() and not has_matrix_service_session():
        raise MatrixConfigError('MATRIX_SHARED_SECRET təyin edilməyib.')


def has_matrix_service_session():
    return bool(_matrix_service_access_token())


def _http_json(method, path, payload=None):
    url = f"{_matrix_base_url()}{path}"
    body = None
    headers = {'Accept': 'application/json'}
    if payload is not None:
        body = json.dumps(payload).encode('utf-8')
        headers['Content-Type'] = 'application/json'

    req = urlrequest.Request(url, data=body, headers=headers, method=method.upper())
    timeout = _matrix_timeout()
    try:
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode('utf-8') if resp else ''
            data = json.loads(raw) if raw else {}
            return resp.status, data
    except error.HTTPError as exc:
        raw = exc.read().decode('utf-8') if exc else ''
        data = {}
        if raw:
            try:
                data = json.loads(raw)
            except Exception:
                data = {'error': raw}
        return exc.code, data
    except error.URLError as exc:
        raise MatrixUnavailableError(f'Matrix server əlçatan deyil: {exc.reason}') from exc
    except TimeoutError as exc:
        raise MatrixUnavailableError('Matrix server timeout verdi.') from exc


def _http_json_authed(method, path, access_token, payload=None, query=None):
    query = query or {}
    query = {k: v for k, v in query.items() if v is not None and v != ''}
    qs = urlencode(query, doseq=True)
    suffix = f'?{qs}' if qs else ''
    return _http_json(
        method,
        f'{path}{suffix}',
        payload=payload,
    ) if access_token is None else _http_json_with_headers(
        method,
        f'{path}{suffix}',
        payload=payload,
        headers={'Authorization': f'Bearer {access_token}'},
    )


def _http_json_with_headers(method, path, payload=None, headers=None, query=None):
    query = query or {}
    query = {k: v for k, v in query.items() if v is not None and v != ''}
    qs = urlencode(query, doseq=True)
    suffix = f'?{qs}' if qs else ''
    url = f"{_matrix_base_url()}{path}{suffix}"
    body = None
    base_headers = {'Accept': 'application/json'}
    if payload is not None:
        body = json.dumps(payload).encode('utf-8')
        base_headers['Content-Type'] = 'application/json'
    if headers:
        base_headers.update(headers)

    req = urlrequest.Request(url, data=body, headers=base_headers, method=method.upper())
    timeout = _matrix_timeout()
    try:
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode('utf-8') if resp else ''
            data = json.loads(raw) if raw else {}
            return resp.status, data
    except error.HTTPError as exc:
        raw = exc.read().decode('utf-8') if exc else ''
        data = {}
        if raw:
            try:
                data = json.loads(raw)
            except Exception:
                data = {'error': raw}
        return exc.code, data
    except error.URLError as exc:
        raise MatrixUnavailableError(f'Matrix server əlçatan deyil: {exc.reason}') from exc
    except TimeoutError as exc:
        raise MatrixUnavailableError('Matrix server timeout verdi.') from exc


def _http_bytes_with_headers(method, path, body=None, headers=None, query=None):
    query = query or {}
    query = {k: v for k, v in query.items() if v is not None and v != ''}
    qs = urlencode(query, doseq=True)
    suffix = f'?{qs}' if qs else ''
    url = f"{_matrix_base_url()}{path}{suffix}"

    base_headers = {'Accept': 'application/json'}
    if headers:
        base_headers.update(headers)

    req = urlrequest.Request(url, data=body, headers=base_headers, method=method.upper())
    timeout = _matrix_timeout()
    try:
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode('utf-8') if resp else ''
            data = json.loads(raw) if raw else {}
            return resp.status, data
    except error.HTTPError as exc:
        raw = exc.read().decode('utf-8') if exc else ''
        data = {}
        if raw:
            try:
                data = json.loads(raw)
            except Exception:
                data = {'error': raw}
        return exc.code, data
    except error.URLError as exc:
        raise MatrixUnavailableError(f'Matrix server əlçatan deyil: {exc.reason}') from exc
    except TimeoutError as exc:
        raise MatrixUnavailableError('Matrix server timeout verdi.') from exc


def _safe_localpart(user):
    username = (user.username or '').lower()
    cleaned = re.sub(r'[^a-z0-9._=-]+', '_', username).strip('._=-')
    if not cleaned:
        cleaned = 'user'
    return f'u{user.id}_{cleaned}'


def _matrix_user_password(user):
    source = f"{settings.SECRET_KEY}:{user.id}:{user.username}:{_matrix_password_pepper()}"
    return hashlib.sha256(source.encode('utf-8')).hexdigest()[:32]


def matrix_user_id_for_user(user):
    return f"@{_safe_localpart(user)}:{_matrix_server_name()}"


def matrix_login_credentials(user):
    localpart = _safe_localpart(user)
    return {
        'username': localpart,
        'password': _matrix_user_password(user),
        'user_id': matrix_user_id_for_user(user),
    }


def _register_mac(nonce, username, password, is_admin=False):
    admin_part = 'admin' if is_admin else 'notadmin'
    payload = f'{nonce}\x00{username}\x00{password}\x00{admin_part}'
    secret = _matrix_shared_secret().encode('utf-8')
    return hmac.new(secret, payload.encode('utf-8'), hashlib.sha1).hexdigest()


def ensure_matrix_user(user):
    _require_matrix_config()
    localpart = _safe_localpart(user)
    password = _matrix_user_password(user)
    display_name = f"{user.first_name} {user.last_name}".strip() or user.username

    status, nonce_body = _http_json('GET', '/_synapse/admin/v1/register')
    if status != 200 or not nonce_body.get('nonce'):
        raise MatrixError('Matrix nonce əldə edilə bilmədi.')

    nonce = nonce_body['nonce']
    payload = {
        'nonce': nonce,
        'username': localpart,
        'password': password,
        'displayname': display_name,
        'admin': False,
        'mac': _register_mac(nonce, localpart, password, is_admin=False),
    }
    status, response = _http_json('POST', '/_synapse/admin/v1/register', payload)
    if status in {200, 201}:
        return matrix_user_id_for_user(user)

    err_code = (response.get('errcode') or '').upper()
    err_text = (response.get('error') or '').lower()
    if status == 400 and (err_code == 'M_USER_IN_USE' or 'in use' in err_text):
        return matrix_user_id_for_user(user)
    raise MatrixError('Matrix istifadəçisi yaradıla bilmədi.')


def open_matrix_session(user, *, ensure_user=True, force_login=False):
    _require_matrix_config()
    if has_matrix_service_session():
        return {
            'enabled': True,
            'base_url': _matrix_base_url(),
            'server_name': _matrix_server_name(),
            'user_id': _matrix_service_user_id() or matrix_user_id_for_user(user),
            'device_id': 'service',
            'access_token': _matrix_service_access_token(),
            'service_mode': True,
        }

    cache_key = _session_cache_key_for_user(user)
    cooldown_key = _login_cooldown_cache_key_for_user(user)
    if not force_login:
        cached = cache.get(cache_key)
        if isinstance(cached, dict) and cached.get('access_token') and cached.get('user_id'):
            return cached
        if cache.get(cooldown_key):
            raise MatrixUnavailableError('Matrix login limitinə düşdü. Bir neçə saniyə sonra yenidən cəhd edin.')

    if ensure_user:
        ensure_matrix_user(user)

    localpart = _safe_localpart(user)
    password = _matrix_user_password(user)
    login_payload = {
        'type': 'm.login.password',
        'identifier': {
            'type': 'm.id.user',
            'user': localpart,
        },
        'password': password,
    }
    status, body = _http_json('POST', '/_matrix/client/v3/login', login_payload)
    if status == 429:
        cache.set(cooldown_key, True, _LOGIN_COOLDOWN_SECONDS)
        raise MatrixUnavailableError('Matrix login limitinə düşdü. Bir neçə saniyə sonra yenidən cəhd edin.')
    if status != 200:
        raise MatrixError('Matrix login uğursuz oldu.')

    access_token = body.get('access_token')
    user_id = body.get('user_id')
    if not access_token or not user_id:
        raise MatrixError('Matrix login cavabı natamamdır.')

    session_payload = {
        'enabled': True,
        'base_url': _matrix_base_url(),
        'server_name': _matrix_server_name(),
        'user_id': user_id,
        'device_id': body.get('device_id') or '',
        'access_token': access_token,
    }
    cache.set(cache_key, session_payload, _SESSION_CACHE_TTL_SECONDS)
    cache.delete(cooldown_key)
    return session_payload


def get_cached_session(user):
    if has_matrix_service_session():
        return {
            'enabled': True,
            'base_url': _matrix_base_url(),
            'server_name': _matrix_server_name(),
            'user_id': _matrix_service_user_id() or matrix_user_id_for_user(user),
            'device_id': 'service',
            'access_token': _matrix_service_access_token(),
            'service_mode': True,
        }
    payload = cache.get(_session_cache_key_for_user(user))
    if isinstance(payload, dict) and payload.get('access_token') and payload.get('user_id'):
        return payload
    return None


def _session_access_token_for_user(user):
    if has_matrix_service_session():
        return _matrix_service_access_token()
    try:
        session = open_matrix_session(user, ensure_user=False, force_login=False)
    except MatrixUnavailableError:
        raise
    except MatrixError:
        session = open_matrix_session(user, ensure_user=True, force_login=False)
    return session.get('access_token')


def _room_name(access_token, room_id):
    room_path = quote(room_id, safe='')
    status, data = _http_json_with_headers(
        'GET',
        f'/_matrix/client/v3/rooms/{room_path}/state/m.room.name',
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status == 200 and isinstance(data, dict):
        value = (data.get('name') or '').strip()
        if value:
            return value
    return room_id


def _room_last_message(access_token, room_id):
    room_path = quote(room_id, safe='')
    status, data = _http_json_with_headers(
        'GET',
        f'/_matrix/client/v3/rooms/{room_path}/messages?dir=b&limit=1',
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status != 200 or not isinstance(data, dict):
        return ''
    chunk = data.get('chunk') or []
    if not chunk:
        return ''
    event = chunk[0] if isinstance(chunk[0], dict) else {}
    content = event.get('content') if isinstance(event.get('content'), dict) else {}
    body = (content.get('body') or '').strip()
    return body


def _mxc_to_download_url(mxc_uri):
    raw = (mxc_uri or '').strip()
    if not raw.startswith('mxc://'):
        return ''
    path = raw.replace('mxc://', '', 1)
    if '/' not in path:
        return ''
    server_name, media_id = path.split('/', 1)
    return (
        f"{_matrix_base_url()}/_matrix/media/v3/download/"
        f"{quote(server_name, safe='')}/{quote(media_id, safe='')}"
    )


def list_joined_rooms(user, *, limit=30):
    _require_matrix_config()
    access_token = _session_access_token_for_user(user)
    status, data = _http_json_with_headers(
        'GET',
        '/_matrix/client/v3/joined_rooms',
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status != 200:
        raise MatrixError('Matrix otaq siyahısı alına bilmədi.')

    room_ids = data.get('joined_rooms') or []
    items = []
    for room_id in room_ids[: max(int(limit), 1)]:
        name = _room_name(access_token, room_id)
        preview = _room_last_message(access_token, room_id)
        items.append(
            {
                'id': room_id,
                'name': name,
                'preview': preview,
            }
        )
    return items


def sync_overview(user, *, since=''):
    _require_matrix_config()
    access_token = _session_access_token_for_user(user)
    query = {'timeout': 0, 'set_presence': 'offline'}
    if since:
        query['since'] = since
    status, data = _http_json_with_headers(
        'GET',
        f'/_matrix/client/v3/sync?{urlencode(query)}',
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status != 200:
        raise MatrixError('Matrix sync məlumatı alına bilmədi.')

    rooms = []
    joined = ((data.get('rooms') or {}).get('join') or {})
    for room_id, room_info in joined.items():
        unread = ((room_info or {}).get('unread_notifications') or {}).get('notification_count') or 0
        rooms.append({'id': room_id, 'unread': int(unread)})
    return {
        'next_batch': data.get('next_batch') or '',
        'rooms': rooms,
    }


def list_room_messages(user, room_id, *, limit=40):
    _require_matrix_config()
    access_token = _session_access_token_for_user(user)
    room_path = quote(room_id, safe='')
    status, data = _http_json_with_headers(
        'GET',
        f'/_matrix/client/v3/rooms/{room_path}/messages?dir=b&limit={max(int(limit), 1)}',
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status != 200:
        raise MatrixError('Matrix mesajları alına bilmədi.')

    chunk = data.get('chunk') or []
    messages = []
    for event in reversed(chunk):
        if not isinstance(event, dict):
            continue
        if event.get('type') != 'm.room.message':
            continue
        content = event.get('content') if isinstance(event.get('content'), dict) else {}
        msgtype = (content.get('msgtype') or 'm.text').strip()
        text = (content.get('body') or '').strip()
        media_url = (content.get('url') or '').strip()
        download_url = _mxc_to_download_url(media_url) if media_url else ''
        info = content.get('info') if isinstance(content.get('info'), dict) else {}
        if not text and msgtype == 'm.text':
            continue
        messages.append(
            {
                'event_id': event.get('event_id') or '',
                'sender': event.get('sender') or '',
                'body': text or 'Fayl',
                'msgtype': msgtype,
                'url': media_url,
                'download_url': download_url,
                'mimetype': (info.get('mimetype') or '').strip(),
                'size': int(info.get('size') or 0),
                'timestamp': int(event.get('origin_server_ts') or 0),
            }
        )
    return messages


def create_room(user, *, name, topic='', is_private=True, room_alias_name=''):
    _require_matrix_config()
    room_name = (name or '').strip()
    if not room_name:
        raise MatrixError('Otaq adı boş ola bilməz.')
    access_token = _session_access_token_for_user(user)
    alias_name = (room_alias_name or '').strip().lower()
    payload = {
        'name': room_name,
        'topic': (topic or '').strip(),
        'preset': 'private_chat' if is_private else 'public_chat',
        'visibility': 'private' if is_private else 'public',
    }
    if alias_name and not is_private:
        payload['room_alias_name'] = re.sub(r'[^a-z0-9._=-]+', '-', alias_name).strip('-')
    status, data = _http_json_with_headers(
        'POST',
        '/_matrix/client/v3/createRoom',
        payload=payload,
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status not in {200, 201}:
        raise MatrixError('Otaq yaradıla bilmədi.')
    room_id = (data.get('room_id') or '').strip()
    if not room_id:
        raise MatrixError('Yaradılan otağın ID-si alınmadı.')
    return {'room_id': room_id, 'name': room_name}


def join_room(user, *, room_id_or_alias):
    _require_matrix_config()
    target = (room_id_or_alias or '').strip()
    if not target:
        raise MatrixError('Qoşulma ID/alias boş ola bilməz.')
    access_token = _session_access_token_for_user(user)
    path_target = quote(target, safe='')
    status, data = _http_json_with_headers(
        'POST',
        f'/_matrix/client/v3/join/{path_target}',
        payload={},
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status not in {200, 201}:
        errcode = (data.get('errcode') or '').strip()
        detail = (data.get('error') or '').strip()
        message = detail or 'Otağa qoşulmaq mümkün olmadı.'
        raise MatrixRequestError(
            message,
            status=status,
            errcode=errcode,
            detail=detail,
        )
    room_id = (data.get('room_id') or '').strip()
    if not room_id:
        raise MatrixError('Qoşulma cavabı natamamdır.')
    return {'room_id': room_id}


def leave_room(user, *, room_id):
    _require_matrix_config()
    target = (room_id or '').strip()
    if not target:
        raise MatrixError('Ayrılma üçün room_id boş ola bilməz.')
    access_token = _session_access_token_for_user(user)
    room_path = quote(target, safe='')
    status, _ = _http_json_with_headers(
        'POST',
        f'/_matrix/client/v3/rooms/{room_path}/leave',
        payload={},
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status not in {200, 202}:
        raise MatrixError('Otaqdan ayrılmaq mümkün olmadı.')
    return {'room_id': target, 'left': True}


def send_room_message(user, room_id, *, text):
    _require_matrix_config()
    content = (text or '').strip()
    if not content:
        raise MatrixError('Mesaj mətni boş ola bilməz.')
    access_token = _session_access_token_for_user(user)
    room_path = quote(room_id, safe='')
    txn_id = f'web_{user.id}_{hashlib.sha1(content.encode("utf-8")).hexdigest()[:10]}'
    payload = {'msgtype': 'm.text', 'body': content}
    status, data = _http_json_with_headers(
        'PUT',
        f'/_matrix/client/v3/rooms/{room_path}/send/m.room.message/{txn_id}',
        payload=payload,
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status not in {200, 201}:
        raise MatrixError('Mesaj göndərilə bilmədi.')

    return {
        'event_id': data.get('event_id') or '',
        'body': content,
    }


def send_room_file_message(user, room_id, *, file_name, content_type, file_bytes, msgtype='m.file'):
    _require_matrix_config()
    room = (room_id or '').strip()
    if not room:
        raise MatrixError('room_id boş ola bilməz.')
    name = (file_name or '').strip() or 'file'
    mime = (content_type or '').strip() or 'application/octet-stream'
    if not isinstance(file_bytes, (bytes, bytearray)) or not file_bytes:
        raise MatrixError('Fayl məlumatı boş ola bilməz.')

    access_token = _session_access_token_for_user(user)
    upload_status, upload_data = _http_bytes_with_headers(
        'POST',
        '/_matrix/media/v3/upload',
        body=bytes(file_bytes),
        headers={
            'Authorization': f'Bearer {access_token}',
            'Content-Type': mime,
        },
        query={'filename': name},
    )
    if upload_status not in {200, 201}:
        raise MatrixError('Matrix media upload uğursuz oldu.')

    mxc_uri = (upload_data.get('content_uri') or '').strip()
    if not mxc_uri:
        raise MatrixError('Matrix media cavabı natamamdır.')

    room_path = quote(room, safe='')
    txn_seed = f'{user.id}:{room}:{name}:{len(file_bytes)}:{secrets.token_hex(4)}'
    txn_id = f'file_{hashlib.sha1(txn_seed.encode("utf-8")).hexdigest()[:20]}'
    content = {
        'msgtype': (msgtype or 'm.file').strip(),
        'body': name,
        'url': mxc_uri,
        'info': {
            'mimetype': mime,
            'size': int(len(file_bytes)),
        },
    }
    status, data = _http_json_with_headers(
        'PUT',
        f'/_matrix/client/v3/rooms/{room_path}/send/m.room.message/{txn_id}',
        payload=content,
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status not in {200, 201}:
        raise MatrixError('Fayl mesajı göndərilə bilmədi.')

    return {
        'event_id': data.get('event_id') or '',
        'body': name,
        'msgtype': content['msgtype'],
        'url': mxc_uri,
        'download_url': _mxc_to_download_url(mxc_uri),
        'mimetype': mime,
        'size': int(len(file_bytes)),
    }


def mark_room_read(user, room_id, *, event_id=''):
    _require_matrix_config()
    room = (room_id or '').strip()
    if not room:
        raise MatrixError('room_id boş ola bilməz.')
    evt = (event_id or '').strip()
    if not evt:
        return {'marked': False}

    access_token = _session_access_token_for_user(user)
    room_path = quote(room, safe='')
    payload = {
        'm.read': evt,
        'm.fully_read': evt,
    }
    status, _ = _http_json_with_headers(
        'POST',
        f'/_matrix/client/v3/rooms/{room_path}/read_markers',
        payload=payload,
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status not in {200, 201}:
        raise MatrixError('Read marker yenilənə bilmədi.')
    return {'marked': True, 'event_id': evt}


def list_room_members(user, room_id, *, membership='join', limit=300):
    _require_matrix_config()
    room = (room_id or '').strip()
    if not room:
        raise MatrixError('room_id boş ola bilməz.')
    access_token = _session_access_token_for_user(user)
    room_path = quote(room, safe='')
    query = {}
    membership_value = (membership or '').strip().lower()
    if membership_value in {'join', 'invite', 'leave', 'ban'}:
        query['membership'] = membership_value
    status, data = _http_json_with_headers(
        'GET',
        f'/_matrix/client/v3/rooms/{room_path}/members',
        headers={'Authorization': f'Bearer {access_token}'},
        query=query,
    )
    if status not in {200, 201}:
        raise MatrixError('Otaq üzvlərini yükləmək mümkün olmadı.')
    chunk = data.get('chunk') if isinstance(data, dict) else []
    if not isinstance(chunk, list):
        chunk = []
    members = []
    for event in chunk[: max(min(int(limit or 300), 1000), 1)]:
        if not isinstance(event, dict):
            continue
        if event.get('type') != 'm.room.member':
            continue
        content = event.get('content') if isinstance(event.get('content'), dict) else {}
        user_id = (event.get('state_key') or '').strip()
        if not user_id:
            continue
        members.append(
            {
                'user_id': user_id,
                'display_name': (content.get('displayname') or '').strip(),
                'avatar_url': (content.get('avatar_url') or '').strip(),
                'membership': (content.get('membership') or '').strip(),
            }
        )
    return members


def _room_membership_action(user, room_id, *, target_user_id, reason='', action='kick'):
    _require_matrix_config()
    room = (room_id or '').strip()
    target = (target_user_id or '').strip()
    if not room:
        raise MatrixError('room_id boş ola bilməz.')
    if not target:
        raise MatrixError('target_user_id mütləqdir.')
    normalized_action = (action or '').strip().lower()
    if normalized_action not in {'kick', 'ban', 'unban', 'invite'}:
        raise MatrixError('action yanlışdır.')
    access_token = _session_access_token_for_user(user)
    room_path = quote(room, safe='')
    payload = {'user_id': target}
    reason_value = (reason or '').strip()
    if reason_value:
        payload['reason'] = reason_value[:255]
    status, _ = _http_json_with_headers(
        'POST',
        f'/_matrix/client/v3/rooms/{room_path}/{normalized_action}',
        payload=payload,
        headers={'Authorization': f'Bearer {access_token}'},
    )
    if status not in {200, 201}:
        raise MatrixError(f'{normalized_action} əməliyyatı uğursuz oldu.')
    return {'room_id': room, 'target_user_id': target, 'action': normalized_action, 'reason': reason_value}


def kick_room_member(user, room_id, *, target_user_id, reason=''):
    return _room_membership_action(
        user,
        room_id,
        target_user_id=target_user_id,
        reason=reason,
        action='kick',
    )


def ban_room_member(user, room_id, *, target_user_id, reason=''):
    return _room_membership_action(
        user,
        room_id,
        target_user_id=target_user_id,
        reason=reason,
        action='ban',
    )


def unban_room_member(user, room_id, *, target_user_id, reason=''):
    return _room_membership_action(
        user,
        room_id,
        target_user_id=target_user_id,
        reason=reason,
        action='unban',
    )


def invite_room_member(user, room_id, *, target_user_id, reason=''):
    return _room_membership_action(
        user,
        room_id,
        target_user_id=target_user_id,
        reason=reason,
        action='invite',
    )
