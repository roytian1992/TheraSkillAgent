# TheraSkillAgent 安装指南

[English](resource_installation.en.md) · [图文使用指南](user_guide.zh.md) · [部署与模型配置](deployment.zh.md) · [离线安装](deployment_offline.zh.md)

本指南适用于 `0.6.0rc4.dev7`。先在本机打开工作台，装入知识与场景，验证浏览和检索，再按需要连接对话模型。示例使用一个全新的工作区。

## 1. 启动工作台

使用已构建的 wheel 时，在含有 `resources/` 和 wheel 的交付目录中执行以下命令。需要 Python 3.11 或 3.12。若使用 3.11，把首行的 `python3.12` 换成 `python3.11`。从 Git 安装时先按[源码部署](deployment.zh.md)构建网页。无网的 Ubuntu 22.04 x86_64 机器可使用[离线安装包](deployment_offline.zh.md)。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install ./theraskill_agent-0.6.0rc4.dev7-py3-none-any.whl
export THERASKILL_AGENT_ROOT="$HOME/TheraSkill-bilingual"
theraskill-agent project init "$THERASKILL_AGENT_ROOT"
theraskill-agent ui --host 127.0.0.1 --port 5176
```

保持终端打开，浏览器访问 [本机工作台](http://127.0.0.1:5176/)。如果应用在服务器上，在自己的电脑运行 `ssh -N -L 5176:127.0.0.1:5176 user@server` 后再打开同一地址。上传文件来自打开浏览器的电脑。

第一次进入时，“已保存配置”表示已读到模型名称和地址。点「测试连接」才会发送模型请求。可以先完成资源安装。

## 2. 在网页安装资源

从首页打开「知识与索引 → 添加知识」。在 `resources/` 中选择 ZIP 原文件，保留同名 `.sha256` 文件用于核对。每次选择一个包，看到“已安装”再继续。

![添加知识页的三种资源](images/user-guide/install.png)

1. **知识源**选 `tsa-supervision-zh-en.zip`，用于查看中文原则、英文描述及双语标签。
2. **配套索引**选 `tsa-supervision-bge-m3.zip`。向量已计算好，使用这组配套文件可以直接验证。
3. **模拟场景**可选 `tsa-simulation-demo-v2.zip`。重新打开「情景训练」选择小林，切换语言查看英文版。中英文展示同一份虚构案例。

> 同一工作区选择网页或命令行其中一种安装方式。若资源 ID 已存在，先到「管理版本」查看现有内容。

## 3. 验证并首次启用

点击「前往验证与启用」，在 `tsa-supervision-bge-m3` 这一行点「验证」。等任务显示“已完成”，再点「启用」。刷新后检查版本旁的使用标记和页面上方的 362 条可检索记录。

![启用后可见的索引名称和条目数](images/user-guide/active-index.png)

- 首次验证的索引标识为 `idx_77cd0068762c4be64bc5ee22`。
- 若已经有活动版本，先用「查找测试」核对候选，按[版本管理说明](knowledge_and_indexes.zh.md)完成效果比较与人工复核。
- 回到「查找知识」，把问题留空，只在标签框输入 `peer pressure`，点击「浏览条目」。应看到“同伴压力”和条目 `T33`。按条件浏览不依赖模型服务。

## 4. 确认可以使用的功能

在首页「使用准备」分别核对资源与服务。在「模型与连接」填入实际服务的模型名、Base URL 和所需密钥。对话模型与 BGE-M3 分开配置，图中端口仅为示例。

![首页分别列出索引、督导知识、场景与任务技能](images/user-guide/readiness.png)

| 操作 | 判断依据 |
|---|---|
| 按主题、标签、Skill 或步骤浏览 | 可打开原文和关联信息 |
| 提交一条自然语言问题 | BGE-M3 连接通过，返回候选或明确说明匹配不足 |
| 练习会谈 | 场景页能看见案例，对话模型能生成一次回应 |
| 确认技能依赖 | 「查看技能与依赖」列出当前安装的任务技能。62 张检索用 Skill 卡与任务技能分别计数 |

下次启动时先进入交付目录，重新激活 `.venv`、导出同一工作区变量并执行 `theraskill-agent ui --host 127.0.0.1 --port 5176`。保留工作区便可再次打开任务和会话。

## 5. 命令行安装与 BGE-M3 配置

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
# 可选的虚构练习案例
(cd resources && sha256sum -c tsa-simulation-demo-v2.zip.sha256)
theraskill-agent simulation install --archive resources/tsa-simulation-demo-v2.zip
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

## 6. 自有知识和模拟场景

按需运行对应命令。示例假设知识包的 ID 为 `my-knowledge-v1`，且工作台尚无活动索引。混合索引构建前先确认 BGE-M3 可用。选择 `--mode lexical` 可以只构建词法索引。

```bash
theraskill-agent knowledge install --archive ./my-knowledge.zip
theraskill-agent index plan --knowledge my-knowledge-v1 --mode hybrid
theraskill-agent index build --knowledge my-knowledge-v1 --id my-index --mode hybrid
theraskill-agent index verify --index my-index
theraskill-agent knowledge activate --index my-index --knowledge my-knowledge-v1
theraskill-agent simulation install --archive ./my-simulation.zip
```

首次安装场景包后重新打开情景训练页。手动创建模拟患者可以直接开始。「构建可检索版本」创建候选索引，替换已有活动索引前要完成效果对比和人工复核。可用 `knowledge list` 与 `simulation list` 分别检查安装结果。更多示例见[通用知识索引](knowledge_and_indexes.zh.md)。

## 7. 自定义资源包格式

通用知识、通用索引与模拟场景 ZIP 共用一种格式。压缩包第一项必须是 `package.json`，包含
`schema_version: theraskill_resource_package_v1`、唯一的 `package_id`、资源
`kind`、带 hash 的 `files` 清单和 `contract`。外壳统一，内容入口由资源类型决定。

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
