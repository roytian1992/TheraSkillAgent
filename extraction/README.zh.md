# TheraSkillAgent 知识抽取工具

本目录提供数据适配、抽取、投影和候选检查脚本。要在工作台使用配套的督导知识，请直接按[资源安装指南](../docs/resource_installation.zh.md)操作。网页中的「知识抽取」和「自动化任务」用法见[工作流说明](../docs/workflows.zh.md)。

## 准备脚本环境

在仓库根目录打开终端，使用 Python 3.11 或 3.12。下文的相对路径都以 `extraction/` 为起点。

```bash
cd extraction
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/list_surfaces.py
```

本地预览无需模型。要发起模型请求，请先阅读[输入与模型配置](docs/quickstart.zh.md)。

## 动态抽取（无需数据集专用适配器）

动态入口由自然语言目标和 JSON Schema 驱动。数据源只需要是 JSON 或
JSONL；抽取出的知识类型由 `ExtractionPlan` 定义，可以在小样本预览后再跑
全量。示例：

```bash
python scripts/run_dynamic_extraction.py \
  --source examples/input/cpsycoune_demo.json \
  --goal "抽取适合情景模拟的来访者状态变化" \
  --plan-output work/state_transition.plan.json \
  --dry-run
```

需要让配置的模型根据目标和样例自行提出字段时，使用
`--planner model --model-config "$MODEL_CONFIG"`。模型只负责提出可审核的计划，计划仍
会经过本地 schema 校验，且不会自动发布知识。

检查计划后，在同一终端使用已设置的 `MODEL_CONFIG` 执行。

```bash
python scripts/run_dynamic_extraction.py \
  --source examples/input/cpsycoune_demo.json \
  --plan work/state_transition.plan.json \
  --model-config "${MODEL_CONFIG:?请先指定本地模型配置文件}" \
  --output work/state_transition.units.jsonl \
  --manifest work/state_transition.manifest.json
```

动态结果标为 `candidate_only`，保留来源、证据、计划、提示词和模型信息。用于工作台前请完成候选去重、审核和验证。

使用自备数据时，把 `CPSYCOUNE_ROOT` 设为本机数据集根目录的绝对路径。以下示例只处理两条记录。

```bash
python scripts/CPsyCounE/run_cpsycoune_knowledge_extraction.py \
  --stage evaluation_dialogue_case \
  --source-root "${CPSYCOUNE_ROOT:?请先指定数据集目录}" \
  --model-config "${MODEL_CONFIG:?请先指定本地模型配置文件}" \
  --limit 2 \
  --output outputs/knowledge/units/CPsyCounE.evaluation_dialogue_case.demo.jsonl \
  --manifest outputs/knowledge/manifests/CPsyCounE.evaluation_dialogue_case.demo.manifest.json
```

CPsyCounD、ESConv、Simulation 各 runner 都支持 `--limit`、`--resume`、`--overwrite`、模型配置和输出路径。正式全量运行前先用 `--dry-run` 或少量样本检查 prompt token 预算。

## 目录

- `scripts/`：可执行抽取器、确定性数据投影器、候选构建器和批量去重工具。
- `scripts/dynamic_extraction/`：由目标和 schema 驱动的通用抽取计划、校验器和执行器。
- `prompts/`：按数据集和知识类型组织的提示词。
- `configs/`：抽取策略、规范化注册表和可替换模型配置。
- [数据与产出](docs/datasets_and_outputs.zh.md)：数据集、抽取方式、产出知识类型和来源边界。
- `examples/`：最小输入样例，不代表正式数据集。
- `outputs/`：运行时生成目录，默认为空，不纳入交付包。

## 重要边界

抽取出的内容先写为 `knowledge unit`，保留 `dataset`、`source_id`、证据层级、prompt/model 配置和质量状态；之后才进入去重、专家审核、release 和检索索引。启用索引是独立的操作。
