# Install TheraSkillAgent offline

This application ZIP targets another **Ubuntu 22.04 x86_64** server like the
build machine. Installation requires no internet access, preinstalled Python,
Conda, Node, or pip packages. It does not require root. The host needs `bash`,
`tar`, `unzip`, and Ubuntu 22.04's glibc.

The application ZIP contains the project wheel, built browser assets, a
relocatable Python 3.12 runtime, its Linux shared libraries (including
OpenMP/libgomp), and all Python dependency wheels. It excludes knowledge,
simulation scenarios, model weights, and vLLM servers. For support conversations, transfer the V8 resource from Git separately.

## Install the application

```bash
unzip TheraSkillAgent-app-offline-ubuntu22.04-x86_64-*.zip -d ~/theraskill-app
cd ~/theraskill-app
sha256sum -c SHA256SUMS
./install_offline.sh
```

The installer unpacks Python into `~/TheraSkillAgent/.runtime`, runs
`conda-unpack`, and installs the app and retrieval dependencies from the
wheelhouse using isolated `pip --no-index`. It ignores user Python packages,
never accesses the network or changes system Python, and does not install
knowledge or simulation data.

```bash
~/TheraSkillAgent/.runtime/bin/theraskill-agent --project ~/TheraSkillAgent status --json
~/TheraSkillAgent/start_offline.sh --host 0.0.0.0 --port 5176
```

Open `http://SERVER:5176/`. The start script is copied into the installed
project, so the extracted bundle directory is not needed after installation.
Use Ctrl-C to stop the foreground process. `/health` should report
`status: ok`; that alone does not verify models or resources. Restrict access
to port 5176 to a trusted network.

## Connect the existing vLLM services in the workbench

On first launch, open **Models & connections**. Enter the LLM and embedding
model IDs, base URLs and API keys independently, plus the embedding endpoint.
Use **Test current values** and save after both checks report `ok`, or use
**Test then save**. The workbench can start before models are configured;
generation and semantic indexing require the relevant services. Existing
vLLM processes are managed separately.

For command-line configuration, edit the installed local file instead:

```bash
cp ~/TheraSkillAgent/configs/theraskill/providers.local.example.yaml \
   ~/TheraSkillAgent/configs/theraskill/providers.local.yaml
chmod 600 ~/TheraSkillAgent/configs/theraskill/providers.local.yaml
vi ~/TheraSkillAgent/configs/theraskill/providers.local.yaml
```

Use the actual model IDs and OpenAI-compatible endpoints. LLM and embedding
may run on different services:

```yaml
active:
  llm: local_llm
  embedding: local_embedding
llm:
  model: your-llm-model
  base_url: http://127.0.0.1:8000/v1
  api_key: ""
embedding:
  model: bge-m3
  base_url: http://127.0.0.1:8081/v1
  endpoint: http://127.0.0.1:8081/v1/embeddings
  api_key: ""
```

```bash
~/TheraSkillAgent/.runtime/bin/theraskill-agent --project ~/TheraSkillAgent provider check --kind llm --live
~/TheraSkillAgent/.runtime/bin/theraskill-agent --project ~/TheraSkillAgent provider check --kind embedding --live
```

If vLLM requires authentication, the `api_key` values must match the
credentials used by those running services. Keys in project templates are
placeholders. Both checks must report `ok` to confirm the model connections.
The workbench uses one web/API port; vLLM keeps its own ports.

The illustrated guides are installed at
`~/TheraSkillAgent/docs/user_guide.en.md` and `user_guide.zh.md`, with their
images under the same `docs/images/user-guide/` tree.

## Support conversations and additional resources

Copy the repository's `resources/` directory to `~/TheraSkillAgent/resources/`. Stop the foreground app and run the following for a first installation.

```bash
cd ~/TheraSkillAgent
(cd resources && sha256sum -c support-v8-rc3.tar.gz.sha256)
mkdir -p data/theraskill
tar -xzkf resources/support-v8-rc3.tar.gz -C data/theraskill
export THERASKILL_V8_DIR="$PWD/data/theraskill/support-v8"
.runtime/bin/python -c 'from domains.theraskill.support_v8 import Library, resource_dir; print(Library(resource_dir()).identity)'
./start_offline.sh
```

Expect `v8-b9931b6e1360388e`. To use your own files in the workbench, build and activate a general knowledge index. You can author a case directly in the simulation console. See [resource setup](resource_installation.en.md) and [simulated patients](simulated_patients.en.md).
