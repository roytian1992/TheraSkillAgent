# Find supervision knowledge and manage indexes

[中文](knowledge_and_indexes.zh.md) · [Install resources](resource_installation.en.md) · [Illustrated guide](user_guide.en.md) · [All guides](README.md)

Start by [installing and activating the paired resources](resource_installation.en.md). The knowledge archive contains the editable principles. The index contains the lexical data and vectors. You can verify, activate and browse the supplied index immediately after installation.

## 1. Find a principle and its linked steps

Choose a version in **Knowledge & indexes → Find knowledge**. The supplied resources contain 362 Chinese principles with English search descriptions, 647 bilingual tag pairs and 1,842 situation keys. Links connect 208 principles to 82 steps across 60 Skill cards.

| Goal | Action | Check |
|---|---|---|
| Prepare a lesson by tag | Leave the question blank, enter `peer pressure` in the tag field and select **Browse records** | Open `T33` and check the passage and its Chinese tag 同伴压力. Browsing works offline |
| Find a particular step | Choose a Skill and then a step. Optionally add a topic and tags | Matches satisfy all selected conditions. Remove one condition at a time if the selection is empty |
| Search by question | Connect BGE-M3 and enter a description in Chinese or English | Expand the match details and review the passage, linked steps and usage limits |

Cite the title and body of a principle. Situations, tags and English descriptions help locate it. Before choosing an exercise, consider the person's preference, the conversation and the current step. For task skills in **Automated tasks**, see [workflows](workflows.en.md).

## 2. Check search results

Use the same `THERASKILL_AGENT_ROOT` as during installation. [Connect the matching BGE-M3 service](deployment.en.md#4-connect-the-models). The `--runtime` option follows the workbench search path. Expect `A1` in this example.

```bash
theraskill-agent index search --runtime --index tsa-supervision-bge-m3 \
  --query "I can try it but doubt it will help" \
  --filters '{"tags_all":["willingness","试行"],"skill_step":"assent-outcome.1"}'
```

- `tag` and `tags` accept canonical terms in either language and aliases with a unique match. Values within a field match any selected term. Use `tags_all` to require every term.
- `skill_step` combines the card ID with a one-based step number. Separate fields intersect. When browsing, choose the parent Skill first.
- Entering `pressure to fit in` in the tag field selects a controlled term. Entering it as a question ranks results by lexical, semantic and tag signals. These operations may give different results.

## 3. Edit and rebuild

Open a knowledge citation to see the passage and source. Edit the Chinese title or body in the knowledge workspace and save a draft. If its meaning changes, inspect the English description, tags and linked steps too. Existing citations and active search results retain the original version.

- **Draft edits** — Rebuild from the edited record in the workbench to include the saved changes. Check the job after a refresh. This builds a complete candidate index.
- **New embedding endpoint or weights** — Check the workspace settings. Use **Build searchable version** or the commands below to build from the installed source. The CLI reads the specified source directly. The workbench manages drafts separately.

```bash
theraskill-agent index plan --knowledge tsa-supervision-zh-en --mode hybrid
theraskill-agent index build --knowledge tsa-supervision-zh-en \
  --id supervision-local --mode hybrid --resume
theraskill-agent index verify --index supervision-local
```

`plan` estimates the work, `build` uses your configured BGE-M3 and `verify` checks files, fingerprints and counts. After an interruption, repeat the same build with `--resume`, keeping the input, model settings and ID unchanged. The example uses `supervision-local`. Choose a new ID for each completed build.

## 4. Change versions and roll back

Use **Manage versions → Try searching** to compare the candidate with the active version, or substitute the candidate ID for `--index` in section 2. Installation, building and verification preserve the current selection.

1. For first activation in an empty workspace, follow the [resource guide](resource_installation.en.md).
2. To replace an active index, run a [baseline comparison and human review](workflows.en.md) with the same cases and rubric in **Pre-release checks**. Once the candidate passes, activate it in the interface. The CLI requires the corresponding `--behavior-report`.
3. To restore the previous version, confirm it is still installed with `theraskill-agent knowledge list` and run `theraskill-agent knowledge rollback`.

Back up the whole workspace before upgrading. The workspace holds indexes, edits and the active selection under `data/theraskill/` and resource jobs under `state/resource-jobs/`. Track builds and verification in **Knowledge & indexes**.

## 5. Try your own JSONL

From the root of a Git checkout or extracted source ZIP, try a lexical index with the six authored records. This works without models and preserves the active index. Include stable IDs, searchable content, review status and retrieval permissions in your own records. See `schemas/knowledge.schema.json` in the source tree.

```bash
theraskill-agent index plan --knowledge examples/knowledge/demo.jsonl --mode lexical
theraskill-agent index build --knowledge examples/knowledge/demo.jsonl --id demo-v1 --mode lexical
theraskill-agent index verify --index demo-v1
theraskill-agent index search --index demo-v1 --query uncertainty
```

Use the generic lexical index to check input and keyword matches. Keep the paired hybrid BGE-M3 supervision index active for linked Skill suggestions. See [packaging examples](resource_installation.en.md#7-bring-your-own-resources) for distribution.

## 6. Optional local reranking

In a separate model environment, prepare PyTorch, Transformers, FastAPI, Uvicorn and local M3 reranker weights. Set `RERANK_MODEL_DIR` to the absolute path of the weights directory. Run from the source, delivery or extracted offline directory containing `scripts/`.

```bash
python scripts/TheraSkill/serve_m3_reranker.py \
  --model-dir "${RERANK_MODEL_DIR:?Set the reranker weights directory}" --port 18194
```

The app checks the SHA-256 of `model.safetensors`. The expected digest is `d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286`.

Export `THERASKILL_SUPERVISION_RERANK_PORT=18194` in the application terminal before starting the workbench. To restore the default ranking, run `unset THERASKILL_SUPERVISION_RERANK_PORT` and restart. Optional context filtering with `THERASKILL_SUPERVISION_CONTEXT=1` is disabled by default and may exclude relevant questions. Keep these settings constant when comparing versions.
