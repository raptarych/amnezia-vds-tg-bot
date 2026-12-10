# Веб-панель Amnezia

Отдельное FastAPI-приложение на HTTPS/8841. Бизнес-операции проксируются на
существующий HTTP API через loopback; API-secret читается из systemd credential,
браузеру не выдаётся. Пользователи и сессии хранятся в таблицах той же
`/var/lib/amnezia-vds/telemost.sqlite3`, где находится реестр Telemost.

Запуск для разработки:

```powershell
cd web
python -m venv .venv
.venv\Scripts\python -m pip install -e .
$env:AMNEZIA_WEB_DB = "D:\temp\telemost.sqlite3"
$env:AMNEZIA_WEB_API_SECRET_FILE = "D:\temp\api-secret"
uvicorn web.app:app --reload
```

Эксплуатация, первичная учётная запись, TLS и systemd — в [DEPLOYMENT.md](../DEPLOYMENT.md).
Все вошедшие пользователи имеют одинаковые полномочия: создавать пользователей,
сбрасывать пароли, отключать учётные записи и выполнять операции с VPN.
