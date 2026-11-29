"""Create .env once, with random defaults; never replace an existing configuration."""

import os
from pathlib import Path
import secrets


def initialize(root):
    root = Path(root)
    target = root / ".env"
    if target.exists() or target.is_symlink():
        return False
    password = secrets.token_hex(24)
    replacements = {
        "APP_SECRET_KEY": secrets.token_urlsafe(48),
        "POSTGRES_PASSWORD": password,
        "DATABASE_URL": f"postgresql+psycopg://crm:{password}@postgres:5432/crm",
    }
    lines = (root / ".env.example").read_text(encoding="utf-8").splitlines()
    text = (
        "\n".join(
            (
                f'{line.split("=", 1)[0]}={replacements[line.split("=", 1)[0]]}'
                if "=" in line and line.split("=", 1)[0] in replacements
                else line
            )
            for line in lines
        )
        + "\n"
    )
    # Persist a complete config before linking it into place exclusively.
    temp = root / (".env-init-" + secrets.token_hex(12) + ".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temp, target, follow_symlinks=False)
        except FileExistsError:
            return False
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temp.unlink(missing_ok=True)
    return True


if __name__ == "__main__":
    created = initialize(Path(__file__).resolve().parent.parent)
    print(
        ".env создан со случайными секретами."
        if created
        else "Существующий .env сохранён."
    )
