"""Bootstrap an organization and initial admin user for production deployments."""

import argparse
import os
from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import Organization, User
from app.db.session import SessionLocal


def bootstrap_admin(org_name: str, email: str, password: str) -> None:
    clean_org = org_name.strip()
    clean_email = email.strip().lower()

    if not clean_org or not clean_email or not password:
        raise ValueError("Organization name, admin email, and password are required.")

    if len(password) < 8:
        raise ValueError("Admin password must be at least 8 characters.")

    db = SessionLocal()
    try:
        existing_user = db.scalar(select(User).where(User.email == clean_email))
        if existing_user:
            print(f"User '{clean_email}' already exists (role={existing_user.role}).")
            return

        organization = db.scalar(
            select(Organization).where(Organization.name == clean_org)
        )
        if organization is None:
            organization = Organization(name=clean_org)
            db.add(organization)
            db.flush()

        admin_user = User(
            organization_id=organization.id,
            email=clean_email,
            password_hash=hash_password(password),
            role="admin",
        )
        db.add(admin_user)
        db.commit()

        print(f"Created admin '{clean_email}' in organization '{organization.name}' ({organization.id}).")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an organization and admin user.")
    parser.add_argument(
        "--org-name",
        default=os.getenv("BOOTSTRAP_ORG_NAME", ""),
        help="Organization name (or set BOOTSTRAP_ORG_NAME).",
    )
    parser.add_argument(
        "--email",
        default=os.getenv("BOOTSTRAP_ADMIN_EMAIL", ""),
        help="Admin email (or set BOOTSTRAP_ADMIN_EMAIL).",
    )
    parser.add_argument(
        "--password",
        default=os.getenv("BOOTSTRAP_ADMIN_PASSWORD", ""),
        help="Admin password (or set BOOTSTRAP_ADMIN_PASSWORD).",
    )
    args = parser.parse_args()
    bootstrap_admin(args.org_name, args.email, args.password)


if __name__ == "__main__":
    main()
