#!/usr/bin/env python3
"""Build the RAG corpus from the English Model Studio docs (docs.bailian.console.aliyun.com)."""
import json
import os
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

BASE = "https://docs.bailian.console.aliyun.com/en/model-studio/"
OUT = Path(__file__).resolve().parent / "corpus_en"
OUT.mkdir(exist_ok=True)
TEXT = OUT / "text"
TEXT.mkdir(exist_ok=True)
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# (corpus slug, english doc slug, output format)
DOCS = [
    # --- knowledge base / RAG ---
    ("kb01-rag-optimization", "rag-optimization", "docx"),
    ("kb02-multi-turn-chat", "rag/multi-turn-chat", "pdf"),
    ("kb03-auto-tag", "rag/auto-tag", "docx"),
    ("kb04-wiki-best-practice", "rag/wiki-best-practice", "md"),
    ("kb05-knowledge-as-memory", "rag/knowledge-as-memory", "docx"),
    ("kb06-dataset-connection", "data-connection", "pdf"),
    ("kb07-data-sync-guide", "data-sync-guide", "docx"),
    ("kb08-rag-wiki", "rag-wiki", "docx"),
    ("kb09-service-channels", "rag/channels", "md"),
    ("kb10-knowledge-base-billing", "billing-for-knowledge-base", "pdf"),
    ("kb11-rag-api-overview", "rag-api-overview", "docx"),
    ("kb12-create-index-api", "rag-api-create-index", "docx"),
    ("kb13-knowledge-search-api", "knowledgesearch", "pdf"),
    ("kb14-knowledge-chat-api", "knowledgechat", "docx"),
    ("kb15-search-filters", "how-to-use-search-filters", "docx"),
    ("kb16-local-retrieval-rag", "build-rag-application-based-on-local-retrieval", "docx"),
    ("kb17-cli-knowledge", "cli/rag", "pdf"),
    ("kb18-llamaindex-rag", "llamaindex", "md"),
    ("kb19-spring-ai-knowledge-base", "spring-ai-alibaba-integrate-knowledge-base", "docx"),
    # --- models / API ---
    ("md01-embedding", "embedding", "pdf"),
    ("md02-rerank", "rerank", "docx"),
    ("md03-rate-limit", "rate-limit", "pdf"),
    ("md04-error-code", "error-code", "docx"),
    ("md05-model-pricing", "model-pricing", "pdf"),
    ("md06-text-generation", "text-generation", "docx"),
    ("md07-streaming", "stream", "docx"),
    ("md08-context-cache", "context-cache", "docx"),
    ("md09-deep-thinking", "deep-thinking", "pdf"),
    ("md10-structured-output", "qwen-structured-output", "md"),
    ("md11-openai-compatible-chat", "qwen-api-via-openai-chat-completions", "docx"),
    ("md12-vision", "vision", "docx"),
    ("md13-function-calling", "qwen-function-calling", "docx"),
    # --- agents / platform ---
    ("ag01-agent-application", "new-single-agent-application", "docx"),
    ("ag02-file-qa", "file-q-a", "pdf"),
    ("ag03-workflow-invoke", "invoke-workflow-application", "docx"),
    ("ag04-mcp-faq", "mcp-faq", "md"),
    ("ag05-managed-agents-quickstart", "managed-agents-quick-start", "docx"),
    ("ag06-cli-finetune", "cli/finetune", "docx"),
    ("ag07-agent-eval-grader", "agenteval-grader", "pdf"),
]

CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
CJK_IDEO = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
CJK_PUNCT = re.compile(r"[\u3000-\u303f\uff00-\uffef]")
FULLWIDTH = {
    "：": ":", "，": ",", "。": ".", "（": "(", "）": ")", "、": ", ",
    "〈": "<", "〉": ">", "「": '"', "」": '"', "【": "[", "】": "]",
    "；": ";", "！": "!", "？": "?", "％": "%", "～": "~", "　": " ",
}


def sanitize(text: str):
    """Drop Chinese sample code and Chinese-only lines so the corpus stays English."""
    for src, dst in FULLWIDTH.items():
        text = text.replace(src, dst)
    out, block, infence = [], [], False
    dropped_blocks = 0
    for line in text.splitlines():
        if line.strip().startswith("```"):
            if infence:
                block.append(line)
                joined = "\n".join(block)
                if CJK_IDEO.search(joined):
                    dropped_blocks += 1
                else:
                    out.extend(block)
                block, infence = [], False
            else:
                infence, block = True, [line]
            continue
        if infence:
            block.append(line)
            continue
        if CJK_IDEO.search(line) or CJK_PUNCT.search(line):
            continue
        out.append(line)
    if block:
        out.extend(block)
    return "\n".join(out) + "\n", dropped_blocks


def fetch(en_slug: str):
    url = BASE + en_slug + ".md"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        text = r.read().decode("utf-8", "replace")
    lines = text.splitlines()
    while lines and (lines[0].startswith(">") or not lines[0].strip()):
        lines.pop(0)
    return sanitize("\n".join(lines).strip() + "\n")



def title_of(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def to_docx(text: str, dest: Path):
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(text)
        tmp = f.name
    subprocess.run(["pandoc", tmp, "-f", "markdown", "-t", "docx", "-o", str(dest)], check=True)
    os.unlink(tmp)


def to_pdf(text: str, dest: Path):
    with tempfile.TemporaryDirectory() as td:
        md = Path(td) / "doc.md"
        html = Path(td) / "doc.html"
        md.write_text(text, encoding="utf-8")
        subprocess.run(
            ["pandoc", str(md), "-f", "markdown", "-t", "html5", "-s",
             "--metadata", "title=Model Studio doc", "-o", str(html)],
            check=True,
        )
        profile = Path(td) / "profile"
        subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={profile}",
             "--no-pdf-header-footer", f"--print-to-pdf={dest}", html.as_uri()],
            check=True, capture_output=True,
        )


def main():
    import sys

    only = set(sys.argv[1:])
    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if (only and manifest_path.exists()) else []
    by_slug = {m["slug"]: m for m in manifest}

    for slug, en_slug, fmt in DOCS:
        if only and slug not in only:
            continue
        text, dropped = fetch(en_slug)
        cjk = CJK.findall(text)
        dest = OUT / f"{slug}.{fmt}"
        if fmt == "docx":
            to_docx(text, dest)
        elif fmt == "pdf":
            to_pdf(text, dest)
        else:
            dest.write_text(text, encoding="utf-8")
        (TEXT / f"{slug}.txt").write_text(text, encoding="utf-8")
        by_slug[slug] = {
            "slug": slug,
            "file": dest.name,
            "text_file": f"text/{slug}.txt",
            "format": fmt,
            "title": title_of(text),
            "source_url": BASE + en_slug,
            "source_path": en_slug,
            "bytes": dest.stat().st_size,
            "chars": len(text),
            "cjk_chars": len(cjk),
            "dropped_cjk_code_blocks": dropped,
        }
        print(f"{dest.name:44s} {dest.stat().st_size:>9,} B  cjk={len(cjk):<3} "
              f"drop={dropped:<3} {title_of(text)[:44]}")

    manifest = [by_slug[s] for s, _, _ in DOCS if s in by_slug]
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    total = sum(m["bytes"] for m in manifest)
    print(f"\n{len(manifest)} files, {total/1024/1024:.1f} MB, "
          f"cjk total={sum(m['cjk_chars'] for m in manifest)}")


if __name__ == "__main__":
    main()
