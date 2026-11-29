"""Idempotent local bootstrap; plaintext credentials stay in an owner-only file."""

import argparse
import json
import os
from pathlib import Path
import secrets
import stat
from datetime import datetime, timezone

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from app.core.database import get_session_factory
from app.core.exceptions import DomainError
from app.modules.users import repository as repo
from app.modules.users.schemas import UserCreate
from app.modules.users.service import create_user


class CredentialFileError(ValueError):
    pass


def private_directory(folder):
    folder = Path(folder).absolute()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.resolve() != folder:
        raise CredentialFileError("Каталог учётных данных не должен быть symlink")
    info = folder.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise CredentialFileError(
            "Каталог учётных данных должен принадлежать вам и иметь права 700"
        )
    return folder


def read_credentials(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) & 0o077
        ):
            raise CredentialFileError(
                "Файл учётных данных должен принадлежать вам и иметь права 600"
            )
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            fd = None
            content = stream.read(16385)
        if len(content) > 16384:
            raise CredentialFileError("Некорректный файл учётных данных")
        data = json.loads(content)
        if not isinstance(data, dict) or data.get("version") != 1:
            raise CredentialFileError("Неизвестный формат учётных данных")
        payload = UserCreate(
            email=data["email"],
            full_name=data["full_name"],
            role="admin",
            password=data["password"],
        )
        return payload
    finally:
        if fd is not None:
            os.close(fd)


def write_credentials(path, payload):
    # Link a fully fsynced file exclusively: no incomplete final file after a crash,
    # no overwrite, and no following an existing final symlink.
    folder = path.parent
    temp = folder / (".first-admin-" + secrets.token_hex(12) + ".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(
                dict(
                    version=1,
                    email=str(payload.email).lower(),
                    full_name=payload.full_name,
                    password=payload.password.get_secret_value(),
                    created_at=datetime.now(timezone.utc).isoformat(),
                ),
                stream,
                ensure_ascii=False,
                indent=2,
            )
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp, path, follow_symlinks=False)
        directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temp.unlink(missing_ok=True)


def bootstrap(db, email, full_name, credentials_file):
    path = Path(credentials_file).absolute()
    # Same lock as ordinary CLI/user mutations, including concurrent startups.
    repo.serialize_user_writes(db)
    if repo.admin_exists(db):
        db.rollback()
        return "existing"
    private_directory(path.parent)
    if path.exists() or path.is_symlink():
        # A previous attempt may have saved credentials before an interrupted commit.
        payload = read_credentials(path)
    else:
        payload = UserCreate(
            email=email,
            full_name=full_name,
            role="admin",
            password=secrets.token_urlsafe(32),
        )
        write_credentials(path, payload)
    create_user(db, payload, bootstrap=True)
    return "created"


def main():
    parser = argparse.ArgumentParser(
        description="Автоматическое создание первого администратора"
    )
    parser.add_argument("--email", default="admin@example.com")
    parser.add_argument("--full-name", default="Администратор")
    parser.add_argument("--credentials-file", default="/app/.local/first-admin.json")
    args = parser.parse_args()
    try:
        with get_session_factory()() as db:
            result = bootstrap(db, args.email, args.full_name, args.credentials_file)
    except (
        OSError,
        ValueError,
        KeyError,
        ValidationError,
        SQLAlchemyError,
        DomainError,
    ):
        # Do not print exceptions/Pydantic input, passwords or connection strings.
        parser.exit(
            1,
            "Не удалось создать администратора. Проверьте БД, email и приватный каталог учётных данных. Существующий файл не удаляйте: повторный запуск использует его.\n",
        )
    if result == "created":
        print(
            "Первый администратор создан. Учётные данные сохранены в приватном файле."
        )
    else:
        print(
            "Администратор уже существует. Пароль и файл учётных данных не изменялись."
        )
        print(
            "Если локальный файл отсутствует, используйте ранее заданные учётные данные: скрипт не восстанавливает пароль."
        )


if __name__ == "__main__":
    main()
