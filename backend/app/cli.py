"""CLI helper for initializing FleetPro database & owner account securely."""
import argparse
import getpass
from sqlalchemy import func, select

from app.core.database import SessionLocal, engine
from app.core.security import hash_password
from app.models import Base, User
from app.services.audit_service import ensure_default_reference_data, log_audit


def init_owner(username: str, email: str, full_name: str, password: str) -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        count = db.scalar(select(func.count(User.id))) or 0
        if count > 0:
            print("Owner account already exists. Aborting.")
            return
        user = User(
            username=username.strip().lower(),
            email=email.strip().lower(),
            full_name=full_name.strip(),
            password_hash=hash_password(password),
            is_owner=True,
            is_active=True,
        )
        db.add(user)
        db.flush()
        ensure_default_reference_data(db)
        log_audit(
            db,
            user_id=user.id,
            action="CLI_INIT_OWNER",
            entity_type="user",
            entity_id=user.id,
            summary=f"Initialized owner '{user.username}' via CLI",
        )
        db.commit()
        print(f"Owner '{user.username}' initialized successfully.")
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="FleetPro Management CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    p_init = sub.add_parser("init-owner", help="Initialize the single owner account")
    p_init.add_argument("--username", required=True)
    p_init.add_argument("--email", required=True)
    p_init.add_argument("--name", default="Fleet Owner")
    p_init.add_argument("--password", default=None)

    args = parser.parse_args()
    if args.command == "init-owner":
        pw = args.password or getpass.getpass("Enter owner password (min 8 chars): ")
        if len(pw) < 8:
            raise SystemExit("Password must be at least 8 characters.")
        init_owner(args.username, args.email, args.name, pw)


if __name__ == "__main__":
    main()
