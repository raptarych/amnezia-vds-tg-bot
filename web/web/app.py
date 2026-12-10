"""Session-authenticated browser UI backed by the local management API."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

DB_PATH = Path(
    os.environ.get("AMNEZIA_WEB_DB", "/var/lib/amnezia-vds/telemost.sqlite3")
)
API_URL = os.environ.get("AMNEZIA_WEB_API_URL", "http://127.0.0.1:8123").rstrip("/")
API_SECRET_FILE = Path(
    os.environ.get("AMNEZIA_WEB_API_SECRET_FILE", "/etc/amnezia-vds/api_secret")
)
COOKIE_NAME = "amnezia_web_session"
SESSION_SECONDS = 12 * 60 * 60
TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
app = FastAPI(title="Amnezia VPN Admin", docs_url=None, redoc_url=None)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=os.environ.get("AMNEZIA_WEB_ALLOWED_HOSTS", "*").split(","),
)
app.mount(
    "/static",
    StaticFiles(directory=str(Path(__file__).parent / "static")),
    name="static",
)


@contextmanager
def db():
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS web_users (
            id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
            salt BLOB NOT NULL, password_hash BLOB NOT NULL,
            active INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS web_sessions (
            token_hash BLOB PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES web_users(id),
            csrf TEXT NOT NULL, expires REAL NOT NULL, created REAL NOT NULL)""")


def password_hash(password: str, salt: bytes | None = None) -> tuple[bytes, bytes]:
    salt = salt or secrets.token_bytes(16)
    return salt, hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def session(request: Request):
    token = request.cookies.get(COOKIE_NAME, "")
    if len(token) != 64:
        return None
    digest = hashlib.sha256(token.encode()).digest()
    with db() as c:
        row = c.execute(
            """SELECT s.csrf,u.id,u.username FROM web_sessions s
            JOIN web_users u ON u.id=s.user_id WHERE s.token_hash=? AND
            s.expires>? AND u.active=1""",
            (digest, time.time()),
        ).fetchone()
    return dict(row) if row else None


def page(request: Request, name: str, **context):
    user = session(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return TEMPLATES.TemplateResponse(request, name, {"user": user, **context})


def valid_csrf(user: dict | None, token: str) -> bool:
    return bool(user and token and hmac.compare_digest(user["csrf"], token))


def api_secret() -> str:
    return API_SECRET_FILE.read_text(encoding="utf-8").strip()


async def api(method: str, path: str, **kwargs) -> httpx.Response:
    async with httpx.AsyncClient(base_url=API_URL, timeout=45) as client:
        return await client.request(
            method, path, headers={"X-API-Secret": api_secret()}, **kwargs
        )


@app.middleware("http")
async def secure_responses(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self'; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'"
    )
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.on_event("startup")
def startup():
    initialize_db()


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, notice: str = "", error: str = ""):
    user = session(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    keys, calls = await api("GET", "/keys"), await api("GET", "/telemost/accesses")
    if keys.status_code != 200 or calls.status_code != 200:
        return page(request, "error.html", error="Не удалось получить состояние API.")
    users = []
    with db() as c:
        users = [
            dict(r)
            for r in c.execute(
                "SELECT id,username,active,created FROM web_users ORDER BY username"
            )
        ]
    return page(
        request,
        "dashboard.html",
        peers=keys.json(),
        calls=calls.json(),
        users=users,
        notice=notice,
        error=error,
    )


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, error: str = ""):
    if session(request):
        return RedirectResponse("/", status_code=303)
    return TEMPLATES.TemplateResponse(request, "login.html", {"error": error})


@app.post("/login")
async def login(request: Request, username: str = Form(), password: str = Form()):
    # SQLite stores a small rolling window of failed attempts in app memory;
    # the systemd service is a single worker, so this is process-wide.
    now = time.time()
    attempts = request.app.state.login_attempts
    ip = request.client.host if request.client else "unknown"
    attempts[ip] = [t for t in attempts.get(ip, []) if now - t < 300]
    if len(attempts[ip]) >= 8:
        return RedirectResponse(
            "/login?error=Слишком+много+попыток.+Подождите+5+минут.", status_code=303
        )
    with db() as c:
        row = c.execute(
            "SELECT * FROM web_users WHERE username=? AND active=1", (username.strip(),)
        ).fetchone()
    if not row:
        password_hash(password, b"amnezia-dummy-salt")
        attempts[ip].append(now)
        return RedirectResponse(
            "/login?error=Неверный+логин+или+пароль", status_code=303
        )
    salt, digest = password_hash(password, row["salt"])
    if not hmac.compare_digest(digest, row["password_hash"]):
        attempts[ip].append(now)
        return RedirectResponse(
            "/login?error=Неверный+логин+или+пароль", status_code=303
        )
    token, csrf = secrets.token_hex(32), secrets.token_urlsafe(32)
    with db() as c:
        c.execute("DELETE FROM web_sessions WHERE expires<?", (now,))
        c.execute(
            "INSERT INTO web_sessions VALUES (?,?,?,?,?)",
            (
                hashlib.sha256(token.encode()).digest(),
                row["id"],
                csrf,
                now + SESSION_SECONDS,
                now,
            ),
        )
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    attempts.pop(ip, None)
    return response


@app.post("/logout")
async def logout(request: Request, csrf: str = Form()):
    user = session(request)
    if not valid_csrf(user, csrf):
        return Response("CSRF validation failed", status_code=403)
    token = request.cookies.get(COOKIE_NAME, "")
    with db() as c:
        c.execute(
            "DELETE FROM web_sessions WHERE token_hash=?",
            (hashlib.sha256(token.encode()).digest(),),
        )
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


@app.post("/keys/create")
async def create_key(request: Request, csrf: str = Form(), name: str = Form()):
    user = session(request)
    if not valid_csrf(user, csrf):
        return Response("CSRF validation failed", status_code=403)
    result = await api("POST", "/keys", params={"name": name})
    return RedirectResponse(
        "/?notice="
        + quote(
            "Ключ создан" if result.status_code == 201 else "Ошибка создания ключа"
        ),
        status_code=303,
    )


@app.get("/keys/{name}/{ext}")
async def download_key(request: Request, name: str, ext: str):
    if not session(request):
        return RedirectResponse("/login", status_code=303)
    result = await api("GET", f"/keys/{quote(name, safe='')}", params={"ext": ext})
    return Response(
        result.content,
        status_code=result.status_code,
        media_type=result.headers.get("content-type", "application/octet-stream"),
        headers={
            "Content-Disposition": result.headers.get(
                "content-disposition", "attachment"
            )
        },
    )


@app.post("/keys/{name}/delete")
async def delete_key(request: Request, name: str, csrf: str = Form()):
    user = session(request)
    if not valid_csrf(user, csrf):
        return Response("CSRF validation failed", status_code=403)
    result = await api("DELETE", f"/keys/{quote(name, safe='')}")
    return RedirectResponse(
        "/?notice="
        + quote(
            "Ключ удалён" if result.status_code == 200 else "Ошибка удаления ключа"
        ),
        status_code=303,
    )


@app.post("/server/{action}")
async def server_action(request: Request, action: str, csrf: str = Form()):
    user = session(request)
    if not valid_csrf(user, csrf):
        return Response("CSRF validation failed", status_code=403)
    if action not in {"check", "restart"}:
        return Response("Not found", status_code=404)
    result = await api("POST", f"/server/{action}")
    text = "Проверка завершена" if action == "check" else "Сервис перезапущен"
    return RedirectResponse(
        "/?notice=" + quote(text if result.status_code == 200 else "Ошибка операции"),
        status_code=303,
    )


@app.post("/telemost/create")
async def create_call(request: Request, csrf: str = Form(), label: str = Form()):
    user = session(request)
    if not valid_csrf(user, csrf):
        return Response("CSRF validation failed", status_code=403)
    key = "web:" + secrets.token_hex(24)
    result = await api(
        "POST",
        "/telemost/accesses",
        json={"label": label},
        headers={"Idempotency-Key": key},
    )
    return RedirectResponse(
        "/?notice="
        + quote(
            "Встреча создаётся"
            if result.status_code == 202
            else "Не удалось создать доступ (лимит или ошибка)"
        ),
        status_code=303,
    )


@app.post("/telemost/{access_id}/{action}")
async def telemost_action(
    request: Request, access_id: str, action: str, csrf: str = Form()
):
    user = session(request)
    if not valid_csrf(user, csrf):
        return Response("CSRF validation failed", status_code=403)
    if action not in {"restart", "recreate", "revoke"}:
        return Response("Not found", status_code=404)
    result = await api(
        "POST", f"/telemost/accesses/{access_id}/actions", json={"action": action}
    )
    return RedirectResponse(
        "/?notice="
        + quote(
            "Операция запущена" if result.status_code == 202 else "Ошибка операции"
        ),
        status_code=303,
    )


@app.get("/telemost/{access_id}/qr")
async def telemost_qr(request: Request, access_id: str):
    if not session(request):
        return RedirectResponse("/login", status_code=303)
    result = await api("GET", f"/telemost/accesses/{access_id}/qr")
    return Response(
        result.content,
        status_code=result.status_code,
        media_type=result.headers.get("content-type", "image/png"),
        headers={"Cache-Control": "no-store"},
    )


@app.post("/users/create")
async def create_user(
    request: Request, csrf: str = Form(), username: str = Form(), password: str = Form()
):
    user = session(request)
    if not valid_csrf(user, csrf):
        return Response("CSRF validation failed", status_code=403)
    username, password = username.strip(), password
    if (
        len(username) < 3
        or len(username) > 64
        or not username.replace("_", "a").replace("-", "a").isalnum()
        or len(password) < 14
    ):
        return RedirectResponse(
            "/?error=" + quote("Логин: 3–64 символа; пароль: минимум 14 символов"),
            status_code=303,
        )
    salt, digest = password_hash(password)
    try:
        with db() as c:
            c.execute(
                "INSERT INTO web_users(username,salt,password_hash,created) VALUES(?,?,?,?)",
                (username, salt, digest, time.time()),
            )
    except sqlite3.IntegrityError:
        return RedirectResponse(
            "/?error=" + quote("Такой пользователь уже есть"), status_code=303
        )
    return RedirectResponse("/?notice=" + quote("Пользователь создан"), status_code=303)


@app.post("/users/{user_id}/disable")
async def disable_user(request: Request, user_id: int, csrf: str = Form()):
    user = session(request)
    if not valid_csrf(user, csrf):
        return Response("CSRF validation failed", status_code=403)
    if user["id"] == user_id:
        return RedirectResponse(
            "/?error=" + quote("Нельзя отключить свою текущую учётную запись"),
            status_code=303,
        )
    with db() as c:
        active = c.execute("SELECT count(*) FROM web_users WHERE active=1").fetchone()[
            0
        ]
        target = c.execute(
            "SELECT active FROM web_users WHERE id=?", (user_id,)
        ).fetchone()
        if target and target[0] and active <= 1:
            return RedirectResponse(
                "/?error="
                + quote("Нельзя отключить последнюю активную учётную запись"),
                status_code=303,
            )
        c.execute("UPDATE web_users SET active=0 WHERE id=?", (user_id,))
        c.execute("DELETE FROM web_sessions WHERE user_id=?", (user_id,))
    return RedirectResponse(
        "/?notice=" + quote("Доступ пользователя отключён"), status_code=303
    )


@app.post("/users/{user_id}/password")
async def reset_user_password(
    request: Request, user_id: int, csrf: str = Form(), password: str = Form()
):
    user = session(request)
    if not valid_csrf(user, csrf):
        return Response("CSRF validation failed", status_code=403)
    if len(password) < 14:
        return RedirectResponse(
            "/?error=" + quote("Пароль должен содержать минимум 14 символов"),
            status_code=303,
        )
    salt, digest = password_hash(password)
    with db() as c:
        c.execute(
            "UPDATE web_users SET salt=?,password_hash=? WHERE id=?",
            (salt, digest, user_id),
        )
        c.execute("DELETE FROM web_sessions WHERE user_id=?", (user_id,))
    return RedirectResponse(
        "/?notice=" + quote("Пароль изменён, завершены активные сессии"),
        status_code=303,
    )


app.state.login_attempts = {}
