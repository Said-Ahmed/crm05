"""Private storage: keys are server-generated, never user-supplied paths."""

import os
import re
import stat
from pathlib import Path
from typing import BinaryIO, Protocol
from uuid import uuid4

from app.core.exceptions import DomainError


class FileStorage(Protocol):
    def put(self, content: bytes) -> str: ...
    def open(self, key: str) -> BinaryIO: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    def __init__(self, root: str | Path):
        self.root = Path(root).absolute()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Refuse a symlink as the storage directory, including its ancestors.
        if self.root.resolve() != self.root:
            raise ValueError("Storage directory must not contain symlinks")
        if stat.S_IMODE(self.root.stat().st_mode) & 0o077:
            raise ValueError("Storage directory must be private (mode 0700)")

    def _directory(self):
        return os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    @staticmethod
    def _validate(key):
        if not re.fullmatch(r"[0-9a-f]{32}", key):
            raise ValueError("Invalid storage key")

    def put(self, content: bytes) -> str:
        key = uuid4().hex
        with_directory = self._directory()
        try:
            fd = os.open(
                key,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=with_directory,
            )
            try:
                with os.fdopen(fd, "wb") as target:
                    target.write(content)
                    target.flush()
                    os.fsync(target.fileno())
                os.fsync(with_directory)
            except BaseException:
                os.unlink(key, dir_fd=with_directory)
                raise
        finally:
            os.close(with_directory)
        return key

    def open(self, key: str) -> BinaryIO:
        self._validate(key)
        directory = self._directory()
        try:
            fd = os.open(
                key, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
            )
        finally:
            os.close(directory)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise ValueError("Storage object must be a regular file")
        return os.fdopen(fd, "rb")

    def delete(self, key: str) -> None:
        """Compensation for a failed upload; never used for archival."""
        self._validate(key)
        directory = self._directory()
        try:
            os.unlink(key, dir_fd=directory)
        finally:
            os.close(directory)


def get_storage(settings) -> FileStorage:
    if settings.file_storage_backend != "local":
        raise DomainError("STORAGE_UNAVAILABLE", "Хранилище не настроено", 503)
    try:
        return LocalStorage(settings.local_storage_path)
    except (OSError, ValueError) as exc:
        raise DomainError("STORAGE_UNAVAILABLE", "Хранилище недоступно", 503) from exc
