"""在本机运行 BGE 中文模型。建库和实时检索共享同一份权重。"""
import hashlib
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import onnxruntime as ort
import requests
from tokenizers import Tokenizer

CACHE = Path(os.environ.get("HW11_MODEL_DIR", Path.home() / ".cache/bookstore-hw11/model"))
REPO = "https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781"
QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："


def model_file(name, digest):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / Path(name).name
    if not path.exists():
        temp = path.with_suffix(".part")
        with requests.get(f"{REPO}/{name}", stream=True, timeout=90) as response:
            response.raise_for_status()
            with temp.open("wb") as out:
                for chunk in response.iter_content(1024 * 1024):
                    out.write(chunk)
        if hashlib.sha256(temp.read_bytes()).hexdigest() != digest:
            raise ValueError(f"模型下载不完整，请重新运行：{name}")
        temp.replace(path)
    elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"模型校验失败，请检查 {path}")
    return str(path)


class Encoder:
    def __init__(self):
        self.tokenizer = Tokenizer.from_file(model_file(
            "tokenizer.json", "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26"))
        self.tokenizer.enable_truncation(max_length=512)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.model = ort.InferenceSession(model_file(
            "onnx/model.onnx", "69a0b846f4f116b5e6aabf9546ea6754d02264f3211a13a1bd69b31b8040749a"),
            sess_options=options, providers=["CPUExecutionProvider"])

    def encode(self, texts, query):
        # BGE 检索指令仅加在短查询上，书目保留原文。
        tokens = self.tokenizer.encode_batch([(QUERY_PREFIX if query else "") + t for t in texts])
        inputs = {
            "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
            "attention_mask": np.array([t.attention_mask for t in tokens], dtype=np.int64),
            "token_type_ids": np.array([t.type_ids for t in tokens], dtype=np.int64),
        }
        cls = self.model.run(["last_hidden_state"], inputs)[0][:, 0, :]
        return (cls / np.linalg.norm(cls, axis=1, keepdims=True)).tolist()


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, data):
        body = json.dumps(data, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self.respond(200, {"model": "bge-small-zh-v1.5", "dimension": 512})
        self.send_error(404)

    def do_POST(self):
        if self.path != "/embed":
            return self.send_error(404)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 250_000:
                raise ValueError()
            payload = json.loads(self.rfile.read(size))
            texts = payload["texts"]
            if not isinstance(texts, list) or not 1 <= len(texts) <= 32 or not all(
                    isinstance(t, str) and t.strip() for t in texts):
                raise ValueError()
        except (KeyError, TypeError, ValueError):
            return self.respond(400, {"error": "expected 1 to 32 non-empty texts"})
        self.respond(200, {"vectors": encoder.encode(texts, payload.get("query") is True)})


if __name__ == "__main__":
    encoder = Encoder()
    print("BGE ready at http://127.0.0.1:8112", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8112), Handler).serve_forever()
