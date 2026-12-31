# Retrieval validation / 检索验证

This directory contains a reproducible development-only audit for the bilingual supervision index. It does not establish clinical effectiveness, therapist competence, or generalization. The query fixtures were written by Codex and require later expert review.

此目录保存双语督导索引的可复现开发审计。它不证明临床有效性、督导能力或外部泛化。检索问题由 Codex 编写，正式研究前仍需专业人员复核。

## What is measured / 测量内容

- `development.psv` and `challenge.psv` contain 75 concepts and 287 disjoint concepts, each in Chinese and English. Each positive has an intended principle, optional related principles and contrast foils. Negative cases test clarification, no-match and outside-routine-scope gates.
- The frozen lock records the index hash, BGE-M3 revision, ranking parameters and source-file hashes.
- `run.py` compares body-only, bilingual dense, BM25, tag, hybrid and optional local M3 reranking. It writes `metrics.json` and `by-query.jsonl`.
- `integrity.py` checks all 362 Chinese principle titles, 362 English descriptions, 1,842 scenario keys, 647 indexed tag pairs and 1,726 aliases.
- `tag_lookup.py` tests controlled tag selectors. It is a wiring test, not a paraphrase benchmark.
- `runtime_check.py` replays the public API with live local BGE-M3 and optional reranker, recording p50, p95 and p99 latency.
- `report.py` verifies summaries against traces and produces `all.csv`, `failures.csv` and a summary. Every failure stays visible.
- `review_pool.py prepare` creates two masked, independently shuffled assessor sheets. `resolve` requires complete grades and sends disagreements to adjudication before producing metrics.

## Reproduce / 复现

[Configure the workspace](../docs/deployment.en.md) and install both ZIPs. Keep the encoder and reranker running in **two separate terminals** in the model environment. Set `BGE_MODEL_DIR` and `RERANK_MODEL_DIR` to the respective local model directories. At the checkout root, use a third terminal with `THERASKILL_AGENT_ROOT` set to the workspace where you installed the resources.

按[中文部署说明](../docs/deployment.zh.md)安装两个 ZIP。编码服务和重排服务分别在两个模型终端前台运行，第三个终端从仓库根目录使用应用环境执行校验。两个模型终端分别设置本机权重目录 `BGE_MODEL_DIR` 和 `RERANK_MODEL_DIR`，应用终端沿用安装时的 `THERASKILL_AGENT_ROOT`。下面的命令为每次运行新建输出目录。

~~~bash
# Model terminal 1
python scripts/TheraSkill/serve_local_bge.py --model-dir "${BGE_MODEL_DIR:?Set the local BGE-M3 weights directory}" --port 18193
~~~

~~~bash
# Model terminal 2
python scripts/TheraSkill/serve_m3_reranker.py --model-dir "${RERANK_MODEL_DIR:?Set the reranker weights directory}" --port 18194
~~~

~~~bash
# Application terminal
: "${THERASKILL_AGENT_ROOT:?Set the installed workspace directory}"
export THERASKILL_SUPERVISION_RERANK_PORT=18194
INDEX="$THERASKILL_AGENT_ROOT/data/theraskill/indexes/tsa-supervision-bge-m3"
mkdir -p "$THERASKILL_AGENT_ROOT/artifacts"
OUT="$(mktemp -d "$THERASKILL_AGENT_ROOT/artifacts/retrieval.XXXXXXXX")"
python scripts/TheraSkill/verify_supervision_retrieval.py --index "$INDEX" --report "$OUT/runtime.json"
python -m benchmarks.retrieval.integrity --index "$INDEX" --report "$OUT/integrity-live.json"
python -m benchmarks.tag_lookup --index "$INDEX" --report "$OUT/tag-aliases-live.json"
python -m benchmarks.retrieval.run --index "$INDEX" --split development --output "$OUT/development-v1" --cache "$OUT/cache-v1" --rerank-port 18194
python -m benchmarks.retrieval.run --index "$INDEX" --split challenge --lock benchmarks/frozen/frozen-v1.json --output "$OUT/challenge-v1" --cache "$OUT/cache-v1" --rerank-port 18194
~~~

The challenge set must remain locked. Create a new frozen version whenever fixtures, ranking code, index content, embedding revision or reranker weights change. Never interpret a challenge score after silently changing its denominator.

## Frozen v1 results / 冻结版 v1 的开发结果

The frozen v1 audit uses 574 challenge positives, 64 negatives and 287 paired concepts. With local CPU BGE-M3 and local M3 reranking, reranked retrieval reached Hit@1 536/574 (93.38%), Hit@5 558/574 (97.21%), MRR@10 0.949784 and coverage 99.13%. The numbers are software-audit results from Codex-authored labels. They are not human relevance judgments.

The full ranker's unthresholded tag bonus changed Hit@1 from 501/574 to 499/574, with a paired bootstrap delta of −0.003484 and 95% interval [−0.022648, 0.015679]. After reranking, tags changed 535/574 to 536/574, delta 0.001742 and interval [0, 0.005226]. Tags remain low-weight auxiliary signals. Explicit canonical and alias selectors are tested separately and should not be conflated with natural-language quality.

The v1 masked pool has 38 bilingual questions, 19 concepts and 178 candidate judgments per assessor. Its forms are blank. Human assessment is required before it can support a publication claim.

Explicit alias filters placed an intended principle first for 1,726/1,726 aliases. The same words as free-text queries placed it first for 1,326/1,726 aliases with default hybrid ranking. These checks measure two different retrieval tasks.

开发集与挑战集分别覆盖 75 和 287 个互不重叠的概念。挑战集含 574 条中英文正向查询和 64 条负向查询，后者考查需要澄清、没有匹配及超出督导范围的情况。保留逐条轨迹、失败清单和各指标的分母。对冻结集使用的索引、权重、排序实现或问题集做修改时，需另建冻结版本。

冻结版 v1 使用 CPU 上的 BGE-M3 和 M3 重排。正向查询 Hit@1 为 536/574，Hit@5 为 558/574，MRR@10 为 0.949784，覆盖率为 99.13%。未重排时，加入标签分数使 Hit@1 从 501/574 变为 499/574。重排后则从 535/574 变为 536/574。标签作为低权重排序信号。用 1,726 个别名显式筛选时全部首位命中，作为自然语言查询时默认混合排序首位命中 1,326 个。

盲评池覆盖 19 个概念、38 个中英文问题，每位评审需判断 178 个候选。两名评审分别按 0、1、2 评分，由第三人裁决分歧。以上开发结果采用 Codex 编写的判断，未计入人工相关性评分。
