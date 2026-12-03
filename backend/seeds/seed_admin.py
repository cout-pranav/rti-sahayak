"""Idempotent admin user seeder reading ADMIN_EMAIL and ADMIN_PASSWORD from env."""

import asyncio
import os

from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import AsyncSessionLocal
from app.models.user import User

_password_hasher = PasswordHash.recommended()


async def seed_admin(
    session: AsyncSession,
    email: str | None = None,
    password: str | None = None,
) -> bool:
    """Upsert an admin user from ADMIN_EMAIL/ADMIN_PASSWORD. Returns True if created, False if updated."""
    admin_email = (email or os.environ.get("ADMIN_EMAIL", "")).strip().lower()
    admin_password = password or os.environ.get("ADMIN_PASSWORD", "")

    if not admin_email or not admin_password:
        raise RuntimeError("ADMIN_EMAIL and ADMIN_PASSWORD must be set to seed the admin user.")

    pw_hash = _password_hasher.hash(admin_password)
    existing = (await session.execute(select(User).where(User.email == admin_email))).scalar_one_or_none()

    if existing is None:
        session.add(
            User(
                email=admin_email,
                password_hash=pw_hash,
                role="admin",
                full_name="System Admin",
                preferred_language="en",
            )
        )
        await session.commit()
        return True

    existing.password_hash = pw_hash
    existing.role = "admin"
    await session.commit()
    return False


async def main() -> None:
    """CLI entrypoint for seeding the admin user."""
    async with AsyncSessionLocal() as session:
        created = await seed_admin(session)
        print(f"Admin seed complete: {'created' if created else 'updated'}.")


if __name__ == "__main__":
    asyncio.run(main())
