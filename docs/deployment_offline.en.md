# Install TheraSkillAgent offline

[中文](deployment_offline.zh.md) · [Source and wheel installation](deployment.en.md) · [Resource settings](resource_installation.en.md)

The `0.6.0rc4.dev7` bundle targets **Ubuntu 22.04 x86_64**. It includes CPython 3.12.7, Linux shared libraries, application and dependency wheels, four built web apps, the bilingual knowledge and index ZIPs, a fictional bilingual case, model launchers and guides in both languages. The installer uses its own Python and `pip --no-index`. The host needs Bash, tar, unzip and sha256sum.

Provide model weights, a separate model environment, credentials and any simulation data you need. Installing the app, verifying resources and opening the workbench all work without a model connection.

## 1. Extract and install in a new directory

Keep the offline ZIP and its `.sha256` file together. The examples use separate directories for the extracted `BUNDLE` and the app installation at `THERASKILL_AGENT_ROOT`. The installer rechecks the internal files.

```bash
ARCHIVE=TheraSkillAgent-0.6.0rc4.dev7-ubuntu22.04-x86_64.zip
sha256sum -c "$ARCHIVE.sha256"
export BUNDLE="$HOME/TheraSkill-offline-dev7"
export THERASKILL_AGENT_ROOT="$HOME/TheraSkill-bilingual"
unzip -q "$ARCHIVE" -d "$BUNDLE"
cd "$BUNDLE"
sha256sum -c SHA256SUMS
bash ./install_offline.sh --target "$THERASKILL_AGENT_ROOT"
```

## 2. Install the resource pair and optional scenario

Continue in the extracted bundle using the installed CLI. In a new terminal, set the two directory variables again. The final command is for first activation in an empty workspace.

```bash
cd "$BUNDLE"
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

If a matching BGE-M3 service is unavailable, activate the model environment in another terminal. Run the following command with a complete local weight directory. Keep the process running. Match the revision and endpoint to the [prebuilt index](resource_installation.en.md).

```bash
cd "$HOME/TheraSkill-offline-dev7"
python scripts/TheraSkill/serve_local_bge.py --model-dir /path/to/bge-m3 --port 18193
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
