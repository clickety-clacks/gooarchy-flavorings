"""Request and acknowledge a refresh with the running wallpaper owner."""
import fcntl
import json
import os
import stat
import uuid
from pathlib import Path

RUNTIME_LOCK = "gooarchy-wallpaper.lock"
REFRESH_REQUEST = "gooarchy-wallpaper.request"
REFRESH_ACK = "gooarchy-wallpaper.ack"


def runtime_paths():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime or not Path(runtime).is_dir() or not os.environ.get("WAYLAND_DISPLAY"):
        return None
    runtime_path = Path(runtime)
    return (
        runtime_path / RUNTIME_LOCK,
        runtime_path / REFRESH_REQUEST,
        runtime_path / REFRESH_ACK,
    )


def owner_active(lock_path):
    try:
        lock_fd = os.open(lock_path, os.O_RDWR | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        return False
    try:
        metadata = os.fstat(lock_fd)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid():
            raise RuntimeError(f"refusing unexpected wallpaper lock: {lock_path}")
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        else:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            return False
    finally:
        os.close(lock_fd)


def read_runtime_ack(path):
    if path is None:
        return {"token": "", "applied": None, "requested": None}
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        return {"token": "", "applied": None, "requested": None}
    with os.fdopen(fd, "r", encoding="utf-8") as stream:
        content = stream.read(4096)
    return parse_ack(content)


def parse_ack(content):
    try:
        result = json.loads(content)
    except json.JSONDecodeError:
        # Older owner processes wrote only the token. That cannot prove an image was applied.
        return {"token": content.strip(), "applied": None, "requested": None}
    if not isinstance(result, dict) or not isinstance(result.get("token"), str):
        return {"token": "", "applied": None, "requested": None}
    applied = result.get("applied")
    if applied is not None and (not isinstance(applied, str) or not Path(applied).is_absolute()):
        applied = None
    requested = result.get("requested")
    if requested is not None and (not isinstance(requested, str) or not Path(requested).is_absolute()):
        requested = None
    return {"token": result["token"], "applied": applied, "requested": requested}


def write_runtime_ack(path, token, applied, requested=None):
    data = {"token": token, "applied": str(applied) if applied is not None else None,
            "requested": str(requested) if requested is not None else None}
    write_runtime_message(path, json.dumps(data, separators=(",", ":")))


def write_runtime_message(path, message):
    if path is None:
        return
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                 getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(message + "\n")
            stream.flush()
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def application_confirmed(ack):
    return ack["requested"] is not None and ack["applied"] == ack["requested"]
