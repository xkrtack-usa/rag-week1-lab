#!/usr/bin/env python3
"""Generate result figures (HTML) from eval/results/*.json and evidence/kb_stats.json."""
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "docs", "figures")
RESULTS = os.path.join(ROOT, "eval", "results")
KB_PREFIX = os.environ.get("KB_PREFIX", "rag-week1-en")

HEAD = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css">
<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="base.css">
</head><body><div class="wrap">
"""

LABELS = {
    "c300_rerank_top5": ("청크 300", "관리형 KB · 리랭크 Top5"),
    "c600_rerank_top5": ("청크 600 (기준)", "관리형 KB · 리랭크 Top5"),
    "c1000_rerank_top5": ("청크 1000", "관리형 KB · 리랭크 Top5"),
    "c600_rerank_top20": ("리랭크 Top20", "관리형 KB · 후보 20개 반환"),
    "c600_norerank_top20": ("리랭크 OFF", "관리형 KB · 검색만 Top20"),
    "c600_topk5": ("후보 Top5", "Dense 5 + Sparse 5"),
    "c600_topk50": ("후보 Top50", "Dense 50 + Sparse 50"),
    "c600_topk100": ("후보 Top100", "Dense 100 + Sparse 100"),
    "c600_min005": ("임계값 0.05", "RerankMinScore"),
    "c600_min010": ("임계값 0.10", "RerankMinScore"),
    "c600_min015": ("임계값 0.15", "RerankMinScore"),
    "c600_dense_only": ("벡터 검색만", "Dense 20 · Sparse 0"),
    "c600_sparse_only": ("키워드 검색만", "Dense 0 · Sparse 20"),
    "c600_rewrite": ("질문 재작성 ON", "EnableRewrite"),
    "custom_c600_rerank": ("자체 파이프라인", "v4 임베딩 + qwen3-rerank"),
    "custom_c600_norerank": ("자체 · 리랭크 OFF", "v4 임베딩 코사인 Top20"),
}

ORDER = [
    "c600_rerank_top5", "c300_rerank_top5", "c1000_rerank_top5",
    "c600_rerank_top20", "c600_norerank_top20", "c600_topk5", "c600_topk50", "c600_topk100",
    "c600_min005", "c600_min010", "c600_min015",
    "c600_dense_only", "c600_sparse_only", "c600_rewrite",
    "custom_c600_rerank", "custom_c600_norerank",
]


def load():
    out = {}
    for path in glob.glob(os.path.join(RESULTS, "*.json")):
        data = json.load(open(path))
        out[data["tag"]] = data
    return out


def qcount(results):
    for tag in ORDER:
        rows = results.get(tag, {}).get("rows", [])
        if rows:
            ko = sum(1 for r in rows if r.get("lang") == "ko")
            en = sum(1 for r in rows if r.get("lang") == "en")
            return len(rows), ko, en
    return 0, 0, 0


def chart_html(results):
    rows = []
    for tag in ORDER:
        if tag not in results:
            continue
        summary = results[tag]["summary"]
        allm = summary["all"]
        ko = summary.get("ko", {})
        en = summary.get("en", {})
        label, sub = LABELS.get(tag, (tag, ""))
        cls = "alt" if tag.startswith("custom") else ("green" if tag == "c600_rerank_top5" else "")
        rows.append(f"""    <div class="row">
      <div class="label">{label}<small>{sub}</small></div>
      <div class="track"><div class="fill {cls}" style="width:{allm['recall@1'] * 100:.1f}%"></div></div>
      <div class="val">{allm['recall@1']:.3f}</div>
    </div>
    <div class="row" style="margin-top:-6px">
      <div class="label" style="font-weight:500;color:var(--ink3);font-size:12px">한국어 r@1 {ko.get('recall@1', 0):.3f} · 영어 r@1 {en.get('recall@1', 0):.3f} · r@5 {allm['recall@5']:.3f} · MRR {allm['mrr']:.3f}</div>
      <div class="track" style="height:8px"><div class="fill {cls}" style="width:{allm['mrr'] * 100:.1f}%;opacity:.45"></div></div>
      <div class="val" style="font-size:12px;color:var(--ink3)">{allm['mrr']:.3f}</div>
    </div>""")
    body = "\n".join(rows)
    n, ko, en = qcount(results)
    return HEAD + f"""  <div class="eyebrow"><i></i>EXPERIMENT · 검색 품질 비교</div>
  <h1>설정별 <span>recall@1</span> (질문 {n}개)</h1>
  <p class="lead">막대 = 전체 recall@1, 아래 가는 막대 = MRR. 기준 설정(청크 600 · 리랭크 Top5)과 비교해 어떤 선택이 실제로 점수를 올리는지 확인했습니다.</p>
  <div class="chart">
{body}
    <div class="legend"><span><i style="background:linear-gradient(90deg,#0E9F6E,#34D399)"></i>기준 설정</span><span><i style="background:linear-gradient(90deg,#4F63F5,#6951FF)"></i>관리형 KB 변형</span><span><i style="background:linear-gradient(90deg,#FF6A00,#FFA13C)"></i>자체 파이프라인</span></div>
  </div>
  <p class="foot">출처: eval/results/*.json · 질문 {n}개(한국어 {ko}, 영어 {en}) · 문서 단위 recall</p>
</div></body></html>
"""


def table_html(results):
    stats = json.load(open(os.path.join(ROOT, "evidence", "kb_stats.json")))
    rows = []
    docs = 0
    for name, kb in stats.items():
        if not name.startswith(KB_PREFIX):
            continue
        tag = f"c{kb['chunk_size']}_rerank_top5"
        summary = results.get(tag, {}).get("summary", {}).get("all", {})
        docs = max(docs, kb["documents"])
        rows.append(f"""      <tr>
        <td><b>{name}</b><br><span style="font-size:12px;color:var(--ink3)">index_id {kb['index_id']}</span></td>
        <td class="num">{kb['chunk_size']}</td>
        <td class="num">{kb['overlap']}</td>
        <td class="num">{kb['documents']}</td>
        <td class="num">{kb['total_chunks']:,}</td>
        <td class="num">{kb['avg_chunks_per_doc']}</td>
        <td class="num">{summary.get('recall@1', 0):.3f}</td>
        <td class="num">{summary.get('recall@5', 0):.3f}</td>
        <td class="num">{summary.get('mrr', 0):.3f}</td>
      </tr>""")
    body = "\n".join(rows)
    by_chunk = {}
    for name, kb in stats.items():
        if name.startswith(KB_PREFIX):
            by_chunk[kb["chunk_size"]] = results.get(f"c{kb['chunk_size']}_rerank_top5", {}).get("summary", {}).get("all", {})
    read = "청크가 작을수록 후보가 늘어 리랭크 부담이 커집니다."
    c600, c1000 = by_chunk.get(600, {}), by_chunk.get(1000, {})
    if c600 and c1000:
        read = (f"600은 r@5 {c600['recall@5']:.3f}으로 가장 안정적입니다. "
                f"1000은 r@1이 {c1000['recall@1']:.3f}로 높지만 r@5가 {c1000['recall@5']:.3f}으로 내려가, "
                "한 문항에서 정답 문서가 Top5 밖으로 밀려납니다.")
    return HEAD + f"""  <div class="eyebrow"><i></i>EVIDENCE · 지식베이스 {len(rows)}개</div>
  <h1>청크 크기 A/B <span>지식베이스 현황</span></h1>
  <p class="lead">같은 영어 문서 {docs}건을 청크 설정만 바꿔 {len(rows)}개 지식베이스로 인덱싱했습니다. 청크가 작을수록 청크 수가 늘고, 검색 품질은 600에서 가장 안정적이었습니다.</p>
  <table>
    <thead><tr><th>지식베이스</th><th>ChunkSize</th><th>Overlap</th><th>문서</th><th>청크</th><th>문서당 청크</th><th>recall@1</th><th>recall@5</th><th>MRR</th></tr></thead>
    <tbody>
{body}
    </tbody>
  </table>
  <div class="band">
    <div class="note"><b>임베딩·리랭크</b><span>3개 모두 text-embedding-v2 + gte-rerank-hybrid, RerankMinScore 0.01 (국제 사이트 기본값).</span></div>
    <div class="note"><b>저장소</b><span>SinkType DEFAULT, 벡터 저장 인스턴스 gp-******** (ap-southeast-1).</span></div>
    <div class="note"><b>읽는 법</b><span>{read}</span></div>
  </div>
  <p class="foot">출처: evidence/kb_stats.json (ListIndexDocuments + ListChunks) · eval/results/c*_rerank_top5.json</p>
</div></body></html>
"""


def main():
    results = load()
    os.makedirs(FIG, exist_ok=True)
    open(os.path.join(FIG, "eval_chart.html"), "w").write(chart_html(results))
    open(os.path.join(FIG, "kb_table.html"), "w").write(table_html(results))
    print("figures written:", sorted(os.listdir(FIG)))


if __name__ == "__main__":
    main()
