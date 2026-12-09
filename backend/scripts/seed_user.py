#!/usr/bin/env python3
"""Создание/обновление пользователя кабинета (паритет с scripts/seed-user.ts).

Использование: python scripts/seed_user.py <login> <password> [role]
"""
from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bcrypt

from app.db import close_db, connect_db, get_db
from app.logger import logger


async def main() -> None:
    args = sys.argv[1:]
    if len(args) < 2:
        print("Usage: seed_user.py <login> <password> [role]")
        sys.exit(1)
    login_name, password = args[0], args[1]
    role = args[2] if len(args) > 2 else "manager"

    await connect_db()
    users = get_db()["users"]
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt(10)).decode()

    existing = await users.find_one({"login": login_name})
    if existing:
        await users.update_one(
            {"login": login_name},
            {"$set": {"password_hash": password_hash, "roles": [role]}},
        )
        logger.info("User updated", login=login_name)
    else:
        await users.insert_one({
            "login": login_name,
            "password_hash": password_hash,
            "roles": [role],
            "disabled": False,
            "disabled_at": None,
            "created_at": datetime.now(timezone.utc),
        })
        logger.info("User created", login=login_name)

    await close_db()


if __name__ == "__main__":
    asyncio.run(main())
