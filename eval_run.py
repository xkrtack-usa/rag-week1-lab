#!/usr/bin/env python3
"""Evaluate retrieval quality of a Model Studio knowledge base with the 40-question set.

Runs the bailian OpenAPI Retrieve action per question and reports doc-level
recall@1/3/5 and MRR, overall and split by question language.
"""
import argparse
import json
import os
import subprocess
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
WS = os.environ["BAILIAN_WORKSPACE_ID"]
PROFILE = os.environ.get("ALIYUN_PROFILE", "default")
REGION = "ap-southeast-1"
RESULTS = os.path.join(ROOT, "eval", "results")
# the aliyun on PATH (~/.local/bin, 3.3.22) has no bailian action metadata
ALIYUN = os.environ.get("ALIYUN_BIN") or (
    "/opt/homebrew/bin/aliyun" if os.path.exists("/opt/homebrew/bin/aliyun") else "aliyun")


def aliyun(action, payload):
    path = f"/tmp/bl_payload_{action}_{os.getpid()}.json"
    scalars = {k: v for k, v in payload.items() if not isinstance(v, (list, dict))}
    json.dump(scalars, open(path, "w"), ensure_ascii=False)
    cmd = [ALIYUN, "bailian", action, "--profile", PROFILE, "--region", REGION,
           "--cli-input-json", path]
    for k, v in payload.items():
        if isinstance(v, (list, dict)):
            cmd += [f"--{k}", json.dumps(v, ensure_ascii=False)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"{action} failed: {r.stdout.strip()} {r.stderr.strip()}")
    return json.loads(r.stdout.strip())


def slug_of(doc_name):
    if not doc_name:
        return ""
    return os.path.splitext(os.path.basename(doc_name))[0]


def retrieve(index_id, query, cfg):
    payload = {
        "WorkspaceId": WS,
        "IndexId": index_id,
        "Query": query,
        "DenseSimilarityTopK": cfg["dense_topk"],
        "SparseSimilarityTopK": cfg["sparse_topk"],
        "EnableReranking": cfg["rerank"],
        "EnableRewrite": cfg["rewrite"],
    }
    payload["RerankTopN"] = cfg["rerank_topn"]
    if cfg["rerank"] and cfg["min_score"] is not None:
        payload["RerankMinScore"] = cfg["min_score"]
    resp = aliyun("Retrieve", payload)
    return resp.get("Data", {}).get("Nodes", []) or []


def score_question(nodes, gold):
    gold = set(gold)
    first_rank = None
    for i, node in enumerate(nodes, start=1):
        meta = node.get("Metadata")
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except json.JSONDecodeError:
                meta = {}
        slug = slug_of((meta or {}).get("doc_name", ""))
        if slug in gold:
            first_rank = i
            break
    top1 = nodes[0].get("Score") if nodes else None
    return {
        "first_gold_rank": first_rank,
        "hit@1": bool(first_rank and first_rank <= 1),
        "hit@3": bool(first_rank and first_rank <= 3),
        "hit@5": bool(first_rank and first_rank <= 5),
        "mrr": (1.0 / first_rank) if first_rank else 0.0,
        "returned": len(nodes),
        "top1_score": top1,
        "top1_doc": slug_of(_meta(nodes[0]).get("doc_name", "")) if nodes else "",
    }


def _meta(node):
    meta = node.get("Metadata")
    if isinstance(meta, str):
        try:
            return json.loads(meta)
        except json.JSONDecodeError:
            return {}
    return meta or {}


def summarize(rows):
    def agg(subset):
        if not subset:
            return {}
        n = len(subset)
        return {
            "n": n,
            "recall@1": round(sum(r["hit@1"] for r in subset) / n, 3),
            "recall@3": round(sum(r["hit@3"] for r in subset) / n, 3),
            "recall@5": round(sum(r["hit@5"] for r in subset) / n, 3),
            "mrr": round(sum(r["mrr"] for r in subset) / n, 3),
        }

    summary = {"all": agg(rows)}
    for lang in sorted({r["lang"] for r in rows}):
        summary[lang] = agg([r for r in rows if r["lang"] == lang])
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", required=True, help="knowledge base name in kb/kbs.json")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--dense-topk", type=int, default=20)
    ap.add_argument("--sparse-topk", type=int, default=20)
    ap.add_argument("--no-rerank", dest="rerank", action="store_false")
    ap.add_argument("--rerank-topn", type=int, default=5)
    ap.add_argument("--rerank-mode", default="")
    ap.add_argument("--rerank-model", default="")
    ap.add_argument("--min-score", type=float, default=None)
    ap.add_argument("--rewrite", action="store_true")
    ap.add_argument("--sleep", type=float, default=0.6)
    args = ap.parse_args()

    kbs = json.load(open(os.path.join(ROOT, "kb", "kbs.json")))
    index_id = kbs[args.kb]["index_id"]
    questions = json.load(open(os.path.join(ROOT, "eval", "questions.json")))["questions"]
    cfg = {
        "dense_topk": args.dense_topk,
        "sparse_topk": args.sparse_topk,
        "rerank": args.rerank,
        "rerank_topn": args.rerank_topn,
        "rerank_mode": args.rerank_mode,
        "rerank_model": args.rerank_model,
        "min_score": args.min_score,
        "rewrite": args.rewrite,
    }

    rows = []
    for q in questions:
        for attempt in range(3):
            try:
                nodes = retrieve(index_id, q["q"], cfg)
                break
            except Exception as exc:
                print(f"[retry] {q['id']}: {exc}")
                time.sleep(5 * (attempt + 1))
        else:
            nodes = []
        res = score_question(nodes, q["gold"])
        res.update({"id": q["id"], "lang": q["lang"], "q": q["q"], "gold": q["gold"]})
        rows.append(res)
        print(f"[{q['id']}] rank={res['first_gold_rank']} top1={res['top1_doc']} "
              f"score={res['top1_score']} n={res['returned']}")
        time.sleep(args.sleep)

    summary = summarize(rows)
    os.makedirs(RESULTS, exist_ok=True)
    out = {
        "tag": args.tag,
        "kb": args.kb,
        "index_id": index_id,
        "config": cfg,
        "summary": summary,
        "rows": rows,
    }
    path = os.path.join(RESULTS, f"{args.tag}.json")
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"saved {path}")


if __name__ == "__main__":
    main()
