"""Create the initial web-panel account without putting passwords in argv."""

from __future__ import annotations

import getpass
import os
import re
import sqlite3
import sys
import time

from web.app import DB_PATH, initialize_db, password_hash


def main() -> int:
    username = input("Panel username: ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,64}", username):
        print("Use 3–64 letters, digits, underscores or hyphens.", file=sys.stderr)
        return 2
    password = getpass.getpass("Password (minimum 14 characters): ")
    if len(password) < 14 or password != getpass.getpass("Repeat password: "):
        print(
            "Passwords must match and contain at least 14 characters.", file=sys.stderr
        )
        return 2
    initialize_db()
    salt, digest = password_hash(password)
    try:
        with sqlite3.connect(DB_PATH) as c:
            c.execute(
                "INSERT INTO web_users(username,salt,password_hash,created) VALUES(?,?,?,?)",
                (username, salt, digest, time.time()),
            )
    except sqlite3.IntegrityError:
        print("That username already exists.", file=sys.stderr)
        return 2
    if os.name != "nt":
        DB_PATH.chmod(0o660)
    print(f"Created panel user {username}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
