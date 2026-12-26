"""Refresh the two current-theme links from the selected theme record."""
import fcntl
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

from wallpaper_control import (application_confirmed, owner_active, read_runtime_ack,
                               runtime_paths, write_runtime_message)

LOOKUP = Path(__file__).with_name("gooarchy-theme-lookup")
CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
CURRENT_THEME = CONFIG_HOME / "gooarchy" / "current-theme"
MODES = ("light", "dark")


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _reapply_scottland_palette(run):
    if not os.environ.get("XDG_RUNTIME_DIR") or not os.environ.get("WAYLAND_DISPLAY"):
        return
    hooks = Path(os.environ.get("SCOTTLAND_HOOKS") or "/usr/lib/scottland")
    command = hooks / "libexec" / "scottland-color-scheme"
    if not command.is_file():
        print(f"Scottland color-scheme reapply is unavailable: {command}; "
              "theme links were updated and wallpaper refresh will continue",
              file=sys.stderr)
        return
    try:
        result = run([str(command), "once"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Scottland color-scheme reapply failed: {error}; "
              "theme links were updated and wallpaper refresh will continue",
              file=sys.stderr)
        return
    if result.returncode != 0:
        detail = result.stderr.strip() or "command returned a failure status"
        print(f"Scottland color-scheme reapply failed: {detail}; "
              "theme links were updated and wallpaper refresh will continue",
              file=sys.stderr)


def _refresh_running_wallpaper():
    paths = runtime_paths()
    if paths is None:
        return
    lock_path, request_path, ack_path = paths
    if not owner_active(lock_path):
        return
    token = uuid.uuid4().hex
    write_runtime_message(request_path, token)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        ack = read_runtime_ack(ack_path)
        if ack["token"] == token:
            if application_confirmed(ack):
                return
            print("running wallpaper processed the refresh but live application is unconfirmed",
                  file=sys.stderr)
            return
        if not owner_active(lock_path):
            raise RuntimeError("running wallpaper exited before completing its refresh")
        time.sleep(0.05)
    print("running wallpaper did not complete its refresh within five seconds; "
          "live application is unconfirmed", file=sys.stderr)


def _prepare_location(current):
    if current.is_symlink():
        raise RuntimeError(f"refusing symlinked current-theme location: {current}")
    if current.exists() and not current.is_dir():
        raise RuntimeError(f"current-theme location is not a directory: {current}")
    current.mkdir(mode=0o700, parents=True, exist_ok=True)
    for entry in current.iterdir():
        if entry.name in MODES:
            if not entry.is_symlink():
                raise RuntimeError(f"refusing non-symlink current-theme entry: {entry.name}")
        else:
            raise RuntimeError(f"unexpected current-theme entry: {entry.name}")


def refresh(current_theme=CURRENT_THEME, lookup=LOOKUP, run=subprocess.run):
    if Path(os.environ.get("OMARCHY_PATH") or "/usr/share/omarchy").is_dir():
        return 0
    current = Path(current_theme)
    parent = current.parent
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock_path = parent / ".current-theme-refresh.lock"
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    lock_fd = os.open(lock_path, flags, 0o600)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        try:
            result = run([str(lookup), "--pair"], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError) as error:
            raise RuntimeError(f"theme lookup failed: {error}") from error
        if result.returncode != 0:
            detail = result.stderr.strip() or "lookup returned no targets"
            raise RuntimeError(f"theme lookup failed: {detail}")
        try:
            targets = json.loads(result.stdout)
        except (TypeError, json.JSONDecodeError) as error:
            raise RuntimeError(f"theme lookup returned invalid targets: {error}") from error
        if (not isinstance(targets, dict) or set(targets) != set(MODES)
                or any(not isinstance(targets[mode], str)
                       or not Path(targets[mode]).is_absolute() for mode in MODES)):
            raise RuntimeError("theme lookup returned invalid targets: expected absolute light/dark paths")

        _prepare_location(current)
        for mode in MODES:
            temp = parent / f".{current.name}.{mode}.{uuid.uuid4().hex}.tmp"
            destination = current / mode
            try:
                os.symlink(targets[mode], temp)
                os.replace(temp, destination)
                _sync_directory(current)
                _sync_directory(parent)
            finally:
                temp.unlink(missing_ok=True)
        try:
            _reapply_scottland_palette(run)
        except Exception as error:
            print(f"Scottland color-scheme reapply failed: {error}; theme links were updated and "
                  "wallpaper refresh will continue", file=sys.stderr)
        try:
            _refresh_running_wallpaper()
        except Exception as error:
            print(f"Gooarchy wallpaper refresh failed: {error}; theme links remain updated.",
                  file=sys.stderr)
    finally:
        os.close(lock_fd)
    return 0


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if args:
        print("usage: gooarchy-theme-refresh", file=sys.stderr)
        return 2
    try:
        return refresh()
    except (OSError, RuntimeError) as error:
        print(f"gooarchy-theme-refresh: {error}", file=sys.stderr)
        return 1
