# 支持对话、通用知识与模拟场景

[English](resource_installation.en.md) · [应用安装](deployment.zh.md) · [文档目录](README.md)

| 目标 | 使用的资源 | 操作 |
|---|---|---|
| 支持对话 | 仓库 `resources/` 下的 V8 压缩包 | 校验、解压、指定资源路径 |
| 在工作台检索、编辑知识，或为课程检索材料 | 自备通用 JSONL、知识 ZIP 或已验证的通用索引 | 在「知识与索引」中安装或构建，校验后启用 |
| 练习模拟会谈 | 手写档案、在线生成的草稿或独立场景 ZIP | 在[情景控制台](simulated_patients.zh.md)创建并审核，或安装场景包 |

## 首次配置支持对话

Git 版本包含 `resources/support-v8-rc3.tar.gz` 和同名 `.sha256` 文件。单独安装 wheel 或离线程序时，将这两个文件复制到应用项目的 `resources/`，从可写项目根目录执行以下命令。macOS 可将校验命令换成 `shasum -a 256 -c`。如已安装其他快照，请解压到新目录，保留原目录用于回退。

```bash
(cd resources && sha256sum -c support-v8-rc3.tar.gz.sha256)
mkdir -p data/theraskill
tar -xzkf resources/support-v8-rc3.tar.gz -C data/theraskill
export THERASKILL_V8_DIR="$PWD/data/theraskill/support-v8"
python -c 'from domains.theraskill.support_v8 import Library, resource_dir; lib = Library(resource_dir()); print(lib.identity, len(lib.docs), len(lib.cards), lib.matrix.shape)'
```

正确输出为 `v8-b9931b6e1360388e 3199 62 (3261, 1024)`。此检查只读取本地文件。支持对话的 3,199 条是经筛选和部分改写的中文回应示例。62 张候选 Skill 卡单独提供适用条件与操作步骤。资源包含预计算向量，实际查询需要 `http://127.0.0.1:8081/v1/embeddings` 上的 BGE-M3，生成回应另需 LLM。

在同一环境运行 `theraskill-agent ui`。默认读取项目 `data/theraskill/support-v8/`，显式设置的 `THERASKILL_V8_DIR` 优先。更换资源后重启服务。首页的“Index”指通用知识索引，和支持对话资源各自检查。V8 无需执行“构建可搜索版本”，也不应上传到通用 ZIP 安装入口。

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
