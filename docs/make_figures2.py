#!/usr/bin/env python3
"""Generate the remaining blog figures (roadmap, corpus, misses, language split, threshold)."""
import collections
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "docs", "figures")
RESULTS = os.path.join(ROOT, "eval", "results")
CORPUS = os.environ.get("CORPUS_DIR") or os.path.join(ROOT, "corpus_en")
KB_PREFIX = os.environ.get("KB_PREFIX", "rag-week1-en")

HEAD = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css">
<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="base.css">
</head><body><div class="wrap">
"""

CATS = [
    ("kb", "지식베이스(RAG)", "검색·인덱싱·청크·과금·API 문서"),
    ("md", "모델 호출", "임베딩·리랭크·요금·스트리밍·오류코드"),
    ("ag", "에이전트", "에이전트 앱·파일 질의응답·워크플로·MCP"),
]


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


def pct(x):
    return f"{x:.3f}"


def roadmap_html(results):
    manifest, state = corpus_state()
    qs = questions()
    managed = [t for t in results if not t.startswith("custom")]
    steps = [
        ("D0", "사전점검", "bl CLI 버전·인증·리전 확인, 워크스페이스 API 키 발급", "완료"),
        ("D1", "코퍼스와 KB", f"영어 공개 문서 {len(manifest)}건 수집·변환, 업로드, 청크 크기별 KB 3개 인덱싱", "완료"),
        ("D2", "평가셋", f"질문 {len(qs)}개와 정답 문서 정의, 설정 {len(managed)}종 recall@k 측정", "완료"),
        ("D3", "자체 파이프라인", "문단 청킹 + text-embedding-v4 + qwen3-rerank A/B", "완료"),
        ("D4", "Q&A 앱", "Retrieve → qwen-plus 스트리밍 답변, 출처 카드", "완료"),
        ("D5", "리포트", "검색 품질 실험표와 블로그 포스트 문서", "완료"),
    ]
    blocks = []
    for i in range(0, len(steps), 3):
        row = []
        for code, title, desc, status in steps[i:i + 3]:
            row.append(f"""    <div class="step"><div class="bar"></div><div class="num">{code}</div>
      <h3>{title}</h3><p>{desc}</p><span class="tag">{status}</span></div>""")
        blocks.append("  <div class=\"flow\">\n" + "\n".join(row) + "\n  </div>")
    body = "\n".join(blocks)
    ko = sum(1 for q in qs if q["lang"] == "ko")
    en = sum(1 for q in qs if q["lang"] == "en")
    return HEAD + f"""  <div class="eyebrow"><i></i>ROADMAP · 1주차</div>
  <h1>1주차 실습 <span>전체 흐름</span></h1>
  <p class="lead">RAG를 "만들어 본다"에서 끝내지 않고, 검색 품질을 숫자로 재고 고르는 연습을 한 주 동안 돌렸습니다. 모든 단계는 같은 코퍼스와 같은 질문 세트를 공유합니다.</p>
{body}
  <div class="band">
    <div class="note"><b>기준선 먼저</b><span>설정을 바꾸기 전에 질문 {len(qs)}개(한국어 {ko}, 영어 {en})와 정답 문서를 먼저 고정했습니다. 이게 없으면 청크 크기를 바꿔도 좋아진 건지 운이 좋은 건지 알 수 없습니다.</span></div>
    <div class="note"><b>관리형 vs 자체</b><span>Model Studio 관리형 KB와 직접 만든 벡터 파이프라인을 같은 질문으로 비교했습니다.</span></div>
    <div class="note"><b>결과물</b><span>실험표, 아키텍처·데이터 그림, 터미널 근거, 앱 스크린샷, 블로그 포스트 문서.</span></div>
  </div>
  <p class="foot">출처: 2026-12-18 실습 기록 · eval/results/*.json · evidence/*.json</p>
</div></body></html>
"""


def corpus_html():
    manifest, state = corpus_state()
    cat = collections.Counter()
    fmt = collections.Counter()
    size = collections.Counter()
    total = 0
    for entry in manifest:
        meta = state.get(entry["slug"], {})
        prefix = entry["slug"][:2]
        ext = entry["file"].rsplit(".", 1)[-1]
        cat[prefix] += 1
        fmt[ext] += 1
        size[prefix] += entry["bytes"]
        total += entry["bytes"]
    rows = []
    for prefix, name, desc in CATS:
        rows.append(f"""      <tr>
        <td><b>{name}</b><br><span style="font-size:12px;color:var(--ink3)">{desc}</span></td>
        <td class="num">{cat[prefix]}</td>
        <td class="num">{size[prefix] / 1024 / 1024:.2f} MB</td>
        <td class="num">{size[prefix] / cat[prefix] / 1024:.0f} KB</td>
      </tr>""")
    body = "\n".join(rows)
    fmt_text = " · ".join(f"{k} {v}건" for k, v in sorted(fmt.items(), key=lambda x: -x[1]))
    parsed = sum(1 for v in state.values() if v.get("status") == "PARSE_SUCCESS")
    n = len(manifest)
    return HEAD + f"""  <div class="eyebrow"><i></i>CORPUS · 영어 공개 문서 {n}건</div>
  <h1>코퍼스 <span>구성</span></h1>
  <p class="lead">알리바바 클라우드 Model Studio 공식 영어 문서(docs.bailian.console.aliyun.com/en/model-studio)에서 RAG·모델·에이전트 문서를 모아 docx/pdf/md로 변환했습니다. 고객 데이터는 쓰지 않았고, 모든 문서는 공개 문서입니다.</p>
  <table>
    <thead><tr><th>분류</th><th>문서</th><th>용량</th><th>문서당 평균</th></tr></thead>
    <tbody>
{body}
      <tr>
        <td><b>합계</b></td>
        <td class="num">{sum(cat.values())}</td>
        <td class="num">{total / 1024 / 1024:.2f} MB</td>
        <td class="num">{total / sum(cat.values()) / 1024:.0f} KB</td>
      </tr>
    </tbody>
  </table>
  <div class="band">
    <div class="note"><b>형식 분포</b><span>{fmt_text}</span></div>
    <div class="note"><b>업로드</b><span>lease → PUT → AddFile → 파싱 완료까지 4워커 병렬 처리, {parsed}/{n} PARSE_SUCCESS.</span></div>
    <div class="note"><b>왜 공개 문서인가</b><span>실습 데이터는 재현 가능해야 하고, 사내 문서를 넣으면 이후 평가 결과도 공개하기 어려워집니다.</span></div>
  </div>
  <p class="foot">출처: {os.path.relpath(CORPUS, ROOT)}/manifest.json · upload_map.json ({n}건, file_id·status·bytes·source_url)</p>
</div></body></html>
"""


def miss_html(results):
    base = results["c600_rerank_top5"]["rows"]
    custom = {r["id"]: r for r in results.get("custom_c600_rerank", {}).get("rows", [])}
    misses = [r for r in base if not r["hit@1"]]
    out5 = [r for r in misses if r["first_gold_rank"] is None]
    rows = []
    for r in misses:
        rank = "Top5 밖" if r["first_gold_rank"] is None else f"{r['first_gold_rank']}순위"
        c = custom.get(r["id"])
        ctext = "-"
        if c:
            ctext = "Top5 밖" if c["first_gold_rank"] is None else f"{c['first_gold_rank']}순위"
        rows.append(f"""      <tr>
        <td><b>{r['id']}</b></td>
        <td style="font-size:13px">{r['q']}</td>
        <td><span class="pill ok">{r['gold'][0]}</span></td>
        <td class="num">{rank}</td>
        <td><span class="pill warn">{r['top1_doc']}</span></td>
        <td class="num">{ctext}</td>
      </tr>""")
    body = "\n".join(rows)
    n = len(base)
    r1 = results["c600_rerank_top5"]["summary"]["all"]["recall@1"]
    fixed = sum(1 for r in misses if custom.get(r["id"], {}).get("hit@1"))
    broken = sum(1 for r in base if r["hit@1"] and custom.get(r["id"]) and not custom[r["id"]]["hit@1"])
    custom_r1 = results.get("custom_c600_rerank", {}).get("summary", {}).get("all", {}).get("recall@1")
    notes = []
    if misses:
        m = misses[0]
        notes.append(f"""    <div class="note"><b>패턴 1 · 주제 겹침</b><span>{m['id']}은 "{m['q']}"인데 {m['top1_doc']} 문서가 1순위로 나옵니다. 두 문서가 같은 단어를 쓰기 때문에 임베딩이 가깝다고 판단합니다.</span></div>""")
    multi = [r for r in misses if len(r["gold"]) > 1]
    if multi:
        m = multi[0]
        notes.append(f"""    <div class="note"><b>패턴 2 · 질문이 두 문서를 가리킴</b><span>{m['id']}는 정답 문서가 {len(m['gold'])}건이라 {', '.join(m['gold'])}로 갈립니다. 한 문서만 정답으로 둔 평가셋의 한계이기도 합니다.</span></div>""")
    if custom:
        tail = f" 전체 r@1은 {custom_r1:.3f}입니다." if custom_r1 is not None else ""
        if fixed:
            head = f"기준 설정이 틀린 {len(misses)}문항 중 {fixed}문항을 1순위로 올렸습니다."
        else:
            head = f"기준 설정이 틀린 {len(misses)}문항을 1순위로 올리지 못했습니다."
        notes.append(f"""    <div class="note"><b>자체 파이프라인</b><span>{head} 대신 기준 설정이 맞힌 문항 {broken}건이 1순위에서 밀렸습니다.{tail} 순위 재조정의 강점과 약점이 함께 보입니다.</span></div>""")
    band = "\n".join(notes)
    out5_tail = (f"그중 {len(out5)}문항은 Top5 안에 정답 문서가 아예 없었습니다."
                 if out5 else "Top5 안에 정답 문서가 아예 없었던 문항은 없었습니다.")
    return HEAD + f"""  <div class="eyebrow"><i></i>ERROR ANALYSIS · 못 맞힌 질문</div>
  <h1>기준 설정이 <span>틀린 {len(misses)}문항</span></h1>
  <p class="lead">recall@1 {r1:.3f}는 {n}문항 중 {len(misses)}문항에서 1순위가 정답이 아니었다는 뜻입니다. {out5_tail}</p>
  <table>
    <thead><tr><th>ID</th><th>질문</th><th>정답 문서</th><th>정답 순위</th><th>1순위로 나온 문서</th><th>자체 파이프라인</th></tr></thead>
    <tbody>
{body}
    </tbody>
  </table>
  <div class="band">
{band}
  </div>
  <p class="foot">출처: eval/results/c600_rerank_top5.json · eval/results/custom_c600_rerank.json (질문 {n}개, 문서 단위)</p>
</div></body></html>
"""


def lang_html(results):
    picks = [
        ("c600_rerank_top5", "기준 (청크 600 · 리랭크 Top5)"),
        ("c300_rerank_top5", "청크 300"),
        ("c1000_rerank_top5", "청크 1000"),
        ("c600_norerank_top20", "리랭크 OFF"),
        ("c600_dense_only", "벡터 검색만"),
        ("c600_sparse_only", "키워드 검색만"),
        ("custom_c600_rerank", "자체 파이프라인"),
    ]
    rows = []
    for tag, label in picks:
        if tag not in results:
            continue
        s = results[tag]["summary"]
        ko, en = s.get("ko", {}), s.get("en", {})
        rows.append(f"""      <tr>
        <td><b>{label}</b></td>
        <td class="num">{s['all']['recall@1']:.3f}</td>
        <td class="num">{ko.get('recall@1', 0):.3f}</td>
        <td class="num">{en.get('recall@1', 0):.3f}</td>
        <td class="num">{s['all']['recall@5']:.3f}</td>
        <td class="num">{s['all']['mrr']:.3f}</td>
      </tr>""")
    body = "\n".join(rows)
    qs = questions()
    ko_n = sum(1 for q in qs if q["lang"] == "ko")
    en_n = sum(1 for q in qs if q["lang"] == "en")
    base = results["c600_rerank_top5"]["summary"]
    notes = ["""    <div class="note"><b>교차언어 검색</b><span>코퍼스는 영어 문서이고 질문은 한국어·영어가 섞여 있습니다. 한국어 질문은 임베딩 모델이 언어 간 의미를 맞춰 주어야 하고, 질문에 없는 표현을 문서에서 찾아야 해서 더 어렵습니다.</span></div>"""]
    if "c600_norerank_top20" in results:
        v = results["c600_norerank_top20"]["summary"].get("ko", {}).get("recall@1")
        if v is not None:
            notes.append(f"""    <div class="note"><b>리랭크의 역할</b><span>리랭크를 끄면 한국어 r@1이 {v:.3f}까지 떨어집니다. 검색 단계가 만든 순서를 다시 세우는 단계가 교차언어에서 더 중요합니다.</span></div>""")
    if "c600_sparse_only" in results:
        v = results["c600_sparse_only"]["summary"].get("ko", {}).get("recall@1")
        if v is not None:
            notes.append(f"""    <div class="note"><b>키워드 검색의 한계</b><span>키워드 검색만 쓰면 한국어 r@1이 {v:.3f}입니다. 한국어 질문에는 영어 문서와 겹치는 단어가 거의 없기 때문입니다.</span></div>""")
    band = "\n".join(notes)
    return HEAD + f"""  <div class="eyebrow"><i></i>LANGUAGE · 한국어 vs 영어</div>
  <h1>교차언어 검색 <span>성능 차이</span></h1>
  <p class="lead">코퍼스는 영어 문서, 질문은 한국어 {ko_n}개와 영어 {en_n}개입니다. 기준 설정에서 한국어 r@1은 {base.get('ko', {}).get('recall@1', 0):.3f}, 영어 r@1은 {base.get('en', {}).get('recall@1', 0):.3f}입니다.</p>
  <table>
    <thead><tr><th>설정</th><th>전체 r@1</th><th>한국어 r@1</th><th>영어 r@1</th><th>전체 r@5</th><th>MRR</th></tr></thead>
    <tbody>
{body}
    </tbody>
  </table>
  <div class="band">
{band}
  </div>
  <p class="foot">출처: eval/results/*.json (한국어 {ko_n}문항, 영어 {en_n}문항 · 문서 단위 recall)</p>
</div></body></html>
"""


def threshold_html(results):
    picks = [
        ("c600_rerank_top5", "0.01 (기본)", "기준"),
        ("c600_min005", "0.05", ""),
        ("c600_min010", "0.10", ""),
        ("c600_min015", "0.15", ""),
    ]
    rows = []
    for tag, label, note in picks:
        if tag not in results:
            continue
        s = results[tag]["summary"]["all"]
        rows.append(f"""    <div class="row">
      <div class="label">RerankMinScore {label}<small>{note or '리랭크 Top5'}</small></div>
      <div class="track"><div class="fill" style="width:{s['recall@1'] * 100:.1f}%"></div></div>
      <div class="val">{s['recall@1']:.3f}</div>
    </div>
    <div class="row" style="margin-top:-6px">
      <div class="label" style="font-weight:500;color:var(--ink3);font-size:12px">r@5 {s['recall@5']:.3f} · MRR {s['mrr']:.3f}</div>
      <div class="track" style="height:8px"><div class="fill" style="width:{s['recall@5'] * 100:.1f}%;opacity:.45"></div></div>
      <div class="val" style="font-size:12px;color:var(--ink3)">{s['recall@5']:.3f}</div>
    </div>""")
    body = "\n".join(rows)

    def stats(tag):
        if tag not in results:
            return None
        r = results[tag]["rows"]
        return {
            "short": sum(1 for x in r if x["returned"] < 5),
            "empty": sum(1 for x in r if x["returned"] == 0),
            "r5": results[tag]["summary"]["all"]["recall@5"],
            "r1": results[tag]["summary"]["all"]["recall@1"],
            "n": len(r),
        }

    notes = []
    b, m5, m10, m15 = (stats(t) for t in
                       ("c600_rerank_top5", "c600_min005", "c600_min010", "c600_min015"))
    if b and m5:
        same = "완전히 같습니다" if (b["r1"], b["r5"]) == (m5["r1"], m5["r5"]) else "다릅니다"
        notes.append(f"""    <div class="note"><b>0.01 vs 0.05</b><span>기본값 0.01과 0.05의 결과는 {same}. 결과가 5건 미만이 된 문항은 각각 {b['short']}개, {m5['short']}개입니다.</span></div>""")
    if m10:
        tail = (f"그중 {m10['empty']}문항은 아무 문서도 돌려받지 못했습니다."
                if m10["empty"] else "아무 문서도 돌려받지 못한 문항은 없었습니다.")
        notes.append(f"""    <div class="note"><b>0.10부터 잘리기 시작</b><span>{m10['short']}문항에서 결과가 5건 미만으로 줄었고, {tail} r@1 {m10['r1']:.3f}, r@5 {m10['r5']:.3f}.</span></div>""")
    if m15:
        tail = (f"그중 {m15['empty']}문항은 결과가 0건이었습니다."
                if m15["empty"] else "결과가 아예 0건인 문항은 없었습니다.")
        notes.append(f"""    <div class="note"><b>0.15는 검색 결과가 크게 줄어듦</b><span>{m15['short']}문항이 5건 미만으로 줄었고, {tail} r@1 {m15['r1']:.3f}, r@5 {m15['r5']:.3f}. 임계값은 질문 세트로 확인하고 정해야 합니다.</span></div>""")
    band = "\n".join(notes)
    lead_tail = ""
    if m15 and b:
        if m15["r5"] < b["r5"]:
            lead_tail = f" 0.15에서는 recall@5가 {m15['r5']:.3f}까지 떨어졌습니다."
        else:
            lead_tail = f" 0.15까지 올려도 recall@5는 {m15['r5']:.3f}을 유지했습니다."
    return HEAD + f"""  <div class="eyebrow"><i></i>THRESHOLD · 임계값 실험</div>
  <h1>RerankMinScore를 <span>올리면 생기는 일</span></h1>
  <p class="lead">리랭크 점수 하한을 올리면 관련 없는 문서를 덜 보여주지만, 정답 문서도 함께 잘려 나갈 수 있습니다.{lead_tail}</p>
  <div class="chart">
{body}
    <div class="legend"><span><i style="background:linear-gradient(90deg,#4F63F5,#6951FF)"></i>recall@1</span><span><i style="background:linear-gradient(90deg,#4F63F5,#6951FF);opacity:.45"></i>recall@5</span></div>
  </div>
  <div class="band">
{band}
  </div>
  <p class="foot">출처: eval/results/c600_min005.json · c600_min010.json · c600_min015.json · c600_rerank_top5.json</p>
</div></body></html>
"""


def main():
    results = load_results()
    os.makedirs(FIG, exist_ok=True)
    open(os.path.join(FIG, "roadmap.html"), "w").write(roadmap_html(results))
    open(os.path.join(FIG, "corpus.html"), "w").write(corpus_html())
    open(os.path.join(FIG, "miss.html"), "w").write(miss_html(results))
    open(os.path.join(FIG, "lang.html"), "w").write(lang_html(results))
    open(os.path.join(FIG, "threshold.html"), "w").write(threshold_html(results))
    print("written:", sorted(os.listdir(FIG)))


if __name__ == "__main__":
    main()
