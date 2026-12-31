# Deploy TheraSkillAgent

[中文](deployment.zh.md) · [Offline installation](deployment_offline.en.md) · [Resource installation](resource_installation.en.md) · [User guide](user_guide.en.md)

The default GitHub branch is `main`. These examples use Bash and the default service ports. Choose separate locations for the code or package, the writable workspace and your model files.

| Goal | Requirements |
|---|---|
| Open the workbench, inspect settings, import and verify resources | Application and built web assets |
| Browse by tag, topic, Skill or step | Install the supervision pair and activate its index. Models may be offline |
| Search using a question in Chinese or English | The active pair and a matching BGE-M3 service |
| Run support conversations, simulations or generate course feedback | A configured chat model and the knowledge or scenarios needed for the task |
| Rerank retrieved candidates | Optional local M3 reranker, disabled by default |

## 1. Install the application

Choose a source or wheel installation. For an offline Ubuntu 22.04 x86_64 server, use the [offline bundle](deployment_offline.en.md).

### Install from Git or a source ZIP

We recommend Python 3.11 or 3.12, Node.js 22.x (22.12 or newer) and npm. Check `python3 --version` and substitute the appropriate Python command on your machine. Only the build needs Node.js.

For a new clone, open a terminal in any empty directory. The final `.` selects that directory. Git follows the repository default. Check for `main...origin/main` in the output.

```bash
git clone https://github.com/roytian1992/TheraSkillAgent.git .
git status --short --branch
```

For a source ZIP or existing checkout, start here in the directory containing `pyproject.toml` and `package-lock.json`. Install the app and build all four web interfaces.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build
```

### Install from a wheel

Run these commands in the delivery directory with one application wheel. The wheel includes the four web interfaces. If you received just the wheel, get `resources/` and `scripts/TheraSkill/` from the matching delivery or source for resource import and local model launchers.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ./theraskill_agent-*-py3-none-any.whl
```

## 2. Initialize a workspace

Continue in the same directory. You can set `THERASKILL_AGENT_ROOT` to any absolute path beforehand. Otherwise these examples create a sibling of the current directory with `-workspace` appended to its name. This requires write access to the parent. Use an empty folder for a fresh installation or select your existing workspace to keep your data.

```bash
export THERASKILL_AGENT_ROOT="${THERASKILL_AGENT_ROOT:-${PWD}-workspace}"
theraskill-agent project init "$THERASKILL_AGENT_ROOT"
theraskill-agent status --json
```

Check `version` and `project_root`. Initialization adds missing templates. The workspace stores knowledge, indexes, tasks and local settings. In a new terminal, activate `.venv` from the app directory and export the same workspace path. After moving or replacing the checkout, set the original path explicitly. For an individual command, use `theraskill-agent --project "$THERASKILL_AGENT_ROOT" status --json`.

## 3. Install knowledge, indexes and scenarios

Choose one route in the [resource guide](resource_installation.en.md).

- **[Command line](resource_installation.en.md#5-command-line-installation)** — Verify and install the knowledge and index from the directory containing `resources/`. Add the optional case for practice.
- **[Browser](resource_installation.en.md#2-install-the-resources-in-your-browser)** — Start the workbench as in step 5. Open **Knowledge & indexes → Add knowledge**. Upload one ZIP at a time, verify and activate. You can browse by tag before connecting a model.

Expect 362 principles after first activation. For a workspace with an active index, follow the [version-change procedure](knowledge_and_indexes.en.md).

## 4. Connect the models

### Retrieval

The index contains precomputed vectors. Natural-language queries still need an encoder. The bundled settings use `http://127.0.0.1:18193/v1/embeddings` with BGE-M3, CLS pooling and normalized 1,024-dimensional vectors. The [resource guide](resource_installation.en.md) lists the weight digest, configuration and rebuild instructions for a different endpoint.

If a matching service is unavailable, prepare a complete local model directory in a **separate model environment**. In another terminal, run the following from the source or delivery directory. The tested environment used PyTorch 2.7.1, sentence-transformers 5.2.0, transformers 4.53.3, FastAPI 0.115.9 and Uvicorn 0.40.0. Set `BGE_MODEL_DIR` to the absolute path of the local model directory. The launcher loads local weights on the CPU and runs in the foreground. Leave its terminal open.

```bash
python scripts/TheraSkill/serve_local_bge.py \
  --model-dir "${BGE_MODEL_DIR:?Set the local BGE-M3 weights directory}" --port 18193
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

For optional reranking, run the reranker in a separate terminal and export `THERASKILL_SUPERVISION_RERANK_PORT=18194` before starting the app. See [reranking and context filtering](knowledge_and_indexes.en.md#6-optional-local-reranking).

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

Stop the application and back up the entire workspace, including `configs/`, `data/`, `state/`, `skills/local/` and `artifacts/`. For Git installs, run `git status --short --branch` at the source root. Save local changes before continuing with a clean tree.

### Moving from a single-branch checkout

Run this once if the checkout does not track `origin/main`. The commands assume the remote is called `origin`. If an existing `main` lacks an upstream, run `git branch --set-upstream-to=origin/main main` after switching. The checkout directory can keep its name.

```bash
git remote set-branches --add origin main
git fetch origin
git switch main
git status --short --branch
```

### Routine updates

Check for `main...origin/main`, then fast-forward from the configured upstream. If Git reports a divergence, inspect your local commits before proceeding. Restore your custom `THERASKILL_AGENT_ROOT` first if you use one. The final line is for workspaces with the supplied index installed.

```bash
git pull --ff-only
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build
export THERASKILL_AGENT_ROOT="${THERASKILL_AGENT_ROOT:-${PWD}-workspace}"
theraskill-agent status --json
theraskill-agent index verify --index tsa-supervision-bge-m3
```

For a wheel or source ZIP, install the update in a separate directory and point it to the original workspace after making a backup. Confirm `project_root` before restarting.

Code updates and knowledge activation are separate operations. Verify an already installed resource in place. Validate a new revision in a separate workspace before following the [upgrade workflow](workflows.en.md). For recovery, restore a known application version with its matching workspace backup.

| Symptom | Resolution |
|---|---|
| Blank page or missing assets | Check all four web builds and the active interpreter, restart the app and refresh the page |
| Verification succeeds but retrieval fails | Check workspace, port, model name and revision. Build a new index from the knowledge ZIP after changing the embedding identity |
| Resource ID already exists | Inspect `theraskill-agent knowledge list`. Give changed contents a new ID |
| Chat request returns 401 or output is truncated | Check the model ID, URL, key and output limit. Adjust `llm.max_output_tokens` and provider-specific reasoning options when needed |
| Interrupted task | Open Tasks & history to inspect the failing step, evidence and resumable checkpoints. See [workflows](workflows.en.md) |
