#!/usr/bin/env python3
"""Collect per-knowledge-base statistics (documents, chunk totals) via the bailian OpenAPI."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
WS = os.environ["BAILIAN_WORKSPACE_ID"]
PROFILE = os.environ.get("ALIYUN_PROFILE", "default")
REGION = "ap-southeast-1"
# the aliyun on PATH (~/.local/bin, 3.3.22) has no bailian action metadata
ALIYUN = os.environ.get("ALIYUN_BIN") or (
    "/opt/homebrew/bin/aliyun" if os.path.exists("/opt/homebrew/bin/aliyun") else "aliyun")


def aliyun(action, *args):
    cmd = [ALIYUN, "bailian", action, "--profile", PROFILE, "--region", REGION,
           "--WorkspaceId", WS, *args]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"{action} failed: {r.stdout.strip()} {r.stderr.strip()}")
    return json.loads(r.stdout.strip())


def main():
    kbs = json.load(open(os.path.join(ROOT, "kb", "kbs.json")))
    only = set(sys.argv[1:])
    out = {}
    if os.path.exists(os.path.join(ROOT, "evidence", "kb_stats.json")):
        out = json.load(open(os.path.join(ROOT, "evidence", "kb_stats.json")))
    for name, kb in kbs.items():
        if only and name not in only:
            continue
        index_id = kb["index_id"]
        docs = aliyun("ListIndexDocuments", "--IndexId", index_id, "--PageSize", "100")
        documents = (docs.get("Data") or {}).get("Documents") or []
        per_doc = []
        total_chunks = 0
        for doc in documents:
            body = json.dumps({"IndexId": index_id, "FileId": doc["Id"],
                               "PageSize": 1, "PageNumber": 1}, ensure_ascii=False)
            chunks = aliyun("ListChunks", "--body", body)
            count = (chunks.get("Data") or {}).get("Total") or 0
            total_chunks += count
            per_doc.append({"name": doc["Name"], "type": doc.get("DocumentType"),
                            "size": doc.get("Size"), "chunks": count})
            print(f"[{name}] {doc['Name']}: {count} chunks", flush=True)
        out[name] = {
            "index_id": index_id,
            "chunk_size": kb["chunk_size"],
            "overlap": kb["overlap"],
            "documents": len(documents),
            "total_chunks": total_chunks,
            "avg_chunks_per_doc": round(total_chunks / max(len(documents), 1), 1),
            "per_doc": per_doc,
        }
        print(f"[{name}] total chunks = {total_chunks}", flush=True)

    path = os.path.join(ROOT, "evidence", "kb_stats.json")
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=2)
    print(f"saved {path}")


if __name__ == "__main__":
    sys.exit(main())
