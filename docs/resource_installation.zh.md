# 支持对话、通用知识与模拟场景

[English](resource_installation.en.md) · [应用安装](deployment.zh.md) · [文档目录](README.md)

| 目标 | 使用的资源 | 操作 |
|---|---|---|
| 工作台、教学取证和支持对话 | 两个配套的双语督导 ZIP | 核对、安装、验证并选用 |
| 在工作台检索、编辑知识，或为课程检索材料 | 自备通用 JSONL、知识 ZIP 或已验证的通用索引 | 在「知识与索引」中安装或构建，校验后启用 |
| 练习模拟会谈 | 手写档案、在线生成的草稿或独立场景 ZIP | 在[情景控制台](simulated_patients.zh.md)创建并审核，或安装场景包 |


## 首次配置双语督导检索

在新工作区使用 `resources/` 下的两个 ZIP 和同名校验文件。安装知识源可以查看并修订正文。索引包已预计算好向量。新工作区的默认配置已匹配下列参数。已有工作区需核对 `$THERASKILL_AGENT_ROOT/configs/theraskill/providers.yaml` 和同目录的 `providers.local.yaml`，本机设置优先。应用查询时核对模型、版本与端点。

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

这个版本使用本地 BGE‑M3 的 1,024 维归一化向量和 CLS 池化。模型文件 `pytorch_model.bin` 的 SHA‑256 即上面 `revision` 去掉 `cls-sha256-` 前缀后的值。可在安装了 torch 和 sentence-transformers 的独立 Python 环境中启动随源码提供的 CPU 服务。权重需事先保存在本地。

```bash
python scripts/TheraSkill/serve_local_bge.py --model-dir /path/to/bge-m3 --port 18193
```

在应用环境的另一终端运行以下命令。macOS 可把 `sha256sum` 换为 `shasum -a 256`。

```bash
(cd resources && sha256sum -c tsa-supervision-zh-en.zip.sha256 && sha256sum -c tsa-supervision-bge-m3.zip.sha256)
theraskill-agent knowledge install --archive resources/tsa-supervision-zh-en.zip
theraskill-agent knowledge install --archive resources/tsa-supervision-bge-m3.zip
theraskill-agent index verify --index tsa-supervision-bge-m3
theraskill-agent knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en
theraskill-agent index search --index tsa-supervision-bge-m3 --runtime \
  --query "pressure to fit in" --filters '{"tag":"pressure to fit in"}'
```

返回 `T33` 时，标签别名已解析为“同伴压力 · peer pressure”。本版的索引标识为 `idx_77cd0068762c4be64bc5ee22`。在已有工作区先安装并核验，随后按项目已有的对比和复核流程切换。安装和验证本身不会替换当前选择。

使用其他端点时，按本机真实配置指定模型版本和地址，只安装知识源。启动编码服务后用下列命令重建，也可以在工作台点击“构建可搜索版本”。

```bash
theraskill-agent index plan --knowledge tsa-supervision-zh-en --mode hybrid
theraskill-agent index build --knowledge tsa-supervision-zh-en --id supervision-local --mode hybrid --resume
theraskill-agent index verify --index supervision-local
```

训练检索无需调用对话模型。使用对话或生成教学反馈前，仍需配置 LLM。可选重排、严格模式和标签用法见[知识与索引](knowledge_and_indexes.zh.md)。

## 通用知识和模拟场景

按需运行对应命令。示例假设知识包的 ID 为 `my-knowledge-v1`，且工作台尚无活动索引。混合索引构建前先确认 BGE-M3 可用。选择 `--mode lexical` 可以只构建词法索引。

```bash
theraskill-agent knowledge install --archive ./my-knowledge.zip
theraskill-agent index plan --knowledge my-knowledge-v1 --mode hybrid
theraskill-agent index build --knowledge my-knowledge-v1 --id my-index --mode hybrid
theraskill-agent index verify --index my-index
theraskill-agent knowledge activate --index my-index --knowledge my-knowledge-v1
theraskill-agent simulation install --archive ./my-simulation.zip
```

首次安装场景包后重启工作台。手动创建模拟患者可以直接开始。通用知识的 Build 操作创建候选索引，替换已有活动索引前要完成效果对比和人工复核。可用 `knowledge list` 与 `simulation list` 分别检查安装结果。更多示例见[通用知识索引](knowledge_and_indexes.zh.md)。

## 自定义资源包格式

通用知识、通用索引与模拟场景 ZIP 共用一种格式。压缩包第一项必须是 `package.json`，包含
`schema_version: theraskill_resource_package_v1`、唯一的 `package_id`、资源
`kind`、带 hash 的 `files` 清单和 `contract`。外壳统一，内容入口严格分开：

| 类型 | 必须包含 | 记录要求 | 安装命令 |
| --- | --- | --- | --- |
| `knowledge` | `knowledge.jsonl` | 每行一个 JSON 对象，包含稳定的 `release_unit_id`（或在构建索引时提供字段映射）和可检索内容 | `theraskill-agent knowledge install` |
| `index` | 已校验的索引目录和 `manifest.json` | 由 TheraSkillAgent 索引构建器生成 | `theraskill-agent knowledge install` |
| `simulation` | `scenarios/scenario_registry.jsonl`，以及 JSON/JSONL/YAML/Markdown/文本素材 | 注册表每行是对象，必须有非空 `scenario_id`；病例和患者素材与注册表一起打包 | `theraskill-agent simulation install` |

使用 CLI 分别制作自定义包：

```bash
theraskill-agent knowledge pack --source ./my-knowledge.jsonl \
  --output ./my-knowledge.zip --id my-knowledge-v1 --kind knowledge --license CC-BY-4.0
theraskill-agent simulation pack --source ./my-simulation \
  --output ./my-simulation.zip --id my-simulation-v1 --license CC-BY-4.0
```

`my-simulation` 必须包含 `scenarios/scenario_registry.jsonl`。安装器会先检查
清单、每个文件的大小与 SHA-256、注册表 JSON 和每条记录的 `scenario_id`，通过
后才原子移动到独立的资源目录。模拟场景包不会触发知识索引构建；资源版本不
可覆盖，修改后使用新的 ID。
