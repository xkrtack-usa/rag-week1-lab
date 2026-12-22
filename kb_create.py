#!/usr/bin/env python3
"""Create a knowledge base (index) from the uploaded corpus files and wait for indexing."""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.environ.get("CORPUS_DIR") or os.path.join(ROOT, "corpus")
KB_DIR = os.path.join(ROOT, "kb")
WS = os.environ["BAILIAN_WORKSPACE_ID"]
PROFILE = os.environ.get("ALIYUN_PROFILE", "default")
REGION = "ap-southeast-1"
# the aliyun on PATH (~/.local/bin, 3.3.22) has no bailian action metadata
ALIYUN = os.environ.get("ALIYUN_BIN") or (
    "/opt/homebrew/bin/aliyun" if os.path.exists("/opt/homebrew/bin/aliyun") else "aliyun")


def aliyun(action, payload=None, dry_run=False):
    cmd = [ALIYUN, "bailian", action, "--profile", PROFILE, "--region", REGION]
    if payload is not None:
        scalars = {k: v for k, v in payload.items() if not isinstance(v, (list, dict))}
        path = f"/tmp/bl_payload_{action}_{os.getpid()}.json"
        json.dump(scalars, open(path, "w"), ensure_ascii=False)
        cmd += ["--cli-input-json", path]
        # arrays are not supported inside --cli-input-json for this ROA API
        for k, v in payload.items():
            if isinstance(v, (list, dict)):
                cmd += [f"--{k}", json.dumps(v, ensure_ascii=False)]
    if dry_run:
        cmd.append("--cli-dry-run")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"{action} failed: {r.stdout.strip()} {r.stderr.strip()}")
    out = r.stdout.strip()
    if dry_run:
        return out
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        raise RuntimeError(f"{action} unparsable: {out[:400]}")


def document_ids():
    state = json.load(open(os.path.join(CORPUS, "upload_map.json")))
    ids = [v["file_id"] for v in state.values() if v.get("status") == "PARSE_SUCCESS"]
    if not ids:
        raise SystemExit("no parsed files yet")
    return ids


def create(name, chunk_size, overlap, embedding="text-embedding-v2",
           rerank="gte-rerank-hybrid", rerank_min_score=0.01):
    payload = {
        "WorkspaceId": WS,
        "Name": name,
        "StructureType": "unstructured",
        "SourceType": "DATA_CENTER_FILE",
        "DocumentIds": document_ids(),
        "ChunkSize": chunk_size,
        "OverlapSize": overlap,
        "EmbeddingModelName": embedding,
        "RerankModelName": rerank,
        "RerankMinScore": rerank_min_score,
        "SinkType": "DEFAULT",
    }
    print(f"[create] {name} chunk={chunk_size} overlap={overlap} docs={len(payload['DocumentIds'])}")
    resp = aliyun("CreateIndex", payload)
    index_id = resp["Data"]["Id"]
    print(f"[created] index_id={index_id}")

    sub = aliyun("SubmitIndexJob", {"WorkspaceId": WS, "IndexId": index_id})
    job_id = sub["Data"]["Id"]
    print(f"[submitted] job_id={job_id}")

    status = "UNKNOWN"
    for _ in range(240):
        info = aliyun("GetIndexJobStatus", {"WorkspaceId": WS, "IndexId": index_id, "JobId": job_id})
        status = info["Data"].get("Status")
        print(f"[job] {name} -> {status}")
        if status in ("COMPLETED", "FAILED"):
            break
        time.sleep(15)

    os.makedirs(KB_DIR, exist_ok=True)
    kbs = {}
    path = os.path.join(KB_DIR, "kbs.json")
    if os.path.exists(path):
        kbs = json.load(open(path))
    kbs[name] = {
        "index_id": index_id,
        "job_id": job_id,
        "status": status,
        "chunk_size": chunk_size,
        "overlap": overlap,
        "embedding": embedding,
        "rerank": rerank,
        "rerank_min_score": rerank_min_score,
        "documents": len(payload["DocumentIds"]),
    }
    json.dump(kbs, open(path, "w"), ensure_ascii=False, indent=2)
    return kbs[name]


if __name__ == "__main__":
    name = sys.argv[1]
    chunk = int(sys.argv[2])
    overlap = int(sys.argv[3])
    if len(sys.argv) > 4 and sys.argv[4] == "--dry-run":
        print(aliyun("CreateIndex", {
            "WorkspaceId": WS, "Name": name, "StructureType": "unstructured",
            "SourceType": "DATA_CENTER_FILE", "DocumentIds": document_ids(),
            "ChunkSize": chunk, "OverlapSize": overlap,
            "EmbeddingModelName": "text-embedding-v2",
            "RerankModelName": "gte-rerank-hybrid", "RerankMinScore": 0.01,
            "SinkType": "DEFAULT",
        }, dry_run=True))
    else:
        print(json.dumps(create(name, chunk, overlap), ensure_ascii=False, indent=2))
