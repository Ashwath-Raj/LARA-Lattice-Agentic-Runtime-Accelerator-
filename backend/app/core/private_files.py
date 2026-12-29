"""Private local state. Files inherit the host's ACLs on Windows."""

import os
import secrets
from functools import lru_cache
from pathlib import Path
from stat import S_IMODE, S_ISREG
from threading import Lock


def private_opener(path: str, flags: int) -> int:
    """Create with owner-only mode, including when the data directory already existed."""
    fd = os.open(path, flags | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        info = os.fstat(fd)
        if not S_ISREG(info.st_mode):
            raise OSError("Private state must be a regular file")
        if os.name == "posix" and S_IMODE(info.st_mode) != 0o600:
            os.fchmod(fd, 0o600)
    except BaseException:
        os.close(fd)
        raise
    return fd


_session_lock = Lock()
_ephemeral_key = secrets.token_urlsafe(48)


@lru_cache(maxsize=4)
def local_session_key(directory: Path | None) -> str:
    """Keep a randomly generated local lookup key across SQLite restarts."""
    if directory is None:
        return _ephemeral_key
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / ".session-key"
    with _session_lock:
        try:
            with open(path, "x", encoding="ascii", opener=private_opener) as key_file:
                value = secrets.token_urlsafe(48)
                key_file.write(value)
                return value
        except FileExistsError:
            with open(path, encoding="ascii", opener=private_opener) as key_file:
                value = key_file.read(65)
            if len(value) != 64:
                raise RuntimeError(
                    "Invalid local session key. Check your LARA data directory."
                ) from None
            return value
