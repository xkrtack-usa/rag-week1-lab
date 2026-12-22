[Korean version](README.ko.md) · [Word version (.docx)](docx/rag-week1-blog-en.docx) · Account and resource identifiers are masked.

# RAG Week 1: Measuring Retrieval Quality

39 public English documents went into Alibaba Cloud Model Studio, and 40 Korean and English questions were used to compare 16 retrieval settings.

2026-12-18 · region ap-southeast-1 · a hands-on note, from setup to a working app

![screenshots_en/fig_cover.png](screenshots_en/fig_cover.png)

## Contents

- [Introduction](#introduction)
- [Environment and architecture](#environment-and-architecture)
- [Building the corpus](#building-the-corpus)
- [Where it broke, and the workarounds](#where-it-broke-and-the-workarounds)
- [Measuring retrieval quality](#measuring-retrieval-quality)
  - [Chunk size A/B](#chunk-size-ab)
  - [Korean vs English questions](#korean-vs-english-questions)
  - [Raising the score threshold](#raising-the-score-threshold)
  - [Looking at the misses](#looking-at-the-misses)
- [A hand-rolled vector pipeline](#a-hand-rolled-vector-pipeline)
- [An app that answers from retrieved context](#an-app-that-answers-from-retrieved-context)
- [Console screenshots](#console-screenshots)
- [Wrap-up](#wrap-up)
- [Appendix: reproduce it](#appendix-reproduce-it)

## Introduction

There is a large gap between building a RAG system and building a good one. You load documents, ask a question, and get a plausible answer — but if nobody knows whether that answer came from the right document, there is nothing to improve. So the goal for this week was not “I created a knowledge base” but “I can say, with numbers, which settings improve retrieval.”

In Korea there are not many chances to try RAG, fine-tuning, or agent building hands-on. So I drew up a roadmap and started with week 1, RAG. The work itself was simple: collect 39 public documents, build three knowledge bases, fix 40 questions and their gold documents, then vary chunk size, candidate count, reranking, and thresholds while measuring recall@k. At the end I attached a streaming app that answers directly from the retrieved context.

This post is the record of that process, including the places where it broke and how I worked around them.

*Figure 1. The week-1 flow*

![Figure 1. The week-1 flow](screenshots_en/fig_roadmap.png)

## Environment and architecture

Everything ran on the international site of Alibaba Cloud Model Studio, in ap-southeast-1 (Singapore), inside a dedicated workspace. The managed knowledge base handles storage and indexing, the Retrieve API handles search, and qwen-plus generates the answer. The corpus is English while the questions mix Korean and English, so the setup also shows how well the retrieval step handles cross-lingual queries.

*Figure 2. Managed RAG pipeline on Model Studio*

![Figure 2. Managed RAG pipeline on Model Studio](screenshots_en/fig_arch_managed.png)

I chose the managed knowledge base because it does parsing, chunking, embedding, and vector storage in one step. The trade-off is that you cannot fine-tune chunk boundaries or pick the embedding model. That limitation is exactly why I later compared it against a pipeline I built myself.

## Building the corpus

The corpus is 39 documents about RAG, model calling, and agents, taken from the official Alibaba Cloud documentation. The sources are web pages, so I converted them to docx, pdf, and md before uploading. No customer data was used: lab data has to be reproducible, and internal documents would make the results impossible to publish.

*Figure 3. Corpus composition*

![Figure 3. Corpus composition](screenshots_en/fig_corpus.png)

English documents were a deliberate choice. An earlier run used Chinese documents with Chinese questions, which made retrieval easy. With English documents, a Korean question has to find an English document, so the task is harder — and Korean and English questions can be compared in the same table. 357 Chinese code blocks left on the English pages were dropped during conversion, so the corpus contains no Chinese characters at all.

Upload followed four steps: request a temporary upload URL, transfer the file, register the document, and check the parse status. Running all 39 sequentially looked slow, so I ran four workers in parallel; all 39 parsed successfully.

*Figure 4. Upload of 39 documents and creation of 3 knowledge bases*

![Figure 4. Upload of 39 documents and creation of 3 knowledge bases](screenshots_en/fig_term_pipeline.png)

I built three knowledge bases with chunk sizes 300, 600, and 1000. The same documents are indexed three times, so later experiments can change only the chunk size. Chunk counts were 8,197, 4,082, and 2,455, averaging 210.2, 104.7, and 62.9 chunks per document.

## Where it broke, and the workarounds

Half of the lab time went into unblocking things. The first was document parsing. The model pricing page puts every region and every model into one document, over 800,000 characters. The PDF version had not finished parsing after 80 minutes, and the same content re-uploaded as Markdown failed with a parse error.

*Figure 5. Working around the 800k-character pricing document*

![Figure 5. Working around the 800k-character pricing document](screenshots_en/fig_term_blocker.png)

The third attempt passed: a 196 KB excerpt keeping only the sections used in the lab. The excerpt keeps Qwen text generation, embeddings, reranking, and cost control; the full table is kept separately as the original file. The gold document for pricing questions is still md05-model-pricing, so the evaluation set did not change. The lesson: split very large tables into separate documents before uploading.

The second was the console. On this account the knowledge base console UI does not open, so I automated the whole path — upload, index, retrieve — through OpenAPI. The bl CLI's knowledge commands are pinned to a mainland region endpoint and failed authentication against the Singapore workspace, so I switched to calling the bailian OpenAPI (2023-12-29) directly with the aliyun CLI.

Two more things got in the way. Array parameters such as a list of document IDs cannot go into a JSON input file and must be passed as command-line flags. And Retrieve's rerank settings only work as top-level parameters, not as an array; even when reranking is off, the result-count parameter still has to be sent. After a few attempts I settled the call shape and froze it in the scripts so the same mistakes do not repeat.

Model choice was also constrained. The managed knowledge base is fixed to text-embedding-v2 for embeddings and gte-rerank-hybrid for reranking. Since newer models were not available there, I kept that combination for the managed side and used text-embedding-v4 with qwen3-rerank only in the hand-rolled pipeline.

## Measuring retrieval quality

Evaluation used 40 questions: 30 Korean, 10 English, each with a pre-assigned gold document. Metrics are document-level recall@1, recall@3, recall@5, and MRR — recording the first position at which a gold document appears, so scoring stays at document level even when chunks are small.

*Figure 6. Measuring recall@k with 40 questions*

![Figure 6. Measuring recall@k with 40 questions](screenshots_en/fig_term_retrieve.png)

The baseline is chunk 600, 20 vector candidates plus 20 keyword candidates, reranked down to the top 5. It produced recall@1 0.950, recall@5 1.000, MRR 0.975. All 40 questions had a gold document inside the top 5; only two had the wrong document at rank 1.

*Figure 7. recall@1 and MRR by setting*

![Figure 7. recall@1 and MRR by setting](screenshots_en/fig_eval_chart.png)

From that baseline I changed one thing at a time: chunk size, candidate count, rerank count, threshold, retrieval mode, and query rewriting — 14 variants plus 2 hand-rolled pipeline settings, 16 in total.

*Table 1. Retrieval experiments (40 questions, document level)*

| Setting | Chunk | Candidates (vector+keyword) | Rerank | Threshold | r@1 | r@3 | r@5 | MRR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline (chunk 600) | 600 | 20+20 | top 5 | 0.01 | 0.950 | 1.000 | 1.000 | 0.975 |
| Chunk 300 | 300 | 20+20 | top 5 | 0.01 | 0.950 | 1.000 | 1.000 | 0.975 |
| Chunk 1000 | 1000 | 20+20 | top 5 | 0.01 | 0.975 | 0.975 | 0.975 | 0.975 |
| Candidates 50+50 | 600 | 50+50 | top 5 | 0.01 | 0.975 | 1.000 | 1.000 | 0.983 |
| Candidates 100+100 | 600 | 100+100 | top 5 | 0.01 | 0.950 | 1.000 | 1.000 | 0.971 |
| Candidates 5+5 | 600 | 5+5 | top 5 | 0.01 | 0.900 | 0.950 | 0.950 | 0.921 |
| Rerank top 20 | 600 | 20+20 | top 20 | 0.01 | 0.950 | 1.000 | 1.000 | 0.975 |
| No rerank | 600 | 20+20 | none | - | 0.825 | 0.925 | 0.925 | 0.886 |
| Threshold 0.05 | 600 | 20+20 | top 5 | 0.05 | 0.950 | 1.000 | 1.000 | 0.975 |
| Threshold 0.10 | 600 | 20+20 | top 5 | 0.10 | 0.950 | 1.000 | 1.000 | 0.975 |
| Threshold 0.15 | 600 | 20+20 | top 5 | 0.15 | 0.950 | 1.000 | 1.000 | 0.975 |
| Vector only | 600 | 20+0 | top 5 | 0.01 | 0.950 | 1.000 | 1.000 | 0.975 |
| Keyword only | 600 | 0+20 | top 5 | 0.01 | 0.700 | 0.700 | 0.725 | 0.705 |
| Query rewrite | 600 | 20+20 | top 5 | 0.01 | 0.950 | 1.000 | 1.000 | 0.975 |
| Custom pipeline | 600 | 20 (vector only) | qwen3-rerank 5 | - | 0.775 | 0.900 | 0.975 | 0.847 |
| Custom, no rerank | 600 | 20 (vector only) | none | - | 0.800 | 0.850 | 0.975 | 0.856 |

Five things stand out. First, reranking matters most: turning it off drops recall@1 from 0.950 to 0.825 and recall@5 from 1.000 to 0.925. Second, keyword-only search falls to 0.700, and seven questions returned no documents at all; vector-only matched the baseline exactly. Third, candidates cannot be too few — 5 candidates gave recall@1 0.900, while 50 gave the best 0.975. Fourth, chunk 600 is the most stable: 300 doubles the chunk count, and 1000 has a higher recall@1 (0.975) but pushes one question's gold document out of the top 5. Fifth, query rewriting and thresholds did nothing on this question set.

### Chunk size A/B

*Figure 8. Chunk-size A/B knowledge bases*

![Figure 8. Chunk-size A/B knowledge bases](screenshots_en/fig_kb_table.png)

Chunk 300 beats 600 on Korean questions (recall@1 0.967) but drops to 0.900 on English ones. Smaller chunks keep less context per chunk, which seems to preserve the expressions Korean questions look for while scattering the evidence English questions need. Chunk 1000 is the opposite: too much in one chunk, and it missed a streaming question entirely.

### Korean vs English questions

*Figure 9. Cross-lingual retrieval gap*

![Figure 9. Cross-lingual retrieval gap](screenshots_en/fig_lang.png)

The corpus is English; the questions are 30 Korean and 10 English. At baseline, Korean recall@1 is 0.933 and English recall@1 is 1.000 — every English question was correct at rank 1. Korean questions have to land in the same vector space as English documents and find wording that is not in the question, which is harder.

The gap widens sharply with the setting: 0.800 for Korean without reranking, 0.600 with keyword-only search, 0.700 in the hand-rolled pipeline. Reranking, which re-orders what retrieval produced, matters more in the cross-lingual case.

### Raising the score threshold

*Figure 10. What happens when RerankMinScore goes up*

![Figure 10. What happens when RerankMinScore goes up](screenshots_en/fig_threshold.png)

Raising the rerank score floor can hide irrelevant documents. On this question set there was no gain. Up to 0.05 the results were identical to baseline; at 0.10 one question and at 0.15 six questions received fewer than five results. Yet recall@1 stayed 0.950 and recall@5 stayed 1.000: the gold documents were not cut, only the non-gold ones were.

So do not pick a threshold by feel. Find the point where the result count actually starts to drop on your own question set, then decide.

### Looking at the misses

*Figure 11. The two questions the baseline got wrong*

![Figure 11. The two questions the baseline got wrong](screenshots_en/fig_miss.png)

0.950 means rank 1 was wrong on 2 of 40 questions. In both cases the gold document sat at rank 2, so recall@3 is already 1.000.

One is topic overlap. Asked how to diagnose irrelevant documents mixed into search results, the search-filters document came first — the two documents share vocabulary, so the embeddings sit close together. The other is a question that points at two documents at once: asking how to filter the search scope by tags has two gold documents, and the split is partly a limitation of an evaluation set that allows only one gold document.

## A hand-rolled vector pipeline

The managed knowledge base is convenient but does not let you choose chunk boundaries or models. So I built a pipeline over the same 39 documents: paragraph-level chunks of 600 characters with 100 overlap, 1024-dimension vectors from text-embedding-v4, top 20 by cosine similarity in NumPy, then qwen3-rerank down to 5. That produced 5,909 chunks and a 24 MB vector file.

*Figure 12. Managed KB vs custom pipeline A/B*

![Figure 12. Managed KB vs custom pipeline A/B](screenshots_en/fig_arch_custom.png)

*Table 2. Managed KB vs custom pipeline (same 40 questions)*

| Approach | Embedding | Rerank | r@1 | r@3 | r@5 | MRR |
| --- | --- | --- | --- | --- | --- | --- |
| Managed KB (baseline) | text-embedding-v2 | gte-rerank-hybrid | 0.950 | 1.000 | 1.000 | 0.975 |
| Managed KB (no rerank) | text-embedding-v2 | none | 0.825 | 0.925 | 0.925 | 0.886 |
| Custom pipeline (rerank) | text-embedding-v4 | qwen3-rerank | 0.775 | 0.900 | 0.975 | 0.847 |
| Custom pipeline (no rerank) | text-embedding-v4 | none | 0.800 | 0.850 | 0.975 | 0.856 |

The managed side won. The custom pipeline scored recall@1 0.775 and MRR 0.847 against the baseline's 0.950 and 0.975, with a much wider language gap: 0.700 on Korean, 1.000 on English. It did not lift either of the two baseline misses to rank 1, and it pushed seven questions the baseline got right out of rank 1.

The difference starts with the retrieval mode: the custom pipeline uses dense vectors only, while the managed side combines vector and keyword candidates. The embedding model and chunking differ too, so no single cause can be claimed. Turning reranking off actually raises the custom pipeline to 0.800, which means qwen3-rerank was reshuffling ranks often on this question set.

These numbers should not be copied as-is, though. The custom pipeline's chunks and models were chosen with this question set in mind, while the managed knowledge base ran near its defaults. Had the managed side been able to use the same models, the gap would likely have been smaller.

## An app that answers from retrieved context

Finally I built an app that answers directly from the retrieved context: question and streaming answer on the left, retrieved sources on the right. The answer is instructed to use only the reference documents and to cite source numbers. The demo ships with a Korean and an English UI; the English screens below were produced by a live run against the same knowledge base.

*Figure 13. Retrieval-only mode*

![Figure 13. Retrieval-only mode](screenshots_en/app_desktop_search.png)

Switching to retrieval-only mode shows results and scores without an answer, which is more convenient when checking retrieval quality.

*Figure 14. Retrieval plus answer generation*

![Figure 14. Retrieval plus answer generation](screenshots_en/app_desktop_ask.png)

The mobile layout works the same way; on a narrow screen the question area and the sources area stack vertically.

*Figure 15. Mobile — question and answer (left), retrieved sources (right)*

![Figure 15. Mobile — question and answer (left), retrieved sources (right)](screenshots_en/mobile_parts/mobile_chat.png)

![Figure 15. Mobile — question and answer (left), retrieved sources (right)](screenshots_en/mobile_parts/mobile_sources.png)

Retrieval took 1.5–1.6 seconds in the runs shown here; answer generation used 755–805 input tokens and 190–195 output tokens. The source cards show English text because the corpus is English, and with the English UI the answer comes back in English as well.

## Console screenshots

This is the Model Studio console of the account used for the lab, with the region set to Singapore and the language to English. The model list shows qwen-plus and the embedding and rerank models used here.

*Figure 16. Model Studio console — Models page*

![Figure 16. Model Studio console — Models page](screenshots_en/console/console_models.png)

This single screenshot is all there is. The knowledge base console UI does not open on this account, so knowledge base creation and retrieval are documented through OpenAPI responses and logs — the terminal figures above are that evidence.

## Wrap-up

One line for week 1: measure retrieval quality before changing models. With 40 questions and gold documents fixed up front, choosing chunk size, reranking, or a threshold became a decision made with numbers rather than by feel.

Next week moves on to fine-tuning. Reusing the same question set should make it possible to compare retrieval quality and generation quality separately.

## Appendix: reproduce it

```bash
# 1) upload the corpus (temporary URL -> transfer -> register -> check parsing)
CORPUS_DIR=corpus_en python3 kb_upload.py

# 2) create three knowledge bases by chunk size
python3 kb_create.py rag-week1-en-c600 600 100
python3 kb_create.py rag-week1-en-c300 300 50
python3 kb_create.py rag-week1-en-c1000 1000 150

# 3) knowledge base stats (documents, chunks)
python3 kb_stats.py

# 4) evaluate each setting (40 questions)
KB=rag-week1-en-c600
python3 eval_run.py --kb $KB --tag c600_rerank_top5 --rerank-topn 5
python3 eval_run.py --kb $KB --tag c600_norerank_top20 --rerank-topn 20 --no-rerank
python3 eval_run.py --kb $KB --tag c600_min015 --min-score 0.15

# 5) hand-rolled vector pipeline
python3 custom_pipeline.py build --tag c600
python3 custom_pipeline.py eval --tag c600 --top-k 20 --rerank-topn 5 --out custom_c600_rerank

# 6) run the Q&A app (http://127.0.0.1:8765, add ?lang=en for the English UI)
python3 app/server.py

# 7) rebuild the figures
python3 docs/make_figures.py
python3 docs/make_figures2.py
python3 docs/make_figures3.py
```

*Table 3. Resources created in the lab*

| Resource | Detail |
| --- | --- |
| 3 knowledge bases | rag-week1-en-c300 (8,197 chunks) · rag-week1-en-c600 (4,082 chunks) · rag-week1-en-c1000 (2,455 chunks) |
| Corpus | 39 public English documents (23 docx · 10 pdf · 6 md), 5.46 MB, 2,546,287 characters |
| Embedding · rerank | Managed: text-embedding-v2 + gte-rerank-hybrid; custom pipeline: text-embedding-v4 + qwen3-rerank |
| Custom vectors | 5,909 chunks · 1024-dimension float32 vectors (24.2 MB) |
| App | qwen-plus streaming answer + retrieved-source panel (local 127.0.0.1:8765, Korean or English UI) |

Finally, the limits. Only the Models page was captured from the console: the knowledge base console UI does not open on this account, so the remaining evidence is CLI responses and the app screens above. Costs were not tallied. When you finish the lab, clean up the knowledge bases and API keys. The 40 questions are a lab set built for this exercise and do not represent production retrieval quality.

## Repository layout

```
README.md / README.ko.md        blog post (English / Korean)
docx/rag-week1-blog-en.docx     Word version, English (18 figures)
docx/rag-week1-blog-ko.docx     Word version, Korean
screenshots_en/                 18 English figures and screenshots
screenshots/                    18 Korean figures and screenshots
eval/questions.json             40 questions with gold documents
eval/results/*.json             per-question results for 16 settings
evidence/kb_stats.json          document and chunk stats for the 3 knowledge bases
evidence/logs/                  upload, evaluation and custom-pipeline run logs
corpus_en/manifest.json         the 39 corpus documents and their source URLs
corpus_en/upload_map.json       per-document parse status (file IDs removed)
app/                            retrieval + streaming answer demo (Korean / English UI)
docs/figures_en/                English figure HTML sources
docs/figures/                   Korean figure HTML sources
*.py                            corpus, upload, KB creation, evaluation, custom pipeline
tools/                          doc crawling and headless screenshots
```

## Reproduce it

The 39 corpus documents are not included. Rather than redistributing Alibaba Cloud's official documentation, the manifest and the collection scripts are published so anyone can fetch the same pages: `corpus_en/manifest.json` holds the 39 slugs and source URLs.

Requires Python 3.11+, `numpy`, `python-docx`, `certifi`, `Pillow`, an aliyun CLI with the bailian action, plus Node.js and Chrome for figure rendering.

```bash
# 0) environment variables (your own account values)
export BAILIAN_WORKSPACE_ID=<workspace-id>
export BAILIAN_MAAS_ENDPOINT=https://<workspace-id>.ap-southeast-1.maas.aliyuncs.com
export ALIYUN_PROFILE=<aliyun-cli-profile>
export DASHSCOPE_API_KEY=<api-key>        # for the app's answer generation

# 1) collect the corpus (English official docs -> docx/pdf/md)
python3 tools/crawl_en_docs.py
python3 build_corpus_en.py

# 2) upload -> 3 knowledge bases -> stats -> evaluation -> custom pipeline -> app
#    see "Appendix: reproduce it" in the post

# 3) app config
cp app/config.example.json app/config.json   # fill in workspace_id, index_id, base_url
python3 app/server.py                        # http://127.0.0.1:8765 — add ?lang=en for the English UI

# 4) rebuild the figures
python3 docs/make_figures.py && python3 docs/make_figures2.py && python3 docs/make_figures3.py
node tools/shot.mjs "file://$PWD/docs/figures_en/eval_chart.html" /tmp/fig_eval_chart 1440
```

The Word builders (`docs/build_docx.py`, `docs/build_docx_en.py`) use a separate style-template docx, so they are not included; the finished files are in `docx/`. The Korean generators in `docs/make_figures*.py` produce the Korean labels; `docs/figures_en/` holds the English translations of those figure sources, with identical numbers.

## Masking

- Workspace ID, vector-store instance ID, tenant number, category/file IDs and knowledge base index IDs are masked or replaced with name-based labels (`kb-c600` and similar). The workspace-scoped endpoint is read from an environment variable.
- No API keys, AccessKeys or signed upload URLs are present.
- The browser bookmarks bar and the account avatar were removed from the console screenshot.
- Archives from the earlier Chinese-language run (corpus, evaluation, screenshots) are excluded.

Figures and both Word documents were re-rendered with the masked values; the evaluation numbers and per-question results are unchanged. The English figures are translations of the Korean ones with identical numbers, and the English app screenshots come from a live run against the same knowledge base.

## Sources and limits

- Corpus: 39 English official Alibaba Cloud Model Studio documents (URLs in `corpus_en/manifest.json`). No customer data was used.
- The 40 questions and gold documents are a lab set built for this exercise and do not represent production retrieval quality.
- The console evidence is a single Models-page screenshot. The knowledge base console UI does not open on this account, so upload, indexing and retrieval went through OpenAPI; the terminal figures are transcriptions of real run logs.
- Costs were not tallied.