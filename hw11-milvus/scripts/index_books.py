"""读取现有书城 API，经本地 BGE 批量向量化，按原书号 upsert 到 Milvus。"""
import argparse
import json
import math
import os
from decimal import Decimal
from pathlib import Path

import requests
from pymilvus import DataType, MilvusClient

COLLECTION = "book_vectors"
INDEX = "embedding_hnsw"
DIM = 512
API = os.getenv("BOOKSTORE_URL", "http://127.0.0.1:8080/api/v1")
EMBED = os.getenv("EMBEDDING_URL", "http://127.0.0.1:8112")
MILVUS = os.getenv("MILVUS_URL", "http://127.0.0.1:19530")


def prepare(client):
    if not client.has_collection(COLLECTION):
        schema = client.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field("book_id", DataType.INT64, is_primary=True)
        schema.add_field("title", DataType.VARCHAR, max_length=1024)
        schema.add_field("category", DataType.VARCHAR, max_length=256)
        schema.add_field("price", DataType.DOUBLE)
        schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=DIM)
        client.create_collection(COLLECTION, schema=schema, consistency_level="Strong")
    if INDEX not in client.list_indexes(COLLECTION):
        params = client.prepare_index_params()
        params.add_index(field_name="embedding", index_name=INDEX, index_type="HNSW",
                         metric_type="COSINE", params={"M": 16, "efConstruction": 128})
        client.create_index(COLLECTION, params, timeout=120)
    index = client.describe_index(COLLECTION, INDEX)
    if index["index_type"] != "HNSW" or index["metric_type"] != "COSINE":
        raise ValueError(f"请检查现有索引配置：{index}")
    client.load_collection(COLLECTION, timeout=120)


def encode(books):
    texts = ["\n".join(b.get(k) or "" for k in ("title", "author", "category", "description"))
             for b in books]
    response = requests.post(f"{EMBED}/embed", json={"texts": texts, "query": False}, timeout=60)
    response.raise_for_status()
    rows = []
    for b, vector in zip(books, response.json()["vectors"], strict=True):
        if len(vector) != DIM or not math.isclose(math.hypot(*vector), 1, abs_tol=1e-5):
            raise ValueError(f"书号 {b['id']} 的向量维度或范数错误")
        price = Decimal(b["price"].strip().lstrip("¥￥").replace(",", ""))
        rows.append({"book_id": b["id"], "title": b["title"], "category": b["category"] or "",
                     "price": float(price), "embedding": vector})
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", action="store_true", help="用提交包内的书城快照独立演示入库")
    args = parser.parse_args()
    if args.sample:
        source = Path(__file__).resolve().parents[1] / "sample-books.json"
        books = json.loads(source.read_text(encoding="utf-8"))
    else:
        response = requests.get(f"{API}/books", timeout=15)
        response.raise_for_status()
        books = response.json()["data"]
    books.sort(key=lambda b: b["id"])
    if not books:
        raise ValueError("书城没有可入库的书目")
    client = MilvusClient(uri=MILVUS, timeout=20)
    prepare(client)
    print(f"{COLLECTION} | BGE-small-zh-v1.5 | dim={DIM} | {len(books)} books")
    for start in range(0, len(books), 16):
        rows = encode(books[start:start + 16])
        result = client.upsert(COLLECTION, rows, timeout=30)
        assert result["upsert_count"] == len(rows), result
        print("upsert_count =", result["upsert_count"])
    # 演示数据量小，整批结束后仅 flush 一次，便于在 Attu 中查看已封存的段。
    client.flush(COLLECTION, timeout=120)
    actual = client.query(COLLECTION, filter="book_id > 0", output_fields=["book_id", "title", "category", "price"],
                          consistency_level="Strong")
    print("visible rows =", len(actual))
    assert {b["id"] for b in books} <= {row["book_id"] for row in actual}
    for row in sorted(actual, key=lambda r: r["book_id"]):
        print(f"{row['book_id']:2d}  {row['price']:6.2f}  {row['category']}  {row['title']}")
    print("load:", client.get_load_state(COLLECTION))
    print("index:", client.describe_index(COLLECTION, INDEX))
    client.close()


if __name__ == "__main__":
    main()
