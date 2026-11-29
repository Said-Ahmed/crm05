import argparse
from getpass import getpass
from pydantic import ValidationError
from app.core.database import get_session_factory
from app.core.exceptions import DomainError
from app.modules.users.schemas import UserCreate
from app.modules.users.service import create_user


def main():
    parser = argparse.ArgumentParser(description="Создание первого администратора CRM")
    parser.add_argument("--email", required=True)
    parser.add_argument("--full-name", required=True)
    args = parser.parse_args()
    password = getpass("Пароль (минимум 12 символов): ")
    if password != getpass("Повторите пароль: "):
        parser.exit(1, "Пароли не совпадают\n")
    try:
        payload = UserCreate(
            email=args.email, full_name=args.full_name, role="admin", password=password
        )
    except ValidationError:
        parser.exit(1, "Некорректные данные: проверьте email, имя и длину пароля\n")
    try:
        with get_session_factory()() as db:
            create_user(db, payload, bootstrap=True)
    except DomainError as exc:
        parser.exit(1, exc.message + "\n")
    print("Администратор создан")


if __name__ == "__main__":
    main()
