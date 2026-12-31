# 检索督导知识与管理索引

[English](knowledge_and_indexes.en.md) · [安装资源](resource_installation.zh.md) · [图文使用指南](user_guide.zh.md) · [全部文档](README.md)

第一次使用请先[安装并启用配套知识和索引](resource_installation.zh.md)。知识包保存可修订的原则，索引包保存检索所需的词法数据和向量。配套包安装后可以直接验证、启用和浏览。

## 1. 查找原则和关联步骤

在「知识与索引 → 查找知识」选择要查看的版本。配套资源含 362 条中文原则、英文检索描述、647 对中英文标签和 1,842 个情境入口。208 条原则关联 60 张 Skill 卡中的 82 个步骤。

| 目的 | 操作 | 如何核对 |
|---|---|---|
| 按标签备课 | 问题留空，在标签框输入 `peer pressure`，点击「浏览条目」 | 打开 `T33`，核对“同伴压力”及其原文。无需启动模型 |
| 查找特定步骤 | 先选择 Skill，再选择步骤。可同时限定主题和标签 | 结果满足全部条件。若为空，逐一移除限制 |
| 用问题查找 | 输入一段中英文描述，确认 BGE-M3 已连接 | 展开命中依据，核对原文、关联步骤和使用边界 |

正文和标题可用作知识引文。场景、标签、英文描述帮助定位原则。选择练习时，还需核对当事人的意愿、对话语境及当前步骤。自动化任务中的任务技能另见[工作流说明](workflows.zh.md)。

## 2. 检查检索结果

在应用终端使用安装时的 `THERASKILL_AGENT_ROOT`。先按[部署说明](deployment.zh.md#4-连接模型)连接与索引匹配的 BGE-M3。`--runtime` 走工作台使用的检索路径。这个例子预期命中 `A1`。

```bash
theraskill-agent index search --runtime --index tsa-supervision-bge-m3 \
  --query "我愿意试试，但不确定会不会有用" \
  --filters '{"tags_all":["willingness","试行"],"skill_step":"assent-outcome.1"}'
```

- `tag` 和 `tags` 接受中英文规范标签及可唯一解析的别名。多个值命中任一项即可。`tags_all` 要求全部命中。
- `skill_step` 使用卡片 ID 和从 1 开始的步骤号。不同字段取交集。按条件浏览时，需要先选择所属 Skill。
- 在标签框输入 `pressure to fit in` 会选中规范标签。将相同文字放入问题框时，系统会结合词面匹配、语义和标签信号排序。两种操作的结果可能不同。

## 3. 修订与重建

从回复中的知识引用打开详情，查看原文和来源。在知识工作区修订中文标题或正文并保存草稿。当含义发生变化时，同时检查英文描述、标签与步骤关联。保存草稿后，历史引用和当前检索仍保留原版本。

- **已有编辑草稿**　从知识工作区用当前修改生成候选索引。刷新页面后可跟进构建进度。此次操作会重建整份候选索引。
- **更换向量服务或权重**　核对工作区中的模型配置。可用「构建可检索版本」或下面的命令，从已安装的原始知识包构建。CLI 直接读取指定知识源，页面草稿另行处理。

```bash
theraskill-agent index plan --knowledge tsa-supervision-zh-en --mode hybrid
theraskill-agent index build --knowledge tsa-supervision-zh-en \
  --id supervision-local --mode hybrid --resume
theraskill-agent index verify --index supervision-local
```

`plan` 估计工作量，`build` 使用当前配置的 BGE-M3，`verify` 检查文件、指纹与数量。若任务中断，保留相同输入、模型设置和 ID，用同一条带 `--resume` 的构建命令继续。`supervision-local` 是示例 ID，已有完整版本时请换用新 ID。

## 4. 切换与回滚

在「管理版本」用「查找测试」对比候选和当前版本，也可以将第 2 节命令的 `--index` 换成候选 ID。安装、构建和验证均保留原有选择。

1. 空工作区首次启用时按[资源安装指南](resource_installation.zh.md)操作。
2. 替换已有活动索引时，在「发布前效果检查」用相同案例和量规完成[基线比较与人工复核](workflows.zh.md)。通过后在界面启用候选。命令行操作需提供对应的 `--behavior-report`。
3. 若需恢复，先用 `theraskill-agent knowledge list` 确认上一个版本仍在，再执行 `theraskill-agent knowledge rollback`。

升级前备份完整工作区。索引、知识修订和当前选择保存在工作区的 `data/theraskill/` 中，后台作业在 `state/resource-jobs/`。在「知识与索引」跟进构建和验证进度。

## 5. 使用自己的 JSONL

在 Git 或源码 ZIP 根目录，可用六条自编记录试建词法索引。以下命令无需连接模型，保留当前活动版本。自有材料应包含稳定标识、可检索内容、审核状态与检索许可。参见源码中的 `schemas/knowledge.schema.json`。

```bash
theraskill-agent index plan --knowledge examples/knowledge/demo.jsonl --mode lexical
theraskill-agent index build --knowledge examples/knowledge/demo.jsonl --id demo-v1 --mode lexical
theraskill-agent index verify --index demo-v1
theraskill-agent index search --index demo-v1 --query uncertainty
```

通用词法索引适合检查输入与关键词匹配。需要督导 Skill 联动时，保持配套的 BGE-M3 混合索引处于活动状态。分发知识或模拟场景见[自有资源打包](resource_installation.zh.md#7-使用自己的资源)。

## 6. 可选的本地重排

在独立的模型环境准备 PyTorch、Transformers、FastAPI、Uvicorn 和本地 M3 重排权重。将 `RERANK_MODEL_DIR` 设为权重目录的绝对路径。在含 `scripts/` 的源码、交付或离线解压目录执行以下命令。

```bash
python scripts/TheraSkill/serve_m3_reranker.py \
  --model-dir "${RERANK_MODEL_DIR:?请先设置本机重排权重目录}" --port 18194
```

应用核对 `model.safetensors` 的 SHA-256。配套权重摘要为 `d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286`。

在应用终端导出 `THERASKILL_SUPERVISION_RERANK_PORT=18194` 后启动工作台。恢复默认排序时，先执行 `unset THERASKILL_SUPERVISION_RERANK_PORT`，再重启应用。可选的情境判断 `THERASKILL_SUPERVISION_CONTEXT=1` 默认关闭，可能过滤掉相关问题。比较不同版本时，请保持这些设置一致。
