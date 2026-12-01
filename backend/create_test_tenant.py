from getpass import getpass
from sqlalchemy import select

from app.db.session import SessionLocal
from app.db.models import Organization, User
from app.core.security import hash_password

db = SessionLocal()

try:
    org_name = "Tenant Isolation Test Org"
    email = input("Enter test admin email: ").strip().lower()
    password = getpass("Enter test admin password: ")
    confirm = getpass("Confirm test admin password: ")

    if not email or not password:
        raise ValueError("Email and password cannot be empty.")

    if password != confirm:
        raise ValueError("Passwords do not match.")

    existing_org = db.scalar(
        select(Organization).where(Organization.name == org_name)
    )

    if existing_org:
        raise ValueError(f"Organization '{org_name}' already exists.")

    organization = Organization(name=org_name)
    db.add(organization)
    db.flush()

    user = User(
        organization_id=organization.id,
        email=email,
        password_hash=hash_password(password),
        role="admin",
    )

    db.add(user)
    db.commit()

    print("\nSecond test organization created successfully.")
    print(f"Organization: {organization.name}")
    print(f"Organization ID: {organization.id}")
    print(f"Admin email: {user.email}")
    print(f"Role: {user.role}")

except Exception:
    db.rollback()
    raise

finally:
    db.close()
