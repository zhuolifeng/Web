"""核对书城评价接口。会在《百年孤独》下写入演示账号 hw9demo 的一条评价和一条回复。"""
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://localhost:8080/api/v1"
ACCOUNT = {"username": "hw9demo", "password": "demo2026"}
BOOK = 1


def request(path, body=None, token=None, expected=(200,)):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(BASE + path, json.dumps(body).encode() if body is not None else None, headers)
    try:
        response = urlopen(req, timeout=15)
    except HTTPError as err:
        response = err
    with response:
        payload = json.load(response)
        print(f"{req.get_method():4} {path}   {response.status}   {payload['message']}")
        if response.status not in expected:
            raise RuntimeError(payload["message"])
        return payload["data"]


def read(book):
    """聚合统计必须与返回的评价明细一致。"""
    data = request(f"/book/{book}/reviews")
    stats, rows = data["stats"], data["reviews"]
    assert stats["reviewCount"] == len(rows)
    assert stats["totalReplies"] == sum(len(r["replies"]) for r in rows)
    if rows:
        assert abs(stats["averageRating"] - sum(r["rating"] for r in rows) / len(rows)) < 1e-9
    print("     ", json.dumps(stats))
    return stats


def main():
    review = {"rating": 4, "text": "人名重复，对照着家谱读才跟得上。"}
    path = f"/book/{BOOK}/reviews"
    read(4)
    request(path, review, expected=(401,))
    request("/users/register", ACCOUNT, expected=(201, 409))
    token = request("/users/login", ACCOUNT)["token"]
    request(path, {"rating": 6, "text": "超出范围"}, token, expected=(400,))
    request("/book/999999/reviews", review, token, expected=(404,))
    request(path, review, token, expected=(200, 409))
    before = read(BOOK)
    request(path, review, token, expected=(409,))
    review_id = f"web-{BOOK}-{ACCOUNT['username']}"
    request(f"{path}/{review_id}/replies", {"text": "补充一下，书前就附了家谱。"}, token)
    request(f"{path}/missing/replies", {"text": "目标不存在"}, token, expected=(404,))
    after = read(BOOK)
    assert after["totalReplies"] == before["totalReplies"] + 1
    assert after["averageRating"] == before["averageRating"]
    print("PASS   统计与明细一致、登录保护、参数校验、每人一评、回复不影响均分")


if __name__ == "__main__":
    main()
