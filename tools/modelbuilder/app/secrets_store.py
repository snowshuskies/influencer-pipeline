"""Keeps the Google key on this laptop only, encrypted with Windows' own protection (DPAPI):
only Doc's Windows account can read it back. It is never sent anywhere except to Google."""
import base64, ctypes, json, os, sys


def _path():
    root = os.environ.get('APPDATA') or os.path.expanduser('~/.config')
    d = os.path.join(root, 'Instahoor Model Builder'); os.makedirs(d, exist_ok=True)
    return os.path.join(d, 'secrets.json')


if sys.platform == 'win32':
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

    def _crypt(data, protect):
        buf = ctypes.create_string_buffer(data, len(data))
        src = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        dst = _Blob()
        fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
        if not fn(ctypes.byref(src), None, None, None, None, 0x01, ctypes.byref(dst)):
            raise OSError('Windows could not protect the key')
        out = ctypes.string_at(dst.pbData, dst.cbData)
        ctypes.windll.kernel32.LocalFree(dst.pbData)
        return out
else:  # development on Linux/macOS only
    def _crypt(data, protect):
        return data


def _all():
    try:
        return json.load(open(_path()))
    except Exception:
        return {}


def save(name, value):
    d = _all(); d[name] = base64.b64encode(_crypt(value.encode(), True)).decode()
    json.dump(d, open(_path(), 'w'))


def load(name):
    v = _all().get(name)
    if not v:
        return ''
    try:
        return _crypt(base64.b64decode(v), False).decode()
    except Exception:
        return ''


def delete(name):
    d = _all(); d.pop(name, None); json.dump(d, open(_path(), 'w'))
