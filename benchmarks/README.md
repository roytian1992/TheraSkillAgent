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

[Configure the workspace](../docs/deployment.en.md) and install both ZIPs. Keep the encoder and reranker running in **two separate terminals** in the model environment. Use a third terminal in the checkout for the application commands.

按[中文部署说明](../docs/deployment.zh.md)安装两个 ZIP。编码服务和重排服务分别在两个模型终端前台运行，第三个终端从仓库根目录使用应用环境执行校验。为每次运行选择新的输出目录。

~~~bash
# Model terminal 1
python scripts/TheraSkill/serve_local_bge.py --model-dir /path/to/models/bge-m3 --port 18193
~~~

~~~bash
# Model terminal 2
python scripts/TheraSkill/serve_m3_reranker.py --model-dir /path/to/models/bge-m3-reranker --port 18194
~~~

~~~bash
# Application terminal
export THERASKILL_AGENT_ROOT="$HOME/TheraSkill-bilingual"
export THERASKILL_SUPERVISION_RERANK_PORT=18194
INDEX="$THERASKILL_AGENT_ROOT/data/theraskill/indexes/tsa-supervision-bge-m3"
OUT="$THERASKILL_AGENT_ROOT/artifacts/retrieval-v1"
mkdir -p "$OUT"
python -m benchmarks.retrieval.integrity --index "$INDEX" --report "$OUT/integrity-live.json"
python -m benchmarks.tag_lookup --index "$INDEX" --report "$OUT/tag-aliases-live.json"
python -m benchmarks.retrieval.run --index "$INDEX" --split development --output "$OUT/development-v1" --cache "$OUT/cache-v1" --rerank-port 18194
python -m benchmarks.retrieval.run --index "$INDEX" --split challenge --lock benchmarks/frozen/frozen-v1.json --output "$OUT/challenge-v1" --cache "$OUT/cache-v1" --rerank-port 18194
~~~

The challenge set must remain locked. Create a new frozen version whenever fixtures, ranking code, index content, embedding revision or reranker weights change. Never interpret a challenge score after silently changing its denominator.

## Interpreting the current development audit / 当前开发审计

The current isolated run uses 574 challenge positives, 64 negatives and 287 paired concepts. With local CPU BGE-M3 and local M3 reranking, reranked retrieval reached Hit@1 536/574 (93.38%), Hit@5 558/574 (97.21%), MRR@10 0.949784 and coverage 99.13%. The numbers are software-audit results from Codex-authored labels. They are not human relevance judgments.

The full ranker's unthresholded tag bonus changed Hit@1 from 501/574 to 499/574, with a paired bootstrap delta of −0.003484 and 95% interval [−0.022648, 0.015679]. After reranking, tags changed 535/574 to 536/574, delta 0.001742 and interval [0, 0.005226]. Tags remain low-weight auxiliary signals. Explicit canonical and alias selectors are tested separately and should not be conflated with natural-language quality.

The masked pool currently has 38 bilingual questions, 19 concepts and 178 candidate judgments per assessor. Its forms are blank. Human assessment is required before it can support a publication claim.
