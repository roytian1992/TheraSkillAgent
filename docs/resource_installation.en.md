# TheraSkillAgent installation guide

[中文](resource_installation.zh.md) · [Illustrated user guide](user_guide.en.md) · [Deployment and models](deployment.en.md) · [Offline installation](deployment_offline.en.md)

For `0.6.0rc4.dev7`. Start the workbench in a new workspace, install the resources and test browsing. Connect the models when you need semantic search or generated responses.

## 1. Start the workbench

For the prebuilt wheel, open a terminal in the delivery directory containing the wheel and `resources/`. Use Python 3.11 or 3.12. With Python 3.11, replace `python3.12` in the first command. For a Git checkout, follow the [source build](deployment.en.md). An [offline installer](deployment_offline.en.md) is available for Ubuntu 22.04 x86_64.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install ./theraskill_agent-0.6.0rc4.dev7-py3-none-any.whl
export THERASKILL_AGENT_ROOT="$HOME/TheraSkill-bilingual"
theraskill-agent project init "$THERASKILL_AGENT_ROOT"
theraskill-agent ui --host 127.0.0.1 --port 5176
```

Keep that terminal open and visit the [local workbench](http://127.0.0.1:5176/). For a remote host, run `ssh -N -L 5176:127.0.0.1:5176 user@server` on your own computer first. The browser file picker reads files from the computer running the browser.

“Saved” means the application has read a model name and address. **Test connection** sends a live request. You can install the resources before connecting a model.

## 2. Install the resources in your browser

From the home page choose **Knowledge & indexes → Add knowledge**. Choose the original ZIPs from `resources/`. Keep the matching `.sha256` files for integrity checks. Wait for each card to show “Installed” before continuing.

![Three package types on the Add knowledge tab](images/user-guide/en/install.png)

1. **Knowledge source** uses `tsa-supervision-zh-en.zip` for the Chinese principles, English descriptions and bilingual tags.
2. **Matching index** uses `tsa-supervision-bge-m3.zip` with precomputed vectors. Verify this pair directly.
3. **Simulation** optionally uses `tsa-simulation-demo-v2.zip`. Reopen Simulation to select Lin. Both languages describe the same fictional case.

> Choose the browser or command line for a given workspace. If an ID is already installed, check Manage versions before proceeding.

## 3. Verify and activate for the first time

Choose **Verify and activate**. On the `tsa-supervision-bge-m3` row, click **Verify**. Once the task has succeeded, click **Activate**. Reload and check that the row is marked “Active” and that the page lists 362 searchable records.

![Active index and record count](images/user-guide/en/active-index.png)

- The supplied index ID is `idx_77cd0068762c4be64bc5ee22`.
- With an existing active index, use **Try searching** first and follow the [comparison and human review procedure](knowledge_and_indexes.en.md) for a replacement.
- In **Find knowledge**, leave the question empty. Enter `peer pressure` in the tag field and click **Browse records**. Look for “同伴压力” and entry `T33`. Metadata browsing works without a model service.

## 4. Verify your setup

Check each item under **Getting ready**. Enter the actual names, base URLs and any required keys under **Models & connections**. The chat model and BGE-M3 are configured separately. Ports shown in screenshots are examples.

![Separate checks for resources, models and task skills](images/user-guide/en/readiness.png)

| Action | What to check |
|---|---|
| Browse by tag, topic, Skill or step | Open a passage and inspect its links |
| Search by question | BGE-M3 responds and returns candidates or explains an insufficient match |
| Practice a session | A case is available and your chat model generates a response |
| Check skill requirements | View the installed task skills. The 62 Skill cards used for retrieval are counted separately |

Next time, activate `.venv` in the delivery directory, export the same workspace variable and run `theraskill-agent ui --host 127.0.0.1 --port 5176`. Reusing the workspace keeps previous sessions and jobs available.

## 5. Command-line installation and BGE-M3 configuration

Use both ZIPs in `resources/` and their SHA‑256 sidecars in a new workspace. The knowledge ZIP provides editable source content. The matching index already contains the vectors. New workspaces already use the settings below. For an existing workspace, check `$THERASKILL_AGENT_ROOT/configs/theraskill/providers.yaml` and the adjacent `providers.local.yaml`. Local overrides take precedence. Queries check model, revision and endpoint.

```yaml
embedding:
  model: bge-m3
  revision: cls-sha256-b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38
  base_url: http://127.0.0.1:18193/v1
  endpoint: http://127.0.0.1:18193/v1/embeddings
  encoding_format: base64
  workers: 1
  batch_size: 32
```

The paired encoder uses normalized 1,024-dimensional BGE-M3 vectors and CLS pooling. The revision suffix is the SHA‑256 of `pytorch_model.bin`. Store the weights locally. The CPU service below uses a separate Python environment with torch and sentence-transformers.

```bash
python scripts/TheraSkill/serve_local_bge.py --model-dir /path/to/bge-m3 --port 18193
```

In a separate terminal with the application environment, run the following. On macOS use `shasum -a 256` in place of `sha256sum`.

```bash
(cd resources && sha256sum -c tsa-supervision-zh-en.zip.sha256 && sha256sum -c tsa-supervision-bge-m3.zip.sha256)
theraskill-agent knowledge install --archive resources/tsa-supervision-zh-en.zip
theraskill-agent knowledge install --archive resources/tsa-supervision-bge-m3.zip
theraskill-agent index verify --index tsa-supervision-bge-m3
theraskill-agent knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en
# Optional fictional training case
(cd resources && sha256sum -c tsa-simulation-demo-v2.zip.sha256)
theraskill-agent simulation install --archive resources/tsa-simulation-demo-v2.zip
theraskill-agent index search --index tsa-supervision-bge-m3 --runtime \
  --query "pressure to fit in" --filters '{"tag":"pressure to fit in"}'
```

Expect entry `T33` after the label resolves to 同伴压力 · peer pressure. The paired index ID is `idx_77cd0068762c4be64bc5ee22`. In an existing project, install and verify the candidate first. Switching an active version follows the project's comparison and review procedure.

For a different endpoint, configure its real revision and address, install the knowledge ZIP and build a fresh index from it using the workbench or these commands.

```bash
theraskill-agent index plan --knowledge tsa-supervision-zh-en --mode hybrid
theraskill-agent index build --knowledge tsa-supervision-zh-en --id supervision-local --mode hybrid --resume
theraskill-agent index verify --index supervision-local
```

Search runs without the chat model. Dialogue and generation of formative feedback require an LLM. See [knowledge and indexes](knowledge_and_indexes.en.md) for reranking, strict mode and tags.

## 6. Your own knowledge and simulation packages

Run the commands for the resource you need. This example assumes a knowledge package with ID `my-knowledge-v1` and a fresh project with no active index. Check BGE-M3 before a hybrid build. Use `--mode lexical` for keyword retrieval without a model.

```bash
theraskill-agent knowledge install --archive ./my-knowledge.zip
theraskill-agent index plan --knowledge my-knowledge-v1 --mode hybrid
theraskill-agent index build --knowledge my-knowledge-v1 --id my-index --mode hybrid
theraskill-agent index verify --index my-index
theraskill-agent knowledge activate --index my-index --knowledge my-knowledge-v1
theraskill-agent simulation install --archive ./my-simulation.zip
```

Reopen Simulation after installing the first pack. Authored cases can be created directly. Building from source creates a candidate general index. Replacing an active one requires a behavior comparison and human review. Use `knowledge list` and `simulation list` to check installed resources. See [general knowledge indexes](knowledge_and_indexes.en.md) for details.

## 7. Custom package format

For general knowledge, index and simulation ZIPs, the first archive member is `package.json`, with
`schema_version: theraskill_resource_package_v1`, a unique `package_id`, a `kind`, a
checksummed `files` inventory and a `contract`. The payloads remain independent:

| Kind | Required payload | Record rule | Install command |
| --- | --- | --- | --- |
| `knowledge` | `knowledge.jsonl` | One JSON object per line with a stable `release_unit_id` (or a mapping supplied to the index builder) and searchable content | `theraskill-agent knowledge install` |
| `index` | A verified index directory and `manifest.json` | Produced by the TheraSkillAgent index builder | `theraskill-agent knowledge install` |
| `simulation` | `scenarios/scenario_registry.jsonl` plus JSON/JSONL/YAML/Markdown/text assets | Each registry line is an object with a nonempty `scenario_id`; referenced case and patient assets stay in the same package | `theraskill-agent simulation install` |

Create independent custom packages with the CLI:

```bash
theraskill-agent knowledge pack --source ./my-knowledge.jsonl \
  --output ./my-knowledge.zip --id my-knowledge-v1 --kind knowledge --license CC-BY-4.0
theraskill-agent simulation pack --source ./my-simulation \
  --output ./my-simulation.zip --id my-simulation-v1 --license CC-BY-4.0
```

`my-simulation` must contain `scenarios/scenario_registry.jsonl`. The installer
checks the manifest, every file size and SHA-256, the registry JSON and its
`scenario_id` values before atomically moving the package into its own resource
directory. It never builds a knowledge index from a simulation package. Resource
versions are immutable; publish a new ID for a revision.
