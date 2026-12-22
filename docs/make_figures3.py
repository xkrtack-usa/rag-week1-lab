#!/usr/bin/env python3
"""Generate cover, architecture and terminal-evidence figures from the real run data."""
import collections
import glob
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "docs", "figures")
RESULTS = os.path.join(ROOT, "eval", "results")
LOGS = os.path.join(ROOT, "evidence", "logs")
CORPUS = os.environ.get("CORPUS_DIR") or os.path.join(ROOT, "corpus_en")
KB_PREFIX = os.environ.get("KB_PREFIX", "rag-week1-en")

HEAD = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css">
<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="base.css">
"""

COVER_STYLE = """<style>
  body{width:1440px;height:810px;overflow:hidden}
  .wrap{padding:72px 76px;height:100%;display:flex;flex-direction:column;justify-content:space-between}
  h1{margin:20px 0 14px;font-size:64px;line-height:1.12;letter-spacing:-.03em}
  .lead{font-size:19px;max-width:920px;margin:0}
  .kpis{display:flex;gap:14px;margin-top:34px}
  .kpi{flex:1;background:#fff;border:1px solid var(--line);border-radius:18px;padding:16px 18px;box-shadow:0 1px 2px rgba(20,22,58,.05)}
  .kpi b{display:block;font-family:var(--en);font-size:30px;font-weight:800;letter-spacing:-.02em}
  .kpi span{font-size:13px;color:var(--ink2)}
  .kpi .bar{height:4px;border-radius:18px 18px 0 0;background:var(--grad);margin:-16px -18px 14px}
  .pipe{display:flex;align-items:stretch;gap:10px}
  .pipe .step{padding-bottom:16px}
  .pipe .step h3{font-size:15px}
  .pipe .step p{font-size:12.5px}
  .meta{display:flex;gap:10px;align-items:center;font-size:13px;color:var(--ink3);margin-top:18px}
  .meta i{width:6px;height:6px;border-radius:50%;background:var(--violet);display:block}
</style>
"""


def load_results():
    out = {}
    for path in glob.glob(os.path.join(RESULTS, "*.json")):
        data = json.load(open(path))
        out[data["tag"]] = data
    return out


def questions():
    return json.load(open(os.path.join(ROOT, "eval", "questions.json")))["questions"]


def corpus_state():
    manifest = json.load(open(os.path.join(CORPUS, "manifest.json")))
    state = json.load(open(os.path.join(CORPUS, "upload_map.json")))
    return manifest, state


def kbs():
    data = json.load(open(os.path.join(ROOT, "kb", "kbs.json")))
    return {k: v for k, v in data.items() if k.startswith(KB_PREFIX)}


def kb_stats():
    path = os.path.join(ROOT, "evidence", "kb_stats.json")
    if not os.path.exists(path):
        return {}
    data = json.load(open(path))
    return {k: v for k, v in data.items() if k.startswith(KB_PREFIX)}


def custom_chunks():
    path = os.path.join(ROOT, "custom", "chunks_c600.json")
    if not os.path.exists(path):
        return 0
    return len(json.load(open(path)))


def log_lines(name, pattern=None, limit=None, skip=0):
    path = os.path.join(LOGS, name)
    if not os.path.exists(path):
        return []
    lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    if pattern:
        lines = [l for l in lines if re.search(pattern, l)]
    lines = lines[skip:]
    if limit:
        lines = lines[:limit]
    return lines


def term_pre(lines):
    out = []
    for ln in lines:
        e = html.escape(ln)
        if ln.startswith("#"):
            out.append(f'<span class="d">{e}</span>')
            continue
        e = re.sub(r"(PARSE_SUCCESS|PARSE_FAILED|COMPLETED)", r'<span class="c">\1</span>', e)
        out.append(e)
    return "\n".join(out)


def term_block(title, lines):
    return f"""  <div class="term">
    <div class="top"><i></i><i></i><i></i><span>{title}</span></div>
<pre>{term_pre(lines)}</pre>
  </div>
"""


def summary_of(results, tag):
    return results.get(tag, {}).get("summary", {}).get("all", {})


def cover_html(results):
    manifest, state = corpus_state()
    qs = questions()
    ko = sum(1 for q in qs if q["lang"] == "ko")
    en = sum(1 for q in qs if q["lang"] == "en")
    managed = [t for t in results if not t.startswith("custom")]
    base = summary_of(results, "c600_rerank_top5")
    custom = summary_of(results, "custom_c600_rerank")
    kpi_r = (f"{base.get('recall@1', 0):.3f} → {custom.get('recall@1', 0):.3f}"
             if base and custom else f"{base.get('recall@1', 0):.3f}")
    return HEAD + COVER_STYLE + f"""</head><body><div class="wrap">
  <div>
    <div class="eyebrow"><i></i>ALIBABA CLOUD · MODEL STUDIO 실습</div>
    <h1>RAG 1주차 실습<br><span>검색 품질을 숫자로 재기</span></h1>
    <p class="lead">영어 공식 문서 {len(manifest)}건을 넣고, 청크 크기·후보 수·리랭크·임계값을 바꿔 가며 질문 {len(qs)}개로 recall@k를 쟀습니다. 관리형 지식베이스와 직접 만든 벡터 파이프라인을 같은 질문으로 붙여 본 기록입니다.</p>
    <div class="kpis">
      <div class="kpi"><div class="bar"></div><b>{len(manifest)}</b><span>영어 공개 문서 (docx · pdf · md)</span></div>
      <div class="kpi"><div class="bar"></div><b>{len(kbs())}</b><span>지식베이스 (청크 300 · 600 · 1000)</span></div>
      <div class="kpi"><div class="bar"></div><b>{len(qs)}</b><span>평가 질문 (한국어 {ko} · 영어 {en})</span></div>
      <div class="kpi"><div class="bar"></div><b>{len(managed)}</b><span>비교한 관리형 검색 설정</span></div>
      <div class="kpi"><div class="bar"></div><b style="font-size:22px;line-height:38px">{kpi_r}</b><span>recall@1 (관리형 → 자체 파이프라인)</span></div>
    </div>
  </div>
  <div>
    <div class="pipe">
      <div class="step"><div class="bar"></div><div class="num">1</div><h3>문서 수집</h3><p>영어 공식 문서 {len(manifest)}건을 docx · pdf · md로 변환</p></div>
      <div class="arrow">→</div>
      <div class="step"><div class="bar"></div><div class="num">2</div><h3>청킹 · 임베딩</h3><p>문단 단위 청크, text-embedding 벡터화</p></div>
      <div class="arrow">→</div>
      <div class="step"><div class="bar"></div><div class="num">3</div><h3>하이브리드 검색</h3><p>벡터 + 키워드 검색으로 후보 수집</p></div>
      <div class="arrow">→</div>
      <div class="step"><div class="bar"></div><div class="num">4</div><h3>리랭크</h3><p>상위 후보만 다시 줄 세우기</p></div>
      <div class="arrow">→</div>
      <div class="step"><div class="bar"></div><div class="num">5</div><h3>답변 생성</h3><p>qwen-plus가 출처를 인용해 스트리밍 답변</p></div>
    </div>
    <div class="meta"><i></i>2026-12-18 · ap-southeast-1 · 관리형 KB(text-embedding-v2 + gte-rerank-hybrid) vs 자체 파이프라인(text-embedding-v4 + qwen3-rerank)</div>
  </div>
</div></body></html>
"""


def arch_managed_html(results):
    manifest, state = corpus_state()
    fmt = collections.Counter(e["format"] for e in manifest)
    fmt_text = " · ".join(f"{k.upper()} {v}" for k, v in fmt.most_common())
    chars = sum(e["chars"] for e in manifest)
    parsed = sum(1 for v in state.values() if v.get("status") == "PARSE_SUCCESS")
    allkbs = kbs()
    base_kb = allkbs.get(f"{KB_PREFIX}-c600", {})
    stats = kb_stats().get(f"{KB_PREFIX}-c600", {})
    return HEAD + f"""</head><body><div class="wrap">
  <div class="eyebrow"><i></i>ARCHITECTURE · 관리형 지식베이스</div>
  <h1>Model Studio <span>관리형 RAG</span> 파이프라인</h1>
  <p class="lead">한국어·영어 질문 → 영어 공식 문서 {len(manifest)}건 검색 → 한국어 스트리밍 답변. 콘솔 UI 대신 OpenAPI(bailian 2023-12-29, AK/SK)로 전 구간을 자동화했습니다.</p>

  <div class="flow">
    <div class="step"><div class="bar"></div><div class="num">1</div>
      <h3>코퍼스 수집</h3>
      <p>영어 공식 문서 {len(manifest)}건 ({fmt_text}), 총 {chars:,}자. 고객 데이터 없음.</p>
      <span class="tag">{os.path.relpath(CORPUS, ROOT)}/manifest.json</span>
    </div>
    <div class="arrow">→</div>
    <div class="step"><div class="bar"></div><div class="num">2</div>
      <h3>데이터 센터 업로드</h3>
      <p>ApplyFileUploadLease → OSS PUT → AddFile → DescribeFile 폴링. 파서 AUTO_SELECT.</p>
      <span class="tag">{parsed}/{len(manifest)} PARSE_SUCCESS</span>
    </div>
    <div class="arrow">→</div>
    <div class="step"><div class="bar"></div><div class="num">3</div>
      <h3>지식베이스 인덱스</h3>
      <p>CreateIndex + SubmitIndexJob. ChunkSize {base_kb.get('chunk_size', 600)} / Overlap {base_kb.get('overlap', 100)}, text-embedding-v2, gte-rerank-hybrid.</p>
      <span class="tag">{KB_PREFIX}-c600</span>
    </div>
    <div class="arrow">→</div>
    <div class="step"><div class="bar"></div><div class="num">4</div>
      <h3>Retrieve 검색</h3>
      <p>하이브리드(Dense 20 + Sparse 20) 후보 → 리랭크 TopN 5, RerankMinScore 0.01.</p>
      <span class="tag">{stats.get('total_chunks', 0):,} chunks</span>
    </div>
    <div class="arrow">→</div>
    <div class="step"><div class="bar"></div><div class="num">5</div>
      <h3>답변 생성</h3>
      <p>검색 청크를 [참고 문서]로 주입 → qwen-plus 스트리밍(SSE), [n] 인용.</p>
      <span class="tag">qwen-plus</span>
    </div>
  </div>

  <div class="band">
    <div class="note"><b>인증 경로</b><span>업로드·인덱스·검색은 aliyun CLI + aliyun CLI 프로필, 생성·임베딩·리랭크는 워크스페이스 API Key.</span></div>
    <div class="note"><b>리전·워크스페이스</b><span>ap-southeast-1(Singapore), 워크스페이스 ws-********, 벡터 저장 인스턴스 gp-********.</span></div>
    <div class="note"><b>블로커와 우회</b><span>이 계정은 지식베이스 콘솔 UI가 막혀 있어 OpenAPI로 전 구간을 자동화했습니다. bl knowledge 명령은 cn-beijing 고정이라 싱가포르에서 401.</span></div>
  </div>
  <p class="foot">출처: 본 실습 실행 로그(2026-12-18) · aliyun bailian OpenAPI 2023-12-29 · evidence/logs/*.log</p>
</div></body></html>
"""


def arch_custom_html(results):
    stats = kb_stats().get(f"{KB_PREFIX}-c600", {})
    base = summary_of(results, "c600_rerank_top5")
    custom = summary_of(results, "custom_c600_rerank")
    chunks = custom_chunks()
    cmp_text = ""
    if base and custom:
        if custom["recall@1"] >= base["recall@1"]:
            cmp_text = (f"같은 질문 셋에서 recall@1 {base['recall@1']:.3f} → {custom['recall@1']:.3f}, "
                        f"MRR {base['mrr']:.3f} → {custom['mrr']:.3f}.")
        else:
            cmp_text = (f"관리형 r@1 {base['recall@1']:.3f} · MRR {base['mrr']:.3f}, "
                        f"자체 r@1 {custom['recall@1']:.3f} · MRR {custom['mrr']:.3f}. "
                        "자체 파이프라인은 밀집 벡터만 쓰기 때문에 한국어→영어 교차 검색에서 관리형 하이브리드보다 뒤처집니다.")
    return HEAD + f"""</head><body><div class="wrap">
  <div class="eyebrow"><i></i>ARCHITECTURE · 자체 벡터 파이프라인</div>
  <h1>관리형 KB vs <span>자체 파이프라인</span> A/B</h1>
  <p class="lead">같은 코퍼스·같은 질문 {len(questions())}개로 두 경로를 비교했습니다. 자체 파이프라인은 임베딩·리랭크 모델을 직접 고를 수 있어, 국제 사이트에서 고정된 v2 임베딩 제약을 우회합니다.</p>

  <div class="flow">
    <div class="step"><div class="bar"></div><div class="num">A</div>
      <h3>관리형 KB ({KB_PREFIX}-c600)</h3>
      <p>청킹·임베딩·저장·검색을 Model Studio가 관리. text-embedding-v2 + gte-rerank-hybrid 고정.</p>
      <span class="tag">{stats.get('total_chunks', 0):,} chunks</span>
    </div>
    <div class="arrow">vs</div>
    <div class="step"><div class="bar"></div><div class="num">B</div>
      <h3>자체 파이프라인 (custom c600)</h3>
      <p>문단 단위 직접 청킹(600/100) → text-embedding-v4(1024차원) → NumPy 코사인 Top-20 → qwen3-rerank Top-5.</p>
      <span class="tag">{chunks:,} chunks</span>
    </div>
  </div>

  <div class="band">
    <div class="note"><b>관리형 장점</b><span>파싱(표·이미지)·증분 인덱싱·하이브리드 검색·모니터링이 기본 제공. 운영 부담이 가장 낮습니다.</span></div>
    <div class="note"><b>자체 파이프라인의 선택권</b><span>임베딩 v4·리랭크 qwen3-rerank를 직접 고를 수 있어, 국제 사이트에서 고정된 v2 임베딩 제약을 우회합니다.</span></div>
    <div class="note"><b>같은 질문 셋 결과</b><span>{cmp_text}</span></div>
    <div class="note"><b>주의할 점</b><span>자체 파이프라인은 파싱·저장·증분 업데이트를 직접 구현해야 하고, 벡터는 로컬 NumPy 파일에 의존합니다.</span></div>
  </div>
  <p class="foot">출처: eval/results/c600_rerank_top5.json vs eval/results/custom_c600_rerank.json (질문 {len(questions())}개, doc-level recall)</p>
</div></body></html>
"""


def term_pipeline_html(results):
    manifest, state = corpus_state()
    allkbs = kbs()
    stats = kb_stats()
    lines = ["# 업로드: lease → PUT → AddFile → 파싱 완료까지 폴링 (4 workers)",
             "$ CORPUS_DIR=corpus_en python3 kb_upload.py"]
    lines += log_lines("upload_en.log", r"^\[(lease|put|add)\]", limit=4)
    lines += log_lines("upload_en.log", r"^\[parse\].*PARSE_SUCCESS", limit=2)
    lines += ["...", f"parsed {sum(1 for v in state.values() if v.get('status') == 'PARSE_SUCCESS')}/{len(manifest)}", ""]
    lines += ["# 지식베이스 생성 (청크 600 / 오버랩 100)"]
    lines += ["$ CORPUS_DIR=corpus_en python3 kb_create.py %s-c600 600 100" % KB_PREFIX]
    lines += log_lines("kb_c600.log", r"^\[(create|created|submitted)\]", limit=3)
    lines += log_lines("kb_c600.log", r"COMPLETED", limit=1)
    lines += ["", "# 청크 크기 A/B용 2개 추가"]
    for name, chunk, overlap in (("c300", 300, 50), ("c1000", 1000, 150)):
        kb = allkbs.get(f"{KB_PREFIX}-{name}", {})
        if kb:
            lines.append(f"$ CORPUS_DIR=corpus_en python3 kb_create.py {KB_PREFIX}-{name} {chunk} {overlap}"
                         f"    # {kb.get('index_id', '')}")
    chunk_note = " · ".join(
        f"{name.replace(KB_PREFIX + '-', '')} {stats[name]['total_chunks']:,}개"
        for name in sorted(stats))
    notes = [
        f"""    <div class="note"><b>업로드</b><span>4워커 병렬로 {len(manifest)}건을 올렸고, 파싱이 끝난 문서만 인덱스에 넣었습니다.</span></div>""",
        f"""    <div class="note"><b>모델 제약</b><span>국제 사이트는 text-embedding-v4 / qwen3-rerank-hybrid를 받지 않습니다. v2 + gte-rerank-hybrid로 고정.</span></div>""",
        f"""    <div class="note"><b>청크 수</b><span>{chunk_note or '집계 전'} (문서 {len(manifest)}건 기준, ListChunks 합계).</span></div>""",
    ]
    band = "\n".join(notes)
    return HEAD + f"""</head><body><div class="wrap">
  <div class="eyebrow"><i></i>PIPELINE · 업로드와 인덱싱</div>
  <h1>문서 {len(manifest)}건 업로드 → <span>지식베이스 {len(allkbs)}개</span> 생성</h1>
  <p class="lead">업로드는 4개 워커로 병렬 처리했고, 청크 크기만 바꾼 지식베이스(300/600/1000)를 같은 문서 ID로 만들어 A/B 비교 기반을 만들었습니다.</p>

{term_block("zsh — rag-week1", lines)}
  <div class="band">
{band}
  </div>
  <p class="foot">출처: evidence/logs/upload_en.log · evidence/logs/kb_*.log · evidence/kb_stats.json</p>
</div></body></html>
"""


def term_blocker_html(results):
    manifest, state = corpus_state()

    def uniq(rows):
        out, seen = [], set()
        for row in rows:
            if row not in seen:
                seen.add(row)
                out.append(row)
        return out

    lines = [
        "# 1) 가격 문서 PDF(2.1MB)는 80분 넘게 PARSING에 머물렀습니다",
        "$ aliyun bailian DescribeFile --FileId file_d25d7d89…",
        '  "FileName":"md05-model-pricing.pdf", "SizeInBytes":2108719,',
        '  "Status":"PARSING", "Parser":"DOCMIND"',
        "",
        "# 2) 같은 내용을 마크다운(803,902 bytes)으로 바꿔 재업로드 → 파싱 실패",
        "$ CORPUS_DIR=corpus_en python3 kb_upload.py md05-model-pricing",
    ]
    lines += uniq(log_lines("upload_md05_full_md_fail.log", r"-> (INIT|PARSE_FAILED)|^parsed "))
    lines += [
        '  "Status":"PARSE_FAILED", "ParseErrorMessage":"DataCenter_Parsing_GetResultException"',
        "",
        "# 3) 실습에 쓰는 섹션만 남긴 발췌본(196KB)으로 재업로드",
        "$ CORPUS_DIR=corpus_en python3 kb_upload.py md05-model-pricing",
    ]
    lines += uniq(log_lines("upload_md05_excerpt_ok.log", r"-> (INIT|PARSE_SUCCESS)|^parsed "))
    return HEAD + f"""</head><body><div class="wrap">
  <div class="eyebrow"><i></i>BLOCKER · 파싱 실패와 우회</div>
  <h1>80만 자 가격 문서 <span>파싱 실패</span>를 우회한 방법</h1>
  <p class="lead">모델 가격 문서는 전 지역·전 모델 표가 한 문서에 들어 있어 80만 자가 넘습니다. PDF는 80분 넘게 파싱이 끝나지 않았고, 전체 마크다운은 파싱 오류로 실패했습니다. 실습에 쓰는 섹션만 남긴 발췌본으로 세 번째에 통과했습니다.</p>

{term_block("zsh — rag-week1", lines)}
  <div class="band">
    <div class="note"><b>왜 잘랐나</b><span>발췌본에는 Qwen 텍스트 생성·임베딩·리랭크·비용 제어 섹션만 남겼습니다. 전체 표는 corpus_en/md05-model-pricing.full.md에 그대로 보관했습니다.</span></div>
    <div class="note"><b>평가셋 영향</b><span>가격 질문(ko23)의 정답 문서는 그대로 md05-model-pricing이라 평가셋은 수정하지 않았습니다.</span></div>
    <div class="note"><b>교훈</b><span>지식베이스에 넣는 문서 크기는 파서 한계와 직결됩니다. 큰 표는 문서 단위로 나누는 편이 안전합니다.</span></div>
  </div>
  <p class="foot">출처: evidence/logs/upload_md05_full_md_fail.log · upload_md05_excerpt_ok.log · evidence/describe_file_md05.json</p>
</div></body></html>
"""


def term_retrieve_html(results):
    base_rows = results.get("c600_rerank_top5", {}).get("rows", [])
    lines = ["# 기준 설정: 청크 600 · 하이브리드 Top20 · 리랭크 Top5",
             "$ python3 eval_run.py --kb %s-c600 --tag c600_rerank_top5" % KB_PREFIX]
    lines += log_lines("eval_c600_rerank_top5.log", r"^\[ko\d\d\]", limit=6)
    lines += ["..."]
    lines += log_lines("eval_c600_rerank_top5.log", r"^\[en\d\d\]", limit=2)
    lines += [""]
    lines += log_lines("eval_c600_rerank_top5.log", r"recall@1|recall@5|mrr|\"n\"|\"ko\"|\"en\"|\"all\"", limit=14)
    summary = results.get("c600_rerank_top5", {}).get("summary", {})
    allm = summary.get("all", {})
    ko = summary.get("ko", {})
    en = summary.get("en", {})
    misses = [r for r in base_rows if not r["hit@1"]]
    return HEAD + f"""</head><body><div class="wrap">
  <div class="eyebrow"><i></i>RETRIEVE · 검색 품질 측정</div>
  <h1>질문 {len(base_rows)}개로 <span>recall@k</span> 재기</h1>
  <p class="lead">같은 질문 세트로 설정만 바꿔 가며 측정했습니다. 기준 설정은 전체 recall@1 {allm.get('recall@1', 0):.3f}(한국어 {ko.get('recall@1', 0):.3f} · 영어 {en.get('recall@1', 0):.3f}), 틀린 문항은 {len(misses)}개입니다.</p>

{term_block("zsh — rag-week1", lines)}
  <div class="band">
    <div class="note"><b>측정 방식</b><span>Retrieve 응답의 doc_name으로 정답 문서 순위를 찾습니다. 문서 단위 recall@1/3/5와 MRR을 전체·한국어·영어로 나눠 계산합니다.</span></div>
    <div class="note"><b>교차언어</b><span>코퍼스는 영어, 질문은 한국어 30개와 영어 10개입니다. 한국어 질문이 영어를 찾아야 하므로 난이도가 더 높습니다.</span></div>
    <div class="note"><b>재현</b><span>eval_run.py는 질문·설정·응답 순위를 eval/results/*.json에 그대로 저장합니다.</span></div>
  </div>
  <p class="foot">출처: evidence/logs/eval_c600_rerank_top5.log · eval/results/c600_rerank_top5.json</p>
</div></body></html>
"""


def main():
    results = load_results()
    os.makedirs(FIG, exist_ok=True)
    open(os.path.join(FIG, "cover.html"), "w").write(cover_html(results))
    open(os.path.join(FIG, "arch_managed.html"), "w").write(arch_managed_html(results))
    open(os.path.join(FIG, "arch_custom.html"), "w").write(arch_custom_html(results))
    open(os.path.join(FIG, "term_pipeline.html"), "w").write(term_pipeline_html(results))
    open(os.path.join(FIG, "term_blocker.html"), "w").write(term_blocker_html(results))
    open(os.path.join(FIG, "term_retrieve.html"), "w").write(term_retrieve_html(results))
    print("written:", sorted(os.listdir(FIG)))


if __name__ == "__main__":
    main()
