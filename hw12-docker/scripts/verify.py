"""对照 HTTP、MySQL 和 Redis 实测结果，重复执行不扣库存。"""
import json
import os
import subprocess
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:" + os.getenv("HW12_PORT", "19001")


def execute(service, *args):
    return subprocess.check_output(["docker", "compose", "exec", "-T", service, *args],
                                   cwd=ROOT, text=True).strip()


def get(path):
    with urlopen(BASE + path, timeout=8) as response:
        data = json.load(response)
        print("GET", path, "HTTP", response.status, json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        return data


assert get("/actuator/health")["status"] == "UP"
stock = execute("mysql", "sh", "-c",
                'MYSQL_PWD="$MYSQL_PASSWORD" mysql --default-character-set=utf8mb4 -N -B '
                '-u "$MYSQL_USER" "$MYSQL_DATABASE" '
                '-e "SELECT title, price, stock FROM inventory WHERE book_id=4"')
print("mysql:3306   title, price, stock =", stock)
title, price, quantity = stock.split("\t")
before = int(execute("redis", "redis-cli", "--raw", "GET", "inventory:views:4") or 0)
for n in (1, 2):
    book = get("/api/inventory/4")
    assert book["bookId"] == 4 and book["title"] == title
    assert book["price"] == float(price) and book["stock"] == int(quantity)
    assert book["views"] == before + n
after = int(execute("redis", "redis-cli", "--raw", "GET", "inventory:views:4"))
assert after == before + 2
print("redis:6379   inventory:views:4 =", before, "->", after)
try:
    get("/api/inventory/999999")
    raise AssertionError("应返回 404")
except HTTPError as error:
    assert error.code == 404
    print("GET /api/inventory/999999 HTTP", error.code)
print(execute("inventory", "getent", "hosts", "mysql", "redis"))
execute("inventory", "sh", "-ec",
        'test "$(id -u)" != 0 && test -f /app/app.jar && test ! -e /build && '
        'test ! -e /app/src && ! command -v javac && ! command -v mvn')
print("PASS  MySQL data, Redis counter, service DNS, non-root JRE image")
