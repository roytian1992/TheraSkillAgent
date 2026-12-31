# Install TheraSkillAgent offline

[中文](deployment_offline.zh.md) · [Source and wheel installation](deployment.en.md) · [Resource settings](resource_installation.en.md)

The offline bundle targets **Ubuntu 22.04 x86_64**. It includes CPython 3.12.7, Linux shared libraries, application and dependency wheels, four built web apps, the bilingual knowledge and index ZIPs, a fictional bilingual case, model launchers and guides in both languages. The installer uses its own Python and `pip --no-index`. The host needs Bash, tar, unzip and sha256sum.

Provide model weights, a separate model environment, credentials and any simulation data you need. Installing the app, verifying resources and opening the workbench all work without a model connection.

## 1. Extract and install in a new directory

Open Bash in a directory with one offline ZIP and its matching `.sha256` file. The example extracts into a new directory named after the ZIP. To choose a different location, set `BUNDLE` to an absolute path that does not exist yet. If you have already extracted the archive, go to the directory containing `install_offline.sh` and skip the first block.

```bash
archives=("$PWD"/TheraSkillAgent-*-ubuntu22.04-x86_64.zip)
if [[ ${#archives[@]} == 1 && -f "${archives[0]}" ]]; then
  ARCHIVE="${archives[0]}"
  BUNDLE="${BUNDLE:-${ARCHIVE%.zip}}"
  sha256sum -c "$ARCHIVE.sha256" &&
    mkdir -- "$BUNDLE" &&
    unzip -q "$ARCHIVE" -d "$BUNDLE" &&
    cd "$BUNDLE"
else
  echo "Expected exactly one offline ZIP in this directory" >&2
fi
```

Check that verification succeeded and the current directory contains `SHA256SUMS`. Keep the installation and its data separate from the extracted bundle. You may set `THERASKILL_AGENT_ROOT` to an empty directory using its absolute path. The default is a sibling of the extracted folder with `-workspace` appended to its name. Record the `Project` path printed by the installer.

```bash
export THERASKILL_AGENT_ROOT="${THERASKILL_AGENT_ROOT:-${PWD}-workspace}"
sha256sum -c SHA256SUMS &&
  bash ./install_offline.sh --target "$THERASKILL_AGENT_ROOT"
```

## 2. Install knowledge, the index and an optional case

Continue in the extracted directory. In a new terminal, return to this directory and set `THERASKILL_AGENT_ROOT` to the `Project` path printed by the installer. The last command is for first activation.

```bash
CLI="$THERASKILL_AGENT_ROOT/.runtime/bin/theraskill-agent"
"$CLI" --project "$THERASKILL_AGENT_ROOT" status --json
"$CLI" --project "$THERASKILL_AGENT_ROOT" knowledge install --archive resources/tsa-supervision-zh-en.zip
"$CLI" --project "$THERASKILL_AGENT_ROOT" knowledge install --archive resources/tsa-supervision-bge-m3.zip
"$CLI" --project "$THERASKILL_AGENT_ROOT" index verify --index tsa-supervision-bge-m3
"$CLI" --project "$THERASKILL_AGENT_ROOT" knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en
```

The expected index ID is `idx_77cd0068762c4be64bc5ee22`. You can also import both ZIPs in the knowledge workspace, verify the index and select it there. Importing preserves the current selection. Use the [comparison and review workflow](knowledge_and_indexes.en.md) to replace an active index.

For a practice scenario, install the optional ZIP. Open **Simulation** again to see Lin’s case.

```bash
"$CLI" --project "$THERASKILL_AGENT_ROOT" simulation install --archive resources/tsa-simulation-demo-v2.zip
```

## 3. Connect BGE-M3 and the chat model

If a matching BGE-M3 service is unavailable, open a second terminal in the extracted directory. Activate the model environment and set `BGE_MODEL_DIR` to the absolute path of the complete local weight directory. Keep the process running. Match the revision and endpoint to the [prebuilt index](resource_installation.en.md).

```bash
python scripts/TheraSkill/serve_local_bge.py \
  --model-dir "${BGE_MODEL_DIR:?Set the local BGE-M3 weights directory}" --port 18193
```

Return to the app terminal from step 2. The following check calls the local embedding service and should retrieve `T33`.

```bash
"$CLI" --project "$THERASKILL_AGENT_ROOT" provider check --kind embedding --live
"$CLI" --project "$THERASKILL_AGENT_ROOT" index search --runtime --index tsa-supervision-bge-m3 \
  --query "pressure to fit in" --filters '{"tag":"pressure to fit in"}'
```

## 4. Start and maintain the installation

```bash
"$THERASKILL_AGENT_ROOT/start_offline.sh" --host 127.0.0.1 --port 5176
```

Open the [workbench](http://127.0.0.1:5176/). Use SSH port forwarding for a remote host. For chat tasks, enter the model ID, base URL and any required credentials for your internal service in **Models & connections**. Settings are saved in `configs/theraskill/providers.local.yaml` under the installation directory. See the [deployment guide](deployment.en.md) for application health and resource checks.

For later sessions, run `./start_offline.sh` from the installation directory and keep the necessary model services available. Press Ctrl+C to stop the app. Back up configuration, data, state, local skills, original ZIPs and checksums. Install updates in a new directory for validation before switching. Keep `scripts/TheraSkill/` and `resources/` from the extracted bundle for future model launches and resource installs.
