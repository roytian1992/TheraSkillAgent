# Support, general knowledge and simulation resources

[中文](resource_installation.zh.md) · [Application setup](deployment.en.md) · [Guides](README.md)

| Goal | Resource | Action |
|---|---|---|
| Support conversations | V8 archive under `resources/` | Verify, unpack and set the resource directory |
| Search or edit general knowledge, or retrieve teaching references | A general JSONL file, knowledge ZIP or verified general index | Install or build, verify and activate in the workbench |
| Practise a simulated session | Authored dossier, generated draft or separate scenario ZIP | Create and review a case in the [simulation console](simulated_patients.en.md) or install a package |

## First-time setup for support conversations

The Git checkout includes `resources/support-v8-rc3.tar.gz` and its `.sha256` file. For a wheel or offline installation, copy both into the writable project's `resources/` directory. Run these commands from the project root after installing the app. On macOS use `shasum -a 256 -c` for verification. For an upgrade, use an empty directory and keep the previous snapshot available for rollback.

```bash
(cd resources && sha256sum -c support-v8-rc3.tar.gz.sha256)
mkdir -p data/theraskill
tar -xzkf resources/support-v8-rc3.tar.gz -C data/theraskill
export THERASKILL_V8_DIR="$PWD/data/theraskill/support-v8"
python -c 'from domains.theraskill.support_v8 import Library, resource_dir; lib = Library(resource_dir()); print(lib.identity, len(lib.docs), len(lib.cards), lib.matrix.shape)'
```

Expect `v8-b9931b6e1360388e 3199 62 (3261, 1024)`. This check runs offline. The resource contains 3,199 selected Chinese response examples, including edited replies, and 62 candidate Skill cards with applicability conditions and steps. Vectors are precomputed. Queries use BGE-M3 at `http://127.0.0.1:8081/v1/embeddings`. Response generation requires an LLM.

Run `theraskill-agent ui` in the same environment. The project default is `data/theraskill/support-v8/`. An explicit `THERASKILL_V8_DIR` takes priority. Restart after changing the resource. The home page checks the general knowledge **Index** and support resources independently. The general ZIP installer and **Build searchable version** apply to the workbench index only.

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
