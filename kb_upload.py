#!/usr/bin/env python3
"""Upload corpus files to the Model Studio data center via the bailian OpenAPI (AK/SK)."""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.environ.get("CORPUS_DIR") or os.path.join(ROOT, "corpus")
STATE = os.path.join(CORPUS, "upload_map.json")
WS = os.environ["BAILIAN_WORKSPACE_ID"]
PROFILE = os.environ.get("ALIYUN_PROFILE", "default")
REGION = "ap-southeast-1"
# the aliyun on PATH (~/.local/bin, 3.3.22) has no bailian action metadata
ALIYUN = os.environ.get("ALIYUN_BIN") or (
    "/opt/homebrew/bin/aliyun" if os.path.exists("/opt/homebrew/bin/aliyun") else "aliyun")
CATEGORY = "default"
PARSER = "AUTO_SELECT"


def aliyun(action, **params):
    cmd = [ALIYUN, "bailian", action, "--profile", PROFILE, "--region", REGION]
    for k, v in params.items():
        if isinstance(v, (list, dict)):
            v = json.dumps(v, ensure_ascii=False)
        cmd += [f"--{k}", str(v)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"{action} failed: {r.stdout.strip()} {r.stderr.strip()}")
    out = r.stdout.strip()
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        raise RuntimeError(f"{action} unparsable output: {out[:400]}")


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {}


LOCK = threading.Lock()


def save_state(state):
    with LOCK:
        json.dump(state, open(STATE, "w"), ensure_ascii=False, indent=2)


def upload_one(entry, state):
    slug = entry["slug"]
    name = entry["file"]
    path = os.path.join(CORPUS, name)
    if state.get(slug, {}).get("file_id") and state[slug].get("status") == "PARSE_SUCCESS":
        print(f"[skip] {slug} already parsed")
        return state[slug]

    size = os.path.getsize(path)
    digest = md5_of(path)
    print(f"[lease] {name} ({size} bytes)")
    lease = aliyun(
        "ApplyFileUploadLease",
        WorkspaceId=WS,
        CategoryId=CATEGORY,
        FileName=name,
        Md5=digest,
        SizeInBytes=str(size),
    )
    data = lease["Data"]
    lease_id = data["FileUploadLeaseId"]
    url = data["Param"]["Url"]
    headers = data["Param"]["Headers"]
    if isinstance(headers, str):
        headers = json.loads(headers)

    print(f"[put]   {name}")
    with open(path, "rb") as f:
        resp = requests.put(url, data=f, headers=headers, timeout=900)
    if resp.status_code not in (200, 204):
        raise RuntimeError(f"upload failed {resp.status_code}: {resp.text[:300]}")

    print(f"[add]   {name}")
    added = aliyun(
        "AddFile",
        WorkspaceId=WS,
        LeaseId=lease_id,
        Parser=PARSER,
        CategoryId=CATEGORY,
    )
    file_id = added["Data"]["FileId"]

    status = "INIT"
    for _ in range(120):
        info = aliyun("DescribeFile", WorkspaceId=WS, FileId=file_id)
        status = info["Data"].get("Status")
        print(f"[parse] {name} -> {status}")
        if status in ("PARSE_SUCCESS", "PARSE_FAILED"):
            break
        time.sleep(10)

    state[slug] = {
        "file": name,
        "file_id": file_id,
        "status": status,
        "bytes": size,
        "title": entry.get("title"),
        "source_url": entry.get("source_url"),
    }
    save_state(state)
    return state[slug]


def main():
    manifest = json.load(open(os.path.join(CORPUS, "manifest.json")))
    only = set(sys.argv[1:])
    state = load_state()
    todo = [e for e in manifest if not only or e["slug"] in only]

    def work(entry):
        try:
            upload_one(entry, state)
        except Exception as exc:  # keep going, report at the end
            print(f"[error] {entry['slug']}: {exc}")
            with LOCK:
                state.setdefault(entry["slug"], {})["error"] = str(exc)
            save_state(state)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(work, todo))

    done = sum(1 for v in state.values() if v.get("status") == "PARSE_SUCCESS")
    print(f"parsed {done}/{len(manifest)}")


if __name__ == "__main__":
    main()
