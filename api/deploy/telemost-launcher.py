#!/usr/bin/env python3
"""Resume an instance's existing meeting; never read the management database."""

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

access_id = sys.argv[1]
if not re.fullmatch(r"[a-f0-9]{32}", access_id):
    raise SystemExit("Invalid instance id")
base = Path("/var/lib/whitelist-bypass/instances") / access_id
config = json.loads((base / "config.json").read_text())
output = base / "runtime/call-link.txt"
link = config.get("link")
if output.exists():
    lines = output.read_text().splitlines()
    if lines:
        link = lines[-1]
args = [
    "/opt/whitelist-bypass/v0.5.3/headless-telemost-creator",
    "--cookies",
    "/etc/whitelist-bypass/cookies-yandex.json",
    "--resources",
    "moderate",
    "--upstream-socks",
    "127.0.0.1:1080",
    "--write-file",
    str(output),
]
if link:
    p = urlsplit(link)
    if (
        p.scheme != "https"
        or p.netloc != "telemost.yandex.ru"
        or not re.fullmatch(r"/j/[A-Za-z0-9_-]+", p.path)
        or p.query
        or p.fragment
    ):
        raise SystemExit("Invalid saved meeting")
    args.extend(["--tm-link", link])
os.execv(args[0], args)
