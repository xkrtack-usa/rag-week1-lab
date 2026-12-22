#!/usr/bin/env python3
"""Run every retrieval setting against the English knowledge bases and store eval/results/*.json."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
KB = os.environ.get("KB_PREFIX", "rag-week1-en")

SETTINGS = [
    ("c600_rerank_top5", f"{KB}-c600", []),
    ("c300_rerank_top5", f"{KB}-c300", []),
    ("c1000_rerank_top5", f"{KB}-c1000", []),
    ("c600_rerank_top20", f"{KB}-c600", ["--rerank-topn", "20"]),
    ("c600_norerank_top20", f"{KB}-c600", ["--no-rerank", "--rerank-topn", "20"]),
    ("c600_topk5", f"{KB}-c600", ["--dense-topk", "5", "--sparse-topk", "5"]),
    ("c600_topk50", f"{KB}-c600", ["--dense-topk", "50", "--sparse-topk", "50"]),
    ("c600_topk100", f"{KB}-c600", ["--dense-topk", "100", "--sparse-topk", "100"]),
    ("c600_min005", f"{KB}-c600", ["--min-score", "0.05"]),
    ("c600_min010", f"{KB}-c600", ["--min-score", "0.10"]),
    ("c600_min015", f"{KB}-c600", ["--min-score", "0.15"]),
    ("c600_dense_only", f"{KB}-c600", ["--sparse-topk", "0"]),
    ("c600_sparse_only", f"{KB}-c600", ["--dense-topk", "0"]),
    ("c600_rewrite", f"{KB}-c600", ["--rewrite"]),
]


def run(item):
    tag, kb, extra = item
    cmd = [PY, os.path.join(ROOT, "eval_run.py"), "--kb", kb, "--tag", tag, *extra]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    ok = r.returncode == 0
    summary = {}
    if ok:
        path = os.path.join(ROOT, "eval", "results", f"{tag}.json")
        summary = json.load(open(path))["summary"]
    else:
        print(f"[fail] {tag}: {(r.stdout or r.stderr).strip()[-300:]}")
    print(f"[{'ok' if ok else 'fail'}] {tag}: {json.dumps(summary.get('all', {}), ensure_ascii=False)}", flush=True)
    return tag, ok


if __name__ == "__main__":
    only = set(sys.argv[1:])
    todo = [s for s in SETTINGS if not only or s[0] in only]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(run, todo))
    bad = [t for t, ok in results if not ok]
    print(f"\ndone: {len(results) - len(bad)}/{len(results)} ok" + (f", failed: {bad}" if bad else ""))
