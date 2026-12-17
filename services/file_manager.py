import os
import uuid
import time
import hmac
import hashlib
import threading
from config import Config

_cleanup_lock = threading.Lock()


def _exports_dir() -> str:
    os.makedirs(Config.EXPORT_FOLDER, exist_ok=True)
    return Config.EXPORT_FOLDER


def save_bytes(data: bytes, extension: str) -> tuple[str, str]:
    """Save bytes to exports folder. Returns (filename, filepath)."""
    filename = f"{uuid.uuid4()}.{extension}"
    path = os.path.join(_exports_dir(), filename)
    with open(path, 'wb') as f:
        f.write(data)
    return filename, path


def save_text(text: str, extension: str) -> tuple[str, str]:
    return save_bytes(text.encode('utf-8'), extension)


def sign_filename(filename: str) -> str:
    """Create a short HMAC token tied to filename + current time window."""
    window = int(time.time()) // (Config.EXPORT_URL_EXPIRY_MINUTES * 60)
    msg = f"{filename}:{window}".encode()
    return hmac.new(Config.SECRET_KEY.encode(), msg, hashlib.sha256).hexdigest()[:16]


def verify_token(filename: str, token: str) -> bool:
    """Verify download token is valid (within current or previous window)."""
    for offset in (0, -1):
        window = int(time.time()) // (Config.EXPORT_URL_EXPIRY_MINUTES * 60) + offset
        msg = f"{filename}:{window}".encode()
        expected = hmac.new(Config.SECRET_KEY.encode(), msg, hashlib.sha256).hexdigest()[:16]
        if hmac.compare_digest(expected, token):
            return True
    return False


def purge_old_exports():
    """Delete export files older than EXPORT_URL_EXPIRY_MINUTES * 2."""
    cutoff = time.time() - Config.EXPORT_URL_EXPIRY_MINUTES * 120
    removed = 0
    with _cleanup_lock:
        folder = _exports_dir()
        for fname in os.listdir(folder):
            fpath = os.path.join(folder, fname)
            try:
                if os.path.getmtime(fpath) < cutoff:
                    os.remove(fpath)
                    removed += 1
            except OSError:
                pass
    return removed
