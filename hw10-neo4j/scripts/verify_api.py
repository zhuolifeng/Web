"""在原始图样本和无已付款订单的 hw10demo 账号上核对书城 API。"""
import argparse
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://localhost:8080/api/v1"
ACCOUNT = {"username": "hw10demo", "password": os.getenv("HW10_DEMO_PASSWORD", "demo2026")}


def request(path, body=None, token=None, expected=(200,)):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(BASE + path, json.dumps(body).encode() if body else None, headers)
    try:
        response = urlopen(req, timeout=15)
    except HTTPError as err:
        response = err
    with response:
        payload = json.load(response)
        print(req.get_method(), path, response.status)
        if response.status not in expected:
            raise RuntimeError(payload["message"])
        return payload["data"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--register", action="store_true", help="首次演示时注册本地测试账号")
    args = parser.parse_args()
    request("/recommend/books", expected=(401,))
    if args.register:
        request("/users/register", ACCOUNT, expected=(201, 409))
    token = request("/users/login", ACCOUNT)["token"]
    books = request("/recommend/books", token=token)
    print(json.dumps(books, indent=2, ensure_ascii=False))
    ranking = [(b["bookId"], b["friendCount"]) for b in books]
    if ranking != [(4, 4), (3, 3), (6, 2), (7, 1)]:
        raise AssertionError("请检查测试图、书目和 hw10demo 的已支付订单")
    if request("/recommend/books?username=finn", token=token) != books:
        raise AssertionError("客户端参数不应覆盖登录身份")
    detail = request("/book/4")
    if detail["title"] != books[0]["title"] or detail["id"] != 4:
        raise AssertionError("详情与推荐数据不一致")
    print("PASS   登录保护、好友去重、已购与三度过滤、排名、详情一致性")


if __name__ == "__main__":
    main()
