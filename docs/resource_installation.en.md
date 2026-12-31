# Install supervision knowledge, indexes and practice cases

[中文](resource_installation.zh.md) · [Illustrated user guide](user_guide.en.md) · [Deployment and models](deployment.en.md) · [Offline installation](deployment_offline.en.md)

First [install the app and initialize a workspace](deployment.en.md) or use the [Ubuntu offline bundle](deployment_offline.en.md). This guide installs the files from `resources/` using either the browser or the command line. Installation, verification and browsing by tag work offline.

## 1. Open the workbench

If the app is already running, open the [workbench](http://127.0.0.1:5176/). For source and wheel installations, activate `.venv` in the application directory and check that `THERASKILL_AGENT_ROOT` points to your workspace before running the commands below. For an offline installation, run `./start_offline.sh` in the installed directory.

```bash
theraskill-agent status --json
theraskill-agent ui --host 127.0.0.1 --port 5176
```

Browser uploads use files on the computer running the browser. For a remote host, see [port forwarding](deployment.en.md#5-start-and-verify-the-workbench). For command-line installation, skip to section 5.

![Knowledge and indexes on the home page](images/user-guide/en/workbench.png)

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

## 5. Command-line installation

In the directory containing `resources/`, activate `.venv` and use the same `THERASKILL_AGENT_ROOT`. Check the two files first. On macOS you can replace `sha256sum` with `shasum -a 256`. For an offline bundle use the [offline commands](deployment_offline.en.md).

```bash
(cd resources && sha256sum -c \
  tsa-supervision-zh-en.zip.sha256 tsa-supervision-bge-m3.zip.sha256)
```

After both files show `OK`, run the following commands one at a time. Stop on any error. Use the last line only for first activation. Check existing packages with `theraskill-agent knowledge list`. To replace an active index, follow the [version-change procedure](knowledge_and_indexes.en.md).

```bash
theraskill-agent knowledge install --archive resources/tsa-supervision-zh-en.zip
theraskill-agent knowledge install --archive resources/tsa-supervision-bge-m3.zip
theraskill-agent index verify --index tsa-supervision-bge-m3
theraskill-agent knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en
```

Optionally install the fictional case and check it with `theraskill-agent simulation list`.

```bash
(cd resources && sha256sum -c tsa-simulation-demo-v2.zip.sha256) &&
  theraskill-agent simulation install --archive resources/tsa-simulation-demo-v2.zip
```

## 6. Check BGE-M3 settings

The index contains precomputed vectors. Free-text search still encodes each query. The workspace file `configs/theraskill/providers.local.yaml` overrides `providers.yaml`. The supplied index uses these embedding settings.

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

The index uses CLS pooling and normalized 1,024-dimensional vectors. The `revision` after `cls-sha256-` should match the SHA-256 of `pytorch_model.bin`. [Connect the matching service](deployment.en.md#4-connect-the-models) and test the English alias for `T33` and the bilingual tags and Skill step for `A1`.

![Embedding settings in Models and connections. Addresses are examples](images/user-guide/en/provider.png)

## 7. Bring your own resources

When changing the embedding endpoint or weights, keep the knowledge source and [build, verify and test a new index](knowledge_and_indexes.en.md). Include installed indexes and edits in your workspace backup.

You can build from your own JSONL or [create a practice scenario](simulated_patients.en.md) manually. For distribution across workspaces, the first ZIP member is `package.json` with `schema_version: theraskill_resource_package_v1`, a unique `package_id`, the `kind`, a checksummed `files` inventory and a `contract`.

| Kind | Package contents |
|---|---|
| `knowledge` | `knowledge.jsonl` with stable record IDs and searchable content |
| `index` | A verified index and `manifest.json` |
| `simulation` | `scenarios/scenario_registry.jsonl` and referenced cases. Each entry has a unique `scenario_id` |

From a source checkout, try packaging the authored examples below. The `CC0-1.0` license here applies to these examples. Use the actual license of your own materials.

```bash
OUT="$(mktemp -d)"
theraskill-agent knowledge pack --source examples/knowledge/demo.jsonl \
  --output "$OUT/demo-knowledge.zip" --id demo-knowledge --kind knowledge --license CC0-1.0
theraskill-agent simulation pack --source examples/simulation/demo \
  --output "$OUT/demo-simulation.zip" --id demo-simulation --license CC0-1.0
printf '%s\n' "$OUT"
```
