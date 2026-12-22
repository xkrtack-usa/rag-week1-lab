#!/usr/bin/env python3
"""RAG Q&A demo server: OpenAPI Retrieve (knowledge base) + streaming chat (SSE)."""
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
CFG_PATH = BASE / "config.json"
if not CFG_PATH.exists():
    CFG_PATH = BASE / "config.example.json"
CFG = json.loads(CFG_PATH.read_text(encoding="utf-8"))
BAILIAN_CFG = Path.home() / ".bailian" / "config.json"
PAYLOAD = Path(f"/tmp/app_retrieve_payload_{os.getpid()}.json")
# the aliyun on PATH (~/.local/bin, 3.3.22) has no bailian action metadata
ALIYUN = os.environ.get("ALIYUN_BIN") or (
    "/opt/homebrew/bin/aliyun" if os.path.exists("/opt/homebrew/bin/aliyun") else "aliyun")
# the Framework python has no default CA bundle, so TLS verification needs certifi
try:
    import certifi

    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CTX = None

SYSTEM_PROMPT = (
    "당신은 Alibaba Cloud Model Studio 공식 문서(영어)를 근거로 답하는 한국어 어시스턴트입니다.\n"
    "아래 [참고 문서]에 있는 내용만 사용해서 답하세요. 문서에 없는 내용은 모른다고 말하세요.\n"
    "답변 마지막에는 사용한 문서 번호를 [1][2] 형식으로 인용하세요."
)
SYSTEM_PROMPT_EN = (
    "You are an English assistant that answers from the official Alibaba Cloud Model Studio documentation.\n"
    "Use only what is in the [Reference documents] below. If something is not in the documents, say you do not know.\n"
    "At the end of the answer, cite the document numbers you used in the form [1][2]."
)
PROMPTS = {"ko": SYSTEM_PROMPT, "en": SYSTEM_PROMPT_EN}


def lang_of(path: str) -> str:
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
    return "en" if query.get("lang") == ["en"] else "ko"


def api_key() -> str:
    if os.environ.get("DASHSCOPE_API_KEY"):
        return os.environ["DASHSCOPE_API_KEY"]
    data = json.loads(BAILIAN_CFG.read_text(encoding="utf-8"))

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "api_key" and isinstance(v, str) and v.startswith("sk-"):
                    yield v
                else:
                    yield from walk(v)
        elif isinstance(node, list):
            for item in node:
                yield from walk(item)

    for key in walk(data):
        return key
    raise RuntimeError("no API key found in ~/.bailian/config.json")


def retrieve(query: str):
    payload = {
        "WorkspaceId": CFG["workspace_id"],
        "IndexId": CFG["index_id"],
        "Query": query,
        "DenseSimilarityTopK": CFG.get("dense_topk", 20),
        "SparseSimilarityTopK": CFG.get("sparse_topk", 20),
        "EnableReranking": bool(CFG.get("rerank", True)),
        "EnableRewrite": bool(CFG.get("rewrite", False)),
    }
    if payload["EnableReranking"]:
        payload["RerankTopN"] = CFG.get("rerank_topn", 5)
        if CFG.get("rerank_min_score"):
            payload["RerankMinScore"] = CFG["rerank_min_score"]

    PAYLOAD.write_text(
        json.dumps({k: v for k, v in payload.items() if not isinstance(v, (list, dict))},
                   ensure_ascii=False),
        encoding="utf-8",
    )
    cmd = [
        ALIYUN, "bailian", "Retrieve",
        "--profile", CFG.get("aliyun_profile", "default"),
        "--region", CFG.get("region", "ap-southeast-1"),
        "--cli-input-json", str(PAYLOAD),
    ]
    for key, value in payload.items():
        if isinstance(value, (list, dict)):
            cmd += [f"--{key}", json.dumps(value, ensure_ascii=False)]

    started = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[:500])
    data = json.loads(proc.stdout)
    nodes = []
    for n in (data.get("Data") or {}).get("Nodes") or []:
        meta = n.get("Metadata")
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except json.JSONDecodeError:
                meta = {}
        meta = meta or {}
        nodes.append({
            "score": n.get("Score"),
            "doc_name": meta.get("doc_name") or meta.get("title") or "",
            "title": meta.get("title") or "",
            "content": (meta.get("content") or n.get("Text") or "")[:1200],
        })
    return nodes, int((time.time() - started) * 1000)


def post_json(path: str, payload: dict, stream: bool = False):
    url = CFG["base_url"].rstrip("/") + path
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key()}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if stream else "application/json",
        },
        method="POST",
    )
    return urllib.request.urlopen(req, timeout=180, context=SSL_CTX)


def sse(handler: BaseHTTPRequestHandler, obj: dict):
    payload = f"data: {json.dumps(obj, ensure_ascii=False)}\n\n".encode("utf-8")
    handler.wfile.write(f"{len(payload):X}\r\n".encode("ascii") + payload + b"\r\n")
    handler.wfile.flush()


def end_stream(handler: BaseHTTPRequestHandler):
    handler.wfile.write(b"0\r\n\r\n")
    handler.wfile.flush()


def build_context(nodes, lang="ko"):
    label = "Document" if lang == "en" else "문서"
    blocks = []
    for i, n in enumerate(nodes, 1):
        blocks.append(f"[{i}] {label}: {n['doc_name']} / {n['title']}\n{n['content']}")
    return "\n\n".join(blocks)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("[app] " + fmt % args + "\n")

    def _send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = self.path.split("?", 1)[0]
        if route in ("/", "/index.html"):
            page = "index_en.html" if lang_of(self.path) == "en" else "index.html"
            body = (BASE / page).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/config":
            self._send_json({
                "kb_name": CFG.get("kb_name"),
                "index_id": CFG.get("index_id"),
                "model": CFG.get("model"),
                "rerank": CFG.get("rerank"),
            })
            return
        self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        route = self.path.split("?", 1)[0]
        lang = lang_of(self.path)

        if route == "/api/search":
            try:
                nodes, ms = retrieve(payload.get("query", ""))
                self._send_json({"nodes": nodes, "total": len(nodes), "cost_time": ms})
            except Exception as exc:
                self._send_json({"error": str(exc)}, 500)
            return

        if route != "/api/ask":
            self._send_json({"error": "not found"}, 404)
            return

        question = ""
        for msg in payload.get("messages", []):
            content = msg.get("content")
            if isinstance(content, list):
                question = "".join(c.get("text", "") for c in content if isinstance(c, dict))
            else:
                question = content or ""
        question = question.strip()

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            sse(self, {"type": "step", "step": "retrieve", "step_change": "retrieve"})
            sse(self, {"type": "tool_call", "name": "retrieve",
                       "args": {"query": question, "index_id": CFG["index_id"]}})
            try:
                nodes, ms = retrieve(question)
            except Exception as exc:
                sse(self, {"type": "error", "message": f"retrieve failed: {exc}"})
                sse(self, {"type": "done"})
                end_stream(self)
                return
            sse(self, {"type": "docs", "docs": nodes})
            sse(self, {"type": "usage", "usage": {"retrieve_ms": ms}})

            sse(self, {"type": "step", "step": "generate", "step_change": "generate"})
            ref, ask = ("Reference documents", "Question") if lang == "en" else ("참고 문서", "질문")
            messages = [
                {"role": "system", "content": PROMPTS[lang]},
                {"role": "user", "content": f"[{ref}]\n{build_context(nodes, lang)}\n\n[{ask}]\n{question}"},
            ]
            resp = post_json("/compatible-mode/v1/chat/completions", {
                "model": CFG.get("model", "qwen-plus"),
                "messages": messages,
                "stream": True,
                "stream_options": {"include_usage": True},
                "temperature": 0.2,
            }, stream=True)

            for raw in resp:
                line = raw.decode("utf-8", "ignore").strip()
                if not line or not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    continue
                try:
                    frame = json.loads(chunk)
                except json.JSONDecodeError:
                    continue
                for choice in frame.get("choices") or []:
                    text = (choice.get("delta") or {}).get("content")
                    if text:
                        sse(self, {"type": "delta", "text": text})
                if frame.get("usage"):
                    sse(self, {"type": "usage", "usage": frame["usage"]})
            sse(self, {"type": "done"})
        except urllib.error.HTTPError as e:
            sse(self, {"type": "error", "message": e.read().decode("utf-8", "ignore")[:500]})
        except Exception as exc:
            sse(self, {"type": "error", "message": str(exc)[:500]})
        end_stream(self)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    print(f"serving on http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
