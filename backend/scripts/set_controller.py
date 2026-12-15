"""Назначить роль контроллёра зарегистрированному пользователю."""

import argparse

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.user import User, UserRole


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email", help="email зарегистрированного пользователя")
    args = parser.parse_args()
    email = args.email.strip().lower()

    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.email == email).with_for_update())
        if user is None:
            parser.error(f"Аккаунт {email} не найден. Сначала зарегистрируйте его через /register.")
        if not user.is_active:
            parser.error(f"Аккаунт {email} отключён.")
        if user.role == UserRole.ADMIN:
            parser.error(f"У {email} уже есть доступ к проверке билетов как у администратора.")
        user.role = UserRole.CONTROLLER

    print(f"{email}: роль controller. Выйдите из аккаунта и войдите заново.")


if __name__ == "__main__":
    main()
