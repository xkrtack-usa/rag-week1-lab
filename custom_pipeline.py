#!/usr/bin/env python3
"""Self-built RAG retrieval pipeline for the A/B comparison against the managed knowledge base.

Local chunking -> text-embedding-v4 -> cosine top-k -> optional qwen3-rerank.
Evaluated with the same 40-question set as eval_run.py.
"""
import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from eval_run import score_question, summarize

ROOT = os.path.dirname(os.path.abspath(__file__))
HOST = os.environ["BAILIAN_MAAS_ENDPOINT"]
OUT = os.path.join(ROOT, "custom")
RESULTS = os.path.join(ROOT, "eval", "results")


def api_key():
    cfg = json.load(open(os.path.expanduser("~/.bailian/config.json")))
    found = {}

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "api_key" and isinstance(v, str) and v.startswith("sk-"):
                    found["key"] = v
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(cfg)
    return found["key"]


KEY = api_key()


def post(path, body, retries=3):
    data = json.dumps(body).encode()
    for attempt in range(retries):
        req = urllib.request.Request(
            HOST + path, data=data,
            headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:300]
            if attempt == retries - 1:
                raise RuntimeError(f"{path} HTTP {exc.code}: {detail}") from exc
            print(f"[retry] {path}: {exc.code} {detail}")
            time.sleep(3 * (attempt + 1))
        except Exception as exc:
            if attempt == retries - 1:
                raise
            print(f"[retry] {path}: {exc}")
            time.sleep(3 * (attempt + 1))


def embed(texts, model="text-embedding-v4", dimensions=1024, batch=10):
    batches = [texts[i:i + batch] for i in range(0, len(texts), batch)]
    done = [0]

    def run(part):
        resp = post("/compatible-mode/v1/embeddings",
                    {"model": model, "input": part, "dimensions": dimensions})
        items = sorted(resp["data"], key=lambda d: d["index"])
        done[0] += len(part)
        if done[0] % 200 < batch:
            print(f"[embed] {done[0]}/{len(texts)}")
        return [it["embedding"] for it in items]

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run, batches))
    vectors = [v for part in results for v in part]
    return np.asarray(vectors, dtype=np.float32)


def rerank(query, documents, top_n, model="qwen3-rerank"):
    resp = post("/api/v1/services/rerank/text-rerank/text-rerank", {
        "model": model,
        "input": {"query": query, "documents": documents},
        "parameters": {"top_n": top_n, "return_documents": False},
    })
    return resp["output"]["results"]


def strip_frontmatter(text):
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2].lstrip()
    return text


def chunk_text(text, size, overlap):
    paras = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 2 <= size:
            cur = f"{cur}\n\n{p}" if cur else p
            continue
        if cur:
            chunks.append(cur)
        tail = cur[-overlap:] if (overlap and cur) else ""
        cur = f"{tail}\n\n{p}" if tail else p
        while len(cur) > size:
            chunks.append(cur[:size])
            cur = cur[size - overlap:] if overlap else cur[size:]
    if cur:
        chunks.append(cur)
    return chunks


def build(chunk_size, overlap, tag):
    corpus = os.environ.get("CORPUS_DIR") or os.path.join(ROOT, "corpus_en")
    manifest = json.load(open(os.path.join(corpus, "manifest.json")))
    chunks = []
    for entry in manifest:
        src = os.path.join(corpus, entry["text_file"])
        text = strip_frontmatter(open(src, encoding="utf-8").read())
        for i, piece in enumerate(chunk_text(text, chunk_size, overlap)):
            chunks.append({"id": f"{entry['slug']}#{i}", "doc": entry["slug"],
                           "title": entry["title"], "text": piece})
    print(f"[chunk] {len(chunks)} chunks at size={chunk_size} overlap={overlap}")
    vectors = embed([c["text"] for c in chunks])
    os.makedirs(OUT, exist_ok=True)
    np.save(os.path.join(OUT, f"vectors_{tag}.npy"), vectors)
    json.dump(chunks, open(os.path.join(OUT, f"chunks_{tag}.json"), "w"),
              ensure_ascii=False)
    print(f"[saved] custom/{tag} ({len(chunks)} chunks, {vectors.shape})")


def evaluate(tag, top_k, use_rerank, rerank_topn, out_tag):
    chunks = json.load(open(os.path.join(OUT, f"chunks_{tag}.json")))
    vectors = np.load(os.path.join(OUT, f"vectors_{tag}.npy"))
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    vectors = vectors / np.clip(norms, 1e-9, None)

    questions = json.load(open(os.path.join(ROOT, "eval", "questions.json")))["questions"]
    rows = []
    for q in questions:
        qv = embed([q["q"]])[0]
        qv = qv / max(np.linalg.norm(qv), 1e-9)
        sims = vectors @ qv
        order = np.argsort(-sims)[:top_k]
        nodes = [{"Metadata": json.dumps({"doc_name": chunks[i]["doc"]}),
                  "Score": float(sims[i]), "Text": chunks[i]["text"]} for i in order]
        if use_rerank:
            res = rerank(q["q"], [chunks[i]["text"] for i in order], rerank_topn)
            nodes = [{"Metadata": nodes[r["index"]]["Metadata"],
                      "Score": r["relevance_score"],
                      "Text": nodes[r["index"]]["Text"]} for r in res]
        row = score_question(nodes, q["gold"])
        row.update({"id": q["id"], "lang": q["lang"], "q": q["q"], "gold": q["gold"]})
        rows.append(row)
        print(f"[{q['id']}] rank={row['first_gold_rank']} top1={row['top1_doc']}")
        time.sleep(0.3)

    summary = summarize(rows)
    os.makedirs(RESULTS, exist_ok=True)
    path = os.path.join(RESULTS, f"{out_tag}.json")
    json.dump({"tag": out_tag, "pipeline": "custom", "chunk_tag": tag,
               "top_k": top_k, "rerank": use_rerank, "rerank_topn": rerank_topn,
               "summary": summary, "rows": rows},
              open(path, "w"), ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"saved {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--chunk-size", type=int, default=600)
    b.add_argument("--overlap", type=int, default=100)
    b.add_argument("--tag", default="c600")
    e = sub.add_parser("eval")
    e.add_argument("--tag", default="c600")
    e.add_argument("--top-k", type=int, default=20)
    e.add_argument("--no-rerank", dest="rerank", action="store_false")
    e.add_argument("--rerank-topn", type=int, default=5)
    e.add_argument("--out", default="custom_c600_rerank")
    args = ap.parse_args()
    if args.cmd == "build":
        build(args.chunk_size, args.overlap, args.tag)
    else:
        evaluate(args.tag, args.top_k, args.rerank, args.rerank_topn, args.out)
