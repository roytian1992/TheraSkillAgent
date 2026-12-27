# Support, general knowledge and simulation resources

[中文](resource_installation.zh.md) · [Application setup](deployment.en.md) · [Guides](README.md)

| Goal | Resource | Action |
|---|---|---|
| Workbench search, teaching evidence and support | Both supervision ZIPs | Verify, install and select |
| Search or edit general knowledge, or retrieve teaching references | A general JSONL file, knowledge ZIP or verified general index | Install or build, verify and activate in the workbench |
| Practise a simulated session | Authored dossier, generated draft or separate scenario ZIP | Create and review a case in the [simulation console](simulated_patients.en.md) or install a package |


## Bilingual supervision setup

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

## General knowledge and simulation packages

Run the commands for the resource you need. This example assumes a knowledge package with ID `my-knowledge-v1` and a fresh project with no active index. Check BGE-M3 before a hybrid build. Use `--mode lexical` for keyword retrieval without a model.

```bash
theraskill-agent knowledge install --archive ./my-knowledge.zip
theraskill-agent index plan --knowledge my-knowledge-v1 --mode hybrid
theraskill-agent index build --knowledge my-knowledge-v1 --id my-index --mode hybrid
theraskill-agent index verify --index my-index
theraskill-agent knowledge activate --index my-index --knowledge my-knowledge-v1
theraskill-agent simulation install --archive ./my-simulation.zip
```

Restart the workbench after the first simulation package installation. Authored cases can be created directly. **Build** creates a candidate general index. Replacing an active one requires a behavior comparison and human review. Use `knowledge list` and `simulation list` to check installed resources. See [general knowledge indexes](knowledge_and_indexes.en.md) for details.

## Package contracts for custom resources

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
