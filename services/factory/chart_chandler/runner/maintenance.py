"""Inspect abandoned enqueue scaffolds. Never age out jobs or traverse proof directories."""
from contextlib import closing, contextmanager
import fcntl
import hashlib
import os
import re
import sqlite3
import stat

from .. import migrations
from ..hashing import digest

_JOB = re.compile("[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}")
_INPUTS = {"spec.json", "approval.json"}
_EMPTY = {"attempts", "staging"}


@contextmanager
def directory_fd(name, parent=None):
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


@contextmanager
def enqueue_guard(runs):
    """Cover the gap between creating the job folder and committing its row."""
    with directory_fd(runs) as root:
        fcntl.flock(root, fcntl.LOCK_SH)
        yield


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_ctime_ns)


def _fingerprint(folder):
    names = set(os.listdir(folder))
    if "attempts" not in names or names - _EMPTY - _INPUTS:
        return None
    if "approval.json" in names and "spec.json" not in names:
        return None
    entries = {}
    size = 0
    for name in sorted(names):
        info = os.stat(name, dir_fd=folder, follow_symlinks=False)
        if name in _EMPTY:
            if not stat.S_ISDIR(info.st_mode):
                return None
            with directory_fd(name, folder) as child:
                if os.listdir(child):
                    return None
            entries[name] = _identity(info)
        else:
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                return None
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
            with os.fdopen(fd, "rb") as stream:
                if _identity(os.fstat(fd)) != _identity(info):
                    raise ValueError("Enqueue input changed during scan")
                entries[name] = (_identity(info), hashlib.file_digest(stream, "sha256").hexdigest())
            size += info.st_size
    return dict(bytes=size, files=sorted(names), fingerprint=digest([_identity(os.fstat(folder)), entries]))


def _unregistered(root, protected):
    for name in sorted(os.listdir(root)):
        if not _JOB.fullmatch(name) or name in protected:
            continue
        if not stat.S_ISDIR(os.stat(name, dir_fd=root, follow_symlinks=False).st_mode):
            continue
        with directory_fd(name, root) as folder:
            if info := _fingerprint(folder):
                yield dict(id=name, **info)


def _remove(root, orphan):
    # Deliberately non-recursive. New files must never become cleanup targets.
    with directory_fd(orphan["id"], root) as folder:
        if _fingerprint(folder) != {k: v for k, v in orphan.items() if k != "id"}:
            raise ValueError("Orphan changed, preview again")
        for name in ("staging", "approval.json", "spec.json", "attempts"):
            if name in orphan["files"]:
                operation = os.rmdir if name in _EMPTY else os.unlink
                operation(name, dir_fd=folder)
        if not os.path.samestat(os.fstat(folder), os.stat(orphan["id"], dir_fd=root, follow_symlinks=False)):
            raise ValueError("Orphan moved, preview again")
        os.rmdir(orphan["id"], dir_fd=root)


def _protected(runs):
    path = runs / "jobs.sqlite3"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Prune requires an existing local job ledger")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if not migrations.current(db, migrations.JOBS):
            raise ValueError("Open the worker registry once to migrate before pruning")
        rows = db.execute("SELECT id FROM jobs UNION SELECT job FROM events UNION SELECT job FROM owner_reviews")
        return {row[0].lower() for row in rows}


def prune(runs, *, confirm=None):
    """Read-only by default. No database creation, upgrades or job state changes."""
    with directory_fd(runs) as root:
        # Do not make workers wait while someone studies a preview.
        fcntl.flock(root, fcntl.LOCK_EX | fcntl.LOCK_NB)
        protected = _protected(runs)
        orphans = list(_unregistered(root, protected))
        info = os.fstat(root)
        pin = digest(["prune-1", info.st_dev, info.st_ino, orphans])
        removed = []
        if confirm is not None:
            if confirm != pin:
                raise ValueError("Prune preview changed, preview again")
            for orphan in orphans:
                _remove(root, orphan)
                removed.append(orphan["id"])
        return dict(dry_run=confirm is None, protected_count=len(protected), pin=pin, orphans=orphans,
                    bytes=sum(o["bytes"] for o in orphans), removed=removed)
