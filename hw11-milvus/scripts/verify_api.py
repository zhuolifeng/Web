"""对照关键词、语义检索和 MySQL 详情。预期使用初始的 12 本演示书目。"""
import json
import os
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

API = os.getenv("BOOKSTORE_URL", "http://127.0.0.1:8080/api/v1")
PATH = "/books/semantic-search"
Q = "输掉祖产后怎样熬过苦难"
TECH = "想看一本关于分布式系统底层原理的经典技术书"


def get(path, **params):
    with urlopen(API + path + "?" + urlencode(params), timeout=20) as response:
        payload = json.load(response)
        assert response.status == payload["code"] == 200
        return payload["data"]


def check(query, expected, **params):
    rows = get(PATH, q=query, **params)
    print(f"GET {PATH}  q={query}  {params}  HTTP 200")
    for row in rows:
        print(f"  {row['bookId']:2d}  {row['score']:.6f}  {row['title']}  {row['category']}  {row['price']}")
    if not rows:
        print("  []")
    assert [r["bookId"] for r in rows] == expected, rows
    scores = [r["score"] for r in rows]
    assert scores == sorted(scores, reverse=True) and all(-1.00001 <= s <= 1.00001 for s in scores)
    return rows


def main():
    assert len(get("/books")) == 12
    assert get("/books", keyword=Q) == []
    print(f"GET /books  keyword={Q}  HTTP 200  []")
    first = check(Q, [3, 12, 1], topK=3)[0]
    detail = get("/book/3")
    fields = ("title", "author", "category", "description")
    assert all(first[k] == detail[k] for k in (*fields, "price"))
    document = "\n".join(detail[k] for k in fields)
    assert not set(Q).intersection(document)
    print("GET /book/3  HTTP 200  shared characters = 0")
    print(document)
    check("大脑怎样做决定", [5], topK=1)
    check("讲述宇宙文明生存博弈的硬核科幻", [12, 4, 2])
    check(TECH, [9, 11, 10], category="计算机技术", maxPrice=128, topK=3)
    check(TECH, [11, 10], category="计算机技术", maxPrice=100, topK=3)
    # 只取 1 本时，排除原第一名后仍返回新的第一名。
    check(TECH, [11], category="计算机技术", maxPrice=100, topK=1)
    check(Q, [3], category="文学小说", maxPrice=35)
    check(Q, [], maxPrice=0)
    for params in ({"q": " "}, {"q": Q, "topK": 21}, {"q": Q, "category": '非法"分类'},
                   {"q": Q, "maxPrice": -1}, {"q": Q, "maxPrice": "abc"}):
        try:
            get(PATH, **params)
        except HTTPError as err:
            assert err.code == 400
            print("HTTP 400", params)
        else:
            raise AssertionError(params)
    print("PASS  keyword vs semantic, details, ranking, filters, empty result, validation")


if __name__ == "__main__":
    main()
