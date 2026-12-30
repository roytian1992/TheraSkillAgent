# Deploy TheraSkillAgent

[中文](deployment.zh.md) · [Offline installation](deployment_offline.en.md) · [Resource installation](resource_installation.en.md) · [User guide](user_guide.en.md)

This guide covers `0.6.0rc4.dev7` on `release/bilingual-retrieval`. Keep your checkout, writable workspace and model weights in separate directories. The examples use Bash or zsh and `$HOME/TheraSkill-bilingual` for the workspace.

| Goal | Requirements |
|---|---|
| Open the workbench, inspect settings, import and verify resources | Application and built web assets |
| Browse by tag, topic, Skill or step | Install the supervision pair and activate its index. Models may be offline |
| Search using a question in Chinese or English | The active pair and a matching BGE-M3 service |
| Run support conversations, simulations or generate course feedback | A configured chat model and the knowledge or scenarios needed for the task |
| Rerank retrieved candidates | Optional local M3 reranker, disabled by default |

## 1. Install the application

Choose a source or wheel installation. For an offline Ubuntu 22.04 x86_64 server, use the [offline bundle](deployment_offline.en.md).

### Install from Git

Use Python 3.11 or 3.12, Node.js 22.x starting at 22.12, and npm. Build all four web apps from the repository root. Only Python is required at runtime.

```bash
git clone --single-branch --branch release/bilingual-retrieval \
  https://github.com/roytian1992/TheraSkillAgent.git TheraSkillAgent-bilingual
cd TheraSkillAgent-bilingual
git rev-parse HEAD
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build
```

For a source ZIP, enter the extracted repository and start at the virtual environment step. To produce a wheel, build the web apps first, then run `python -m pip install build` and `python -m build`. Packaging stops if an app or an entry page's scripts or styles are missing.

### Install from a wheel

Run these commands from the delivery directory. The wheel includes four web apps. The model launchers are in `scripts/TheraSkill/` and the resource pair is in `resources/`. If you received only the wheel, take these two directories from the matching source revision.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install ./theraskill_agent-0.6.0rc4.dev7-py3-none-any.whl
```

### Existing Python 3.9 virtual environment on macOS

Deactivate the old environment. Run `python3.12 -m venv .venv312`, `source .venv312/bin/activate` and `python --version`. Check the interpreter before installing packages. On macOS use `shasum -a 256` in place of `sha256sum`.

## 2. Initialize a workspace

Choose an empty directory for the first installation. In each new app terminal, activate the same virtual environment and export the same `THERASKILL_AGENT_ROOT`. You can also pass `--project /absolute/path` before a subcommand.

```bash
export THERASKILL_AGENT_ROOT="$HOME/TheraSkill-bilingual"
theraskill-agent project init "$THERASKILL_AGENT_ROOT"
theraskill-agent status --json
```

Check `version` and `project_root`. Initialization creates missing templates and preserves existing settings. The workspace holds your knowledge, indexes, state and local configuration. Check previous model settings when upgrading.

## 3. Install the bilingual knowledge and index

Run this from the directory containing `resources/`. The checksums, installation and integrity check work offline. The final command is for **first activation in an empty workspace**. For an existing active index, follow the [comparison and review procedure](knowledge_and_indexes.en.md).

```bash
(cd resources && sha256sum -c tsa-supervision-zh-en.zip.sha256 && sha256sum -c tsa-supervision-bge-m3.zip.sha256)
theraskill-agent knowledge install --archive resources/tsa-supervision-zh-en.zip
theraskill-agent knowledge install --archive resources/tsa-supervision-bge-m3.zip
theraskill-agent index verify --index tsa-supervision-bge-m3
theraskill-agent knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en
```

The expected index ID is `idx_77cd0068762c4be64bc5ee22`. It covers 362 supervision principles, 1,842 situation keys, 647 bilingual tag pairs and 2,690 vectors. Of the 62 candidate Skill cards, 60 have explicit links to principles. The workbench also supports importing the knowledge and index ZIPs separately, verifying them and selecting the index.

The optional practice archive contains one fictional case with Chinese and English views. Open **Simulation** again after the first installation. If multiple packs are installed, check whether a different scenario directory was explicitly selected.

```bash
(cd resources && sha256sum -c tsa-simulation-demo-v2.zip.sha256)
theraskill-agent simulation install --archive resources/tsa-simulation-demo-v2.zip
```

## 4. Connect the models

### Retrieval

The index contains precomputed vectors. Natural-language queries still need an encoder. The bundled settings use `http://127.0.0.1:18193/v1/embeddings` with BGE-M3, CLS pooling and normalized 1,024-dimensional vectors. The [resource guide](resource_installation.en.md) lists the weight digest, configuration and rebuild instructions for a different endpoint.

If a matching service is unavailable, prepare a complete local model directory in a **separate model environment**. In another terminal, run the following from the source or delivery directory. The tested environment used PyTorch 2.7.1, sentence-transformers 5.2.0, transformers 4.53.3, FastAPI 0.115.9 and Uvicorn 0.40.0. The launcher loads local weights on the CPU and runs in the foreground. Leave its terminal open.

```bash
python scripts/TheraSkill/serve_local_bge.py --model-dir /path/to/bge-m3 --port 18193
```

Return to the **application environment**. Expect `T33` from the English alias and `A1` from the intersection of two bilingual tags with a specific Skill step.

```bash
curl -fsS http://127.0.0.1:18193/health
theraskill-agent provider check --kind embedding --live
theraskill-agent index search --runtime --index tsa-supervision-bge-m3 \
  --query "pressure to fit in" --filters '{"tag":"pressure to fit in"}'
theraskill-agent index search --runtime --index tsa-supervision-bge-m3 \
  --query "我愿意试试，但不确定会不会有用" \
  --filters '{"tags_all":["willingness","试行"],"skill_step":"assent-outcome.1"}'
```

For optional reranking, run the reranker in a separate terminal and export `THERASKILL_SUPERVISION_RERANK_PORT=18194` before starting the app. See [ranking and context options](knowledge_and_indexes.en.md) and [retrieval validation](retrieval_validation.en.md).

### Chat model

Enter the OpenAI-compatible model ID, base URL and any required key in **Models & connections**. You can also override individual settings in `configs/theraskill/providers.local.yaml` inside your workspace. Keep credentials local and restrict the permissions on this file. The template targets `http://127.0.0.1:8002/v1`.

```yaml
llm:
  model: your-model-id
  base_url: http://127.0.0.1:8002/v1
  api_key: ""
  assistant_timeout_seconds: 60
```

`theraskill-agent provider list` inspects the configuration. `theraskill-agent provider check --kind llm --live` sends one real test request. In the workbench, testing checks the connection without writing settings. The combined test-and-save action requires both connections to pass. Each service card also has a separate test. A blank key keeps the current one for the same service. After changing scheme, host or port, enter a key if needed. Saving a blank field removes the previous key.

By default an assistant request waits for the shorter of the general timeout and 60 seconds. For slow reasoning services, set the assistant request timeout separately under **Models & connections**. `llm.assistant_timeout_seconds` accepts integer seconds from 1 to 3600. A task may involve several requests. Time a de-identified example before choosing a value.

## 5. Start and verify the workbench

```bash
theraskill-agent ui --host 127.0.0.1 --port 5176
```

Open the [workbench](http://127.0.0.1:5176/). One application process serves all web apps and business modules. For a remote host, run `ssh -N -L 5176:127.0.0.1:5176 user@server` on your local machine. Use Ctrl+C to stop a foreground process.

From a second terminal, check both endpoints. `/health` checks the application. `support_supervision.ready` should be `true` when the workspace has selected a compatible supervision index. Use the live checks in step 4 to confirm model connectivity.

```bash
curl -fsS http://127.0.0.1:5176/health
curl -fsS http://127.0.0.1:5176/api/resources/readiness
```

Search for `peer pressure` in the knowledge workspace. Inspect a match to see bilingual tags and linked steps. See [courses](learning.en.md) and [simulation](simulated_patients.en.md) for practice workflows.

## 6. Update and recover

Stop this application instance. Back up the workspace, including `configs/`, `data/`, `state/`, `skills/local/` and `artifacts/`. At the source root, check the branch and make sure the tree is clean before updating and rebuilding the web apps.

```bash
git branch --show-current
git status --short
git pull --ff-only origin release/bilingual-retrieval
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build
export THERASKILL_AGENT_ROOT="$HOME/TheraSkill-bilingual"
theraskill-agent status --json
theraskill-agent index verify --index tsa-supervision-bge-m3
```

Code updates and knowledge activation are separate operations. Verify an already installed resource in place. Validate a new revision in a separate workspace before following the [upgrade workflow](workflows.en.md). For recovery, restore a known application version with its matching workspace backup.

| Symptom | Resolution |
|---|---|
| Blank page or missing assets | Check all four web builds and the active interpreter, restart the app and refresh the page |
| Verification succeeds but retrieval fails | Check workspace, port, model name and revision. Build a new index from the knowledge ZIP after changing the embedding identity |
| Resource ID already exists | Inspect `theraskill-agent knowledge list`. Give changed contents a new ID |
| Chat request returns 401 or output is truncated | Check the model ID, URL, key and output limit. Adjust `llm.max_output_tokens` and provider-specific reasoning options when needed |
| Interrupted task | Open Tasks & history to inspect the failing step, evidence and resumable checkpoints. See [workflows](workflows.en.md) |
