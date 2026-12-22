#!/usr/bin/env python3
"""Crawl the English Model Studio help center to enumerate doc URLs."""
import concurrent.futures as cf
import html
import json
import re
import sys
import urllib.request

BASE = "https://www.alibabacloud.com"
PREFIX = "/help/en/model-studio/"
UA = {"User-Agent": "Mozilla/5.0"}

SEEDS = [
    "/help/en/model-studio/",
    "/help/en/model-studio/knowledge-base/",
    "/help/en/model-studio/rag-knowledge-base",
    "/help/en/model-studio/application-user-guide/",
    "/help/en/model-studio/api-bailian-2023-12-29-dir",
    "/help/en/model-studio/model-pricing",
    "/help/en/model-studio/text-generation",
    "/help/en/model-studio/rate-limit",
    "/help/en/model-studio/stream",
    "/help/en/model-studio/deep-thinking",
    "/help/en/model-studio/vision",
    "/help/en/model-studio/qwen-function-calling",
    "/help/en/model-studio/qwen-structured-output",
    "/help/en/model-studio/qwen-api-via-openai-chat-completions",
    "/help/en/model-studio/how-to-use-search-filters",
    "/help/en/model-studio/mcp-faq",
    "/help/en/model-studio/single-agent-application",
    "/help/en/model-studio/workflow-application",
    "/help/en/model-studio/application-introduction",
    "/help/en/model-studio/file-q-a",
    "/help/en/model-studio/file-qa",
    "/help/en/model-studio/managed-agents",
    "/help/en/model-studio/managed-agents-quick-start",
    "/help/en/model-studio/agenteval-grader",
    "/help/en/model-studio/model-context-protocol",
    "/help/en/model-studio/get-started-with-models/",
    "/help/en/model-studio/model-user-guide/",
]


def fetch(path):
    try:
        req = urllib.request.Request(BASE + path, headers=UA)
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return ""


def parse(text):
    m = re.search(r"<title>(.*?)</title>", text, re.S)
    title = html.unescape(m.group(1)).strip() if m else ""
    links = set(re.findall(r'href="(/help/en/model-studio/[^"#?]*)"', text))
    return title, links


def main():
    seen = set()
    frontier = list(SEEDS)
    out = {}
    depth = 0
    while frontier and depth < 4:
        todo = [p for p in frontier if p not in seen]
        todo = todo[:120]
        if not todo:
            break
        with cf.ThreadPoolExecutor(12) as ex:
            pages = list(ex.map(fetch, todo))
        nxt = []
        for path, text in zip(todo, pages):
            seen.add(path)
            title, links = parse(text)
            if not title or title.startswith("404"):
                continue
            out[path] = title
            for l in links:
                if l not in seen:
                    nxt.append(l)
        frontier = sorted(set(nxt))
        depth += 1
        print(f"depth {depth}: {len(out)} docs found", file=sys.stderr)
    json.dump(out, open("/tmp/en_docs.json", "w"), ensure_ascii=False, indent=1)
    print(f"total {len(out)}")


if __name__ == "__main__":
    main()
