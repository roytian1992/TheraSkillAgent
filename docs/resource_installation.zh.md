# 安装督导知识、索引与练习场景

[English](resource_installation.en.md) · [图文使用指南](user_guide.zh.md) · [部署与模型配置](deployment.zh.md) · [离线安装](deployment_offline.zh.md)

先按[部署指南](deployment.zh.md)安装应用并初始化工作区，或使用 [Ubuntu 离线包](deployment_offline.zh.md)。本页介绍如何将 `resources/` 中的文件装入工作区。网页与命令行任选一种。安装、验证和按标签浏览均可离线完成。

## 1. 打开工作台

已启动应用时直接打开[工作台](http://127.0.0.1:5176/)。源码或 wheel 用户可在应用目录激活 `.venv`，确认 `THERASKILL_AGENT_ROOT` 指向原工作区后运行以下命令。离线安装用户在安装目录运行 `./start_offline.sh`。

```bash
theraskill-agent status --json
theraskill-agent ui --host 127.0.0.1 --port 5176
```

在浏览器所在电脑上准备 ZIP 文件。通过 SSH 使用服务器时，端口转发见[启动和验收](deployment.zh.md#5-启动和验收)。使用命令行安装可直接跳到第 5 节。

![工作台首页的知识与索引入口](images/user-guide/workbench.png)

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

## 5. 命令行安装

在包含 `resources/` 的目录打开应用终端，激活 `.venv` 并使用原来的 `THERASKILL_AGENT_ROOT`。先核对两个文件。macOS 可将 `sha256sum` 换为 `shasum -a 256`。离线包用户请用[离线安装命令](deployment_offline.zh.md)。

```bash
(cd resources && sha256sum -c \
  tsa-supervision-zh-en.zip.sha256 tsa-supervision-bge-m3.zip.sha256)
```

全部显示 `OK` 后，依次执行下面的命令。每一步成功再继续。最后一行只用于首次启用。已有资源时用 `theraskill-agent knowledge list` 核对，已有活动索引时按[版本切换流程](knowledge_and_indexes.zh.md)操作。

```bash
theraskill-agent knowledge install --archive resources/tsa-supervision-zh-en.zip
theraskill-agent knowledge install --archive resources/tsa-supervision-bge-m3.zip
theraskill-agent index verify --index tsa-supervision-bge-m3
theraskill-agent knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en
```

按需安装虚构案例，用 `theraskill-agent simulation list` 核对。

```bash
(cd resources && sha256sum -c tsa-simulation-demo-v2.zip.sha256) &&
  theraskill-agent simulation install --archive resources/tsa-simulation-demo-v2.zip
```

## 6. 检查 BGE-M3 配置

配套索引已包含预计算向量。用自然语言提问时还需编码查询。工作区下的 `configs/theraskill/providers.local.yaml` 可覆盖 `providers.yaml`。以下是配套索引使用的向量配置。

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

本版使用 CLS 池化和 1,024 维归一化向量。`revision` 去掉 `cls-sha256-` 后应和 `pytorch_model.bin` 的 SHA-256 一致。按[连接模型](deployment.zh.md#4-连接模型)启动匹配的 BGE-M3，检查英文别名 `T33` 及中英文标签与 Skill 步骤交集 `A1`。

![模型与连接中的向量模型设置。截图地址仅为示例](images/user-guide/provider.png)

## 7. 使用自己的资源

更换向量服务地址或权重时，保留知识源，按[知识与索引](knowledge_and_indexes.zh.md)创建、验证并测试新索引。已有索引和手工编辑都应随工作区备份。

自有知识可从 JSONL 构建。自有场景可在[情景训练](simulated_patients.zh.md)中手动创建。制作 ZIP 用于跨工作区分发时，首个成员为 `package.json`，包含 `schema_version: theraskill_resource_package_v1`、唯一 `package_id`、类型 `kind`、带校验值的 `files` 清单和 `contract`。

| 类型 | 包中内容 |
|---|---|
| `knowledge` | `knowledge.jsonl`，每条记录含稳定标识及可检索内容 |
| `index` | 已验证的索引与 `manifest.json` |
| `simulation` | `scenarios/scenario_registry.jsonl` 与引用的档案。每行有唯一的 `scenario_id` |

在源码根目录可用自编示例练习打包。下面的 `CC0-1.0` 只适用于这两个示例，自有材料按其实际许可填写。

```bash
OUT="$(mktemp -d)"
theraskill-agent knowledge pack --source examples/knowledge/demo.jsonl \
  --output "$OUT/demo-knowledge.zip" --id demo-knowledge --kind knowledge --license CC0-1.0
theraskill-agent simulation pack --source examples/simulation/demo \
  --output "$OUT/demo-simulation.zip" --id demo-simulation --license CC0-1.0
printf '%s\n' "$OUT"
```
