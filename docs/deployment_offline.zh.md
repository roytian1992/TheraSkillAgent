# 离线安装 TheraSkillAgent

[English](deployment_offline.en.md) · [源码和 wheel 安装](deployment.zh.md) · [资源配置](resource_installation.zh.md)

适用系统为 **Ubuntu 22.04 x86_64**。离线包内含 CPython 3.12.7、Linux 共享库、应用及依赖 wheel、四个已构建的网页、双语督导知识、索引和一个虚构训练场景、模型启动脚本和中英文文档。安装程序使用包内的 Python 和 `pip --no-index`。目标机需要 Bash、tar、unzip 和 sha256sum。

模型权重、模型服务的 Python 环境、API 密钥和自有模拟场景需另行准备。仅安装应用、校验资源、打开网页无需连接模型。

## 1. 解压并安装到新目录

将一份离线 ZIP 和同名 `.sha256` 文件放在同一目录，在该目录打开 Bash。默认解压到与压缩包同名的新目录。若要指定位置，可提前把 `BUNDLE` 设为尚不存在的绝对路径。已解压的用户可直接进入包含 `install_offline.sh` 的目录，跳过下面这段解压命令。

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

确认校验成功且当前目录里有 `SHA256SUMS`。安装目录用于保存应用和数据，应与解压目录分开。可提前将 `THERASKILL_AGENT_ROOT` 设为自选的空目录绝对路径。默认目录与解压目录同级，名称加 `-workspace`。记下安装器输出的 `Project`，供下次启动使用。

```bash
export THERASKILL_AGENT_ROOT="${THERASKILL_AGENT_ROOT:-${PWD}-workspace}"
sha256sum -c SHA256SUMS &&
  bash ./install_offline.sh --target "$THERASKILL_AGENT_ROOT"
```

## 2. 安装知识、索引与可选练习场景

在解压目录继续操作。以下命令使用已安装的应用。新开终端时，先回到解压目录，将 `THERASKILL_AGENT_ROOT` 设为安装器输出的 `Project` 路径。最后一行用于首次启用。

```bash
CLI="$THERASKILL_AGENT_ROOT/.runtime/bin/theraskill-agent"
"$CLI" --project "$THERASKILL_AGENT_ROOT" status --json
"$CLI" --project "$THERASKILL_AGENT_ROOT" knowledge install --archive resources/tsa-supervision-zh-en.zip
"$CLI" --project "$THERASKILL_AGENT_ROOT" knowledge install --archive resources/tsa-supervision-bge-m3.zip
"$CLI" --project "$THERASKILL_AGENT_ROOT" index verify --index tsa-supervision-bge-m3
"$CLI" --project "$THERASKILL_AGENT_ROOT" knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en
```

预期索引标识为 `idx_77cd0068762c4be64bc5ee22`。也可在网页「知识与索引」下分别导入两个 ZIP、校验并启用。安装操作本身保留原有选择。已有活动索引的工作区适用[切换与复核流程](knowledge_and_indexes.zh.md)。

练习场景可选。安装后，重新打开「情景训练」即可看到小林的案例。

```bash
"$CLI" --project "$THERASKILL_AGENT_ROOT" simulation install --archive resources/tsa-simulation-demo-v2.zip
```

## 3. 连接 BGE-M3 和对话模型

若尚未运行匹配的 BGE-M3，在解压目录打开另一终端，激活独立模型环境，把 `BGE_MODEL_DIR` 设为完整本地权重目录的绝对路径。请保持该进程运行。模型版本和端点必须与[配套索引](resource_installation.zh.md)一致。

```bash
python scripts/TheraSkill/serve_local_bge.py \
  --model-dir "${BGE_MODEL_DIR:?请先设置本机 BGE-M3 权重目录}" --port 18193
```

在第 2 步的应用终端验证检索，预期返回 `T33`。本次测试只调用本地向量服务。

```bash
"$CLI" --project "$THERASKILL_AGENT_ROOT" provider check --kind embedding --live
"$CLI" --project "$THERASKILL_AGENT_ROOT" index search --runtime --index tsa-supervision-bge-m3 \
  --query "pressure to fit in" --filters '{"tag":"pressure to fit in"}'
```

## 4. 启动与维护

```bash
"$THERASKILL_AGENT_ROOT/start_offline.sh" --host 127.0.0.1 --port 5176
```

打开 [工作台](http://127.0.0.1:5176/)。远程服务器可使用 SSH 端口转发。要使用对话任务，在「模型与连接」中填写内网服务的模型名、Base URL 和必要的密钥。配置写入安装目录内的 `configs/theraskill/providers.local.yaml`。应用状态与资源就绪检查见[部署验收](deployment.zh.md)。

后续启动只需在安装目录运行 `./start_offline.sh`，并保持所需模型服务可用。使用 Ctrl+C 停止应用。备份工作区中的配置、数据、状态和本地技能，保留原始 ZIP 与校验值。升级时可把新版安装到新目录验证，再切换使用。请保留解压目录中的 `scripts/TheraSkill/` 和 `resources/`，供重启模型或重新安装资源使用。
