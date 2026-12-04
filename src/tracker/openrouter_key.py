"""Windows user-bound encrypted OpenRouter credential; never packaged with AutoGuard."""
import ctypes
import getpass
import json
import os
from pathlib import Path


def credential_path():
    return Path(os.environ['APPDATA']) / 'AutoGuard' / 'openrouter-key.dpapi'


def crypt(data, decrypt=False):
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source, target = Blob(len(data), buffer), Blob()
    api = ctypes.WinDLL('crypt32', use_last_error=True)
    method = api.CryptUnprotectData if decrypt else api.CryptProtectData
    method.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                       ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    method.restype = wintypes.BOOL
    free = ctypes.WinDLL('kernel32').LocalFree
    free.argtypes, free.restype = [ctypes.c_void_p], ctypes.c_void_p
    if not method(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        free(target.data)


def _valid_key(key):
    return key.startswith('sk-or-') and not any(c.isspace() for c in key)


def load():
    key = os.environ.get('OPENROUTER_API_KEY', '')
    if _valid_key(key):
        return key
    if os.name != 'nt':
        return ''
    try:
        key = crypt(credential_path().read_bytes(), decrypt=True).decode()
        return key if _valid_key(key) else ''
    except (OSError, ValueError, UnicodeError, KeyError):
        return ''


def save(key):
    if not _valid_key(key):
        raise ValueError('Expected an OpenRouter API key')
    encrypted = crypt(key.encode())
    path = credential_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_bytes(encrypted)
    temporary.replace(path)


def additional_path():
    return credential_path().with_name('openrouter-additional-keys.dpapi')


def load_all():
    """Primary first, followed by explicitly added accounts; never package these."""
    keys = [load()]
    if os.name == 'nt':
        try:
            extra = json.loads(crypt(additional_path().read_bytes(), decrypt=True).decode())
            if isinstance(extra, list):
                keys.extend(k for k in extra if isinstance(k, str) and k.startswith('sk-or-') and not any(c.isspace() for c in k))
        except (OSError, ValueError, UnicodeError, KeyError):
            pass
    return list(dict.fromkeys(k for k in keys if k))


def add(key):
    if not key.startswith('sk-or-') or any(c.isspace() for c in key):
        raise ValueError('Expected an OpenRouter API key')
    keys = load_all()
    if key in keys:
        return False
    primary = load()
    extra = [k for k in keys if k != primary] + [key]
    path = additional_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_bytes(crypt(json.dumps(extra).encode()))
    temporary.replace(path)
    return True


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Configure Windows-encrypted OpenRouter credentials')
    parser.add_argument('--add', action='store_true', help='Add a distinct account without replacing the primary key')
    args = parser.parse_args()
    key = getpass.getpass('OpenRouter API key (hidden): ').strip()
    if args.add:
        print('Added encrypted account.' if add(key) else 'This key is already configured; duplicate ignored.')
    else:
        save(key)
        print('Saved encrypted primary key for this Windows user.')
    print('Restart the AutoGuard tracker to activate credential changes.')
