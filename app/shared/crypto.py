"""Sealed comparison markers shared by stations and the classroom.

The wire only carries opaque tokens.  A station seals its closed-window
material with the round's material key; the classroom can open the combined
submission locally to grade it but never republishes the inner detail.
"""
import base64
import hashlib
import hmac
import json
import secrets


MATERIAL_PREFIX = 'shared-material-1'
SUBMISSION_PREFIX = 'shared-submission-1'


class SealError(ValueError):
    pass


def _encode(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii')


def _decode(text):
    try:
        return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))
    except (ValueError, TypeError) as error:
        raise SealError('Malformed sealed payload') from error


def _stream(key, nonce, length):
    blocks = []
    counter = 0
    while sum(len(block) for block in blocks) < length:
        blocks.append(hmac.new(
            key, b'marker-stream' + nonce + counter.to_bytes(8, 'big'), hashlib.sha256,
        ).digest())
        counter += 1
    return b''.join(blocks)[:length]


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':')).encode('utf-8')


def seal(key, value, prefix):
    if not isinstance(key, bytes) or not key:
        raise SealError('A material key is required')
    plain = _canonical(value)
    nonce = secrets.token_bytes(16)
    cipher = bytes(a ^ b for a, b in zip(plain, _stream(key, nonce, len(plain))))
    tag = hmac.new(key, b'marker-tag' + nonce + cipher, hashlib.sha256).digest()
    return prefix + '.' + _encode(nonce + tag + cipher)


def unseal(key, token, prefix):
    if not isinstance(token, str) or not token.startswith(prefix + '.'):
        raise SealError('Unrecognised sealed payload')
    raw = _decode(token[len(prefix) + 1:])
    if len(raw) < 48:
        raise SealError('Truncated sealed payload')
    nonce, tag, cipher = raw[:16], raw[16:48], raw[48:]
    expected = hmac.new(key, b'marker-tag' + nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise SealError('Sealed payload does not match its key')
    plain = bytes(a ^ b for a, b in zip(cipher, _stream(key, nonce, len(cipher))))
    try:
        value = json.loads(plain.decode('utf-8'))
    except (UnicodeDecodeError, ValueError) as error:
        raise SealError('Sealed payload is not a JSON object') from error
    if not isinstance(value, dict):
        raise SealError('Sealed payload is not a JSON object')
    return value


def key_bytes(text):
    try:
        key = bytes.fromhex(text)
    except (TypeError, ValueError) as error:
        raise SealError('Malformed material key') from error
    if not key:
        raise SealError('Empty material key')
    return key
