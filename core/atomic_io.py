"""Atomic JSON file writes.

Use this everywhere a JSON config file is persisted. A plain `open("w") +
json.dump` truncates the file on first write and only fills it with new
content afterwards — a kill -9 / power loss / OOM in between produces a
truncated or empty file. For password DBs (`auth.json`) and live state
(`sessions.json`, `settings.json`, `integrations.json`, `cookbook_state.json`),
that's a data-loss event.

`atomic_write_json` writes to a sibling tmp file, fsyncs, then `os.replace`s
into place. On POSIX `os.replace` is atomic on the same filesystem.
"""

from __future__ import annotations

import io
import json
import os
from typing import Any, Optional


def _open_private(path: str):
    """Open *path* for writing with mode 0o600 (owner read/write only).

    Using os.open with an explicit mode avoids the process umask widening the
    permissions. Wraps in io.open so callers get a normal text-mode file object.
    Windows: os.open ignores the mode argument, which is fine — the profile
    directory is already ACL-restricted there.
    """
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    return io.open(fd, "w", encoding="utf-8")


def _makedirs_private(path: str) -> None:
    """Create directory (and parents) with mode 0o700 when newly created.

    exist_ok=True means the mode is only applied to *new* directories; an
    existing directory's permissions are not widened here. The startup
    permission-hardening in core/database.init_db() handles pre-existing dirs.
    Windows: mode is ignored by the OS, safe no-op.
    """
    os.makedirs(path, mode=0o700, exist_ok=True)


def atomic_write_json(path: str, data: Any, *, indent: Optional[int] = None) -> None:
    """Atomically persist `data` as JSON at `path`.

    The temp file uses the live PID as a suffix so two processes saving the
    same file (e.g. unit tests) don't collide on the rename target.
    Written with mode 0o600 so sensitive files (auth.json, sessions.json …)
    are never world-readable on fresh writes.
    """
    _makedirs_private(os.path.dirname(path) or ".")
    tmp = f"{path}.tmp.{os.getpid()}"
    with _open_private(tmp) as f:
        json.dump(data, f, indent=indent)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def atomic_write_text(path: str, text: str) -> None:
    _makedirs_private(os.path.dirname(path) or ".")
    tmp = f"{path}.tmp.{os.getpid()}"
    with _open_private(tmp) as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
