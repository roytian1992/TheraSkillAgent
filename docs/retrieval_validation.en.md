# Bilingual supervision retrieval validation

This audit verifies the software behavior of the new index, English tags, aliases, Skill-step selectors and hybrid retrieval. It does not substitute for expert relevance judgments or support clinical-effect claims. The challenge set is frozen and must be regenerated after changing the index, BGE-M3 revision, ranking code or reranker weights.

## Data and measures

The development split contains 75 concepts in Chinese and English. The disjoint challenge split contains 287 concepts, 574 positive queries and 64 negative queries. Positive queries specify a primary principle, acceptable related principles and contrast foils. Negative queries test clarification, no-match and outside-routine-scope gates.

Primary measures are Hit@1, Hit@5, MRR@10, nDCG@10, coverage, foil-first rate and negative empty-result rate. Denominators are recorded in each report. Query-level traces and a failure ledger are retained for both splits.

## How tags enter retrieval

Each principle has paired Chinese and English tags and an area. The lexicon resolves aliases. Of 362 principles, 208 have explicit Skill-step links. Tags contribute only a capped auxiliary score to natural-language retrieval. BGE-M3 encodes the principle, English search description and situation keys. BM25 supplies lexical evidence. Tags do not replace semantic retrieval.

An explicit tag field such as `tag` accepts canonical labels and unique aliases as filters. An alias in the main query contributes to ranking. `tags_all` intersects multiple tags. Area, Skill and Skill-step selectors further intersect the result. Direct selector wiring and natural-question relevance are reported separately.

## Current software audit

The isolated index contains 362 supervision principles, 1,842 situation keys, 647 indexed bilingual tag pairs and 1,726 aliases. The rebuilt index contains 2,690 vectors, consisting of 362 principle vectors and 2,328 auxiliary search-key vectors.

On the challenge split, local CPU BGE-M3 plus local M3 reranking reached Hit@1 536/574 (93.38%), Hit@5 558/574 (97.21%), MRR@10 0.949784 and 99.13% coverage. These labels were written by Codex for software development and are not human relevance annotations.

The unthresholded tag bonus changed Hit@1 from 501/574 to 499/574, paired bootstrap delta −0.003484 with 95% interval [−0.022648, 0.015679]. After reranking, tags changed 535/574 to 536/574, delta 0.001742 with interval [0, 0.005226]. Tags therefore remain low-weight auxiliary evidence. Canonical and alias selector accuracy is measured separately from natural-question quality.

On this index, all 1,726 registered aliases returned an intended principle first when used as explicit filters. Using the same aliases as free text with the default hybrid ranking yielded 1,326 first-place matches. The two checks measure selector mapping and unfiltered ranking separately.

## Human calibration entry point

`benchmarks/review_pool.py prepare` produced blank masked sheets for 19 concepts and 38 bilingual questions. Each assessor receives 178 candidate judgments. Two assessors enter grades 0, 1 or 2 independently. A third assessor adjudicates disagreements. No human metric is claimed until the sheets are completed.

## Check an installed workspace

[Install both resources and start BGE-M3](deployment.en.md). Run these commands from the Git checkout with `THERASKILL_AGENT_ROOT` set to an isolated workspace. Choose a fresh output directory to preserve prior results. For the optional reranker and full development audit, see `benchmarks/README.md` in the checkout.

```bash
INDEX="$THERASKILL_AGENT_ROOT/data/theraskill/indexes/tsa-supervision-bge-m3"
OUT="$THERASKILL_AGENT_ROOT/artifacts/retrieval-check"
mkdir -p "$OUT"
python scripts/TheraSkill/verify_supervision_retrieval.py --index "$INDEX" --report "$OUT/runtime.json"
python -m benchmarks.retrieval.integrity --index "$INDEX" --report "$OUT/integrity.json"
python -m benchmarks.tag_lookup --index "$INDEX" --report "$OUT/tag-aliases.json"
```
