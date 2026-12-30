# TheraSkillAgent
> **0.6.0rc4.dev4** · [使用文档](docs/README.md) · [双语督导原则与 Skill 卡](resources/README.md)

TheraSkillAgent 是一个面向**心理咨询与心理治疗训练、研究和知识工程**的本地 Agent 工作台。

它把心理治疗知识、咨询对话处理、模拟来访者、咨询技能练习、专家审阅和课程评估连接成一条可复用的工作流。研究者可以从对话或其他授权材料中整理和抽取知识，教师可以创建课程和模拟患者，学习者可以进行会谈练习并获得结构化反馈，开发者可以通过 Skill、知识索引和可配置模型扩展整个平台。

TheraSkillAgent 不是一个只会生成回复的聊天界面。它关注的是心理治疗训练中的**过程、证据、交互和复盘**：模型需要在合适的阶段提问、澄清、调用工具、等待确认，并把输入、知识来源、技能版本和评估结果保存下来。

界面从「助手」开始。用户可以先用自然语言说明问题、对话材料或教学目标，再由助手判断应该直接回答、检索知识、调用 Skill，还是进入可恢复的任务工作区；课程、知识和情景页面用于需要更细控制的后续工作。

[图文使用指南](docs/user_guide.zh.md) · [安装](docs/deployment.zh.md) · [离线安装](docs/deployment_offline.zh.md) · [English](README.md)

复杂设计和评审任务分阶段生成、核验与修复。患者和对话评估可查看后台进度、失败恢复；课程批次展示计划和覆盖。详见[证据检查与任务恢复](docs/workflows.zh.md)。

## 它解决什么问题

心理咨询训练通常需要同时处理四类工作：

1. **理解对话**：把语音转录或格式不统一的咨询对话整理成可分析的轮次、说话人和证据片段。
2. **组织治疗知识**：从授权的对话、教材、研究资料或结构化数据中抽取干预原则、过程规则、治疗师技能和案例证据，并建立可检索索引。
3. **练习和反馈**：用可编辑、可复用的模拟来访者练习共情、开放式提问、认知重构、风险识别等技能，再对过程和回应进行评估。
4. **持续改进课程**：把场景、知识、Skill、评估案例和教师反馈放在同一个版本化流程中，支持复盘和迭代。

项目把这四类工作放在同一个 Agent 运行时里，减少从数据处理到训练应用之间的手工交接。

## 核心工作流

```mermaid
flowchart LR
  A[咨询对话、教材或研究材料] --> B[规范化与质量检查]
  B --> C[交互确定目标和 Schema]
  C --> D[抽取治疗知识与证据]
  D --> E[重复度、质量和专家审阅]
  E --> F[构建知识索引]
  F --> G[模拟会谈、回应审阅与课程训练]
  G --> H[评估、复盘和版本迭代]
  H --> E
```

每一步都可以由界面、CLI 或 Skill 触发。需要用户决定 Schema、确认试抽结果、批准候选或处理冲突时，任务会暂停并保存检查点，之后可以继续执行。

## 主要能力

| 工作区 | 输入 | 输出 |
| --- | --- | --- |
| **对话分析** | TXT、Markdown、JSON、CSV、SRT、VTT、粘贴文本 | 规范化轮次、说话人映射、风险线索、质量审阅和可追溯分析包 |
| **知识抽取** | 对话文件、目录、JSONL 或其他可注册数据适配器 | 抽取目标、可编辑 Schema、样例结果、证据引用、候选知识包和治理任务 |
| **知识与索引** | 通过审核的 JSONL 知识 | 词法或 hybrid 索引、清单、检索结果、版本激活和回滚记录 |
| **模拟患者** | 训练主题、患者档案、近期经历、训练目标 | 可版本化的模拟患者、渐进披露规则、可复用情景和练习会话 |
| **技能与任务** | 自然语言目标、Skill、工具和知识范围 | 带澄清、工具轨迹、审批、检查点、重试和恢复的持久任务 |
| **专家审阅** | 治疗师回应、对话、知识候选或 Skill 草稿 | 结构化评估、证据引用、质量意见、重复度检查和发布门禁 |
| **课程与评估** | 课程目标、场景集合、学习者练习和教师反馈 | 批量场景、练习记录、复盘、行为评估、回归案例和学习进展 |

## 从备课到练习与反馈

在「课程与学习进展」中，可以先和课程 Agent 讨论教学目标，再从双语课程起点调整目标、知识卡与短练习，最后分配已审核的模拟案例。学员先练一段回应，再进入完整会谈，保存反思，并查看对应自己原话的反馈。课程 Agent 的交互边界和确认流程见[课程 Agent 设计](docs/learning.zh.md)。

平台配置的 LLM 按目标逐项评阅，结合课程量规和适用的检索知识，校验对话及知识引文；未观察到的行为不强行打分。教师判断独立保留，进展同时记录提示条件、案例难度和量规版本。详见[课程与学习指南](docs/learning.zh.md)。

## 为什么需要 Agent 和 Skill

心理治疗训练不是一次性生成文本：

- 不同任务需要不同知识范围，例如风险识别、治疗回应审阅和模拟患者生成不能共用同一组检索结果。
- 对话分析经常需要先确认说话人、语言、文本修正策略和输出 Schema。
- 知识抽取需要试抽、人工确认和治理；不能把一次模型输出直接当作正式知识。
- 模拟患者需要维护背景、近期事件、隐藏顾虑、披露层级和病例版本。
- 评估任务需要保留原始输入、工具调用、引用、模型配置和评分依据，方便复盘。

Skill 描述任务目标、输入输出、工具、知识范围和检查要求；Agent 负责选择和执行 Skill，并在需要时与用户交互。当前内置 Skill 包括：

- **对话与文本**：`transcript-normalizer`、`transcript-evaluator`、`transcript-quality-reviewer`
- **知识工程**：`dynamic-knowledge-extraction`、`knowledge-index-manager`
- **模拟训练**：`simulated-patient-builder`、`synthetic-dialogue-builder`
- **治疗回应与支持**：`therapy-response-reviewer`、`emotional-support`、`cognitive-reframing-support`、`rebt-belief-work-support`、`risk-triage`
- **运行管理**：`theraskill-agent-operator`

## Skill、Task、Workspace 和 Runtime 的关系

这四个词描述的是不同层次，不能互相替代：

| 层次 | 作用 | 你什么时候会接触它 |
| --- | --- | --- |
| **Skill** | 一套可复用的方法，规定目标、输入输出、工具、知识范围和检查要求 | 安装、检查或改进一种能力，例如对话规范化、知识抽取或模拟患者构建 |
| **Task** | 一次具体、可恢复的执行实例，记录输入、规划、工具调用、人工确认、检查点和结果 | 开始一次抽取、评估、技能执行或批量生成，并在“任务与历史”查看进度 |
| **Workspace** | 面向人的业务入口，把业务目标和结果组织成可操作的页面 | 在对话分析、知识抽取、模拟训练、专家审阅等页面中工作 |
| **Runtime** | 执行基础设施，负责选择 Skill、调用工具、保存状态、等待交互、恢复和审计 | 通常由系统自动使用；需要观察或控制执行时进入“Agent 任务流” |

因此，界面里的“Agent 任务流”不是另一套业务流程，也不是普通聊天记录。它是运行层的可视化入口：你可以从目标创建一个 Task，让 Agent 选择或执行 Skill，在需要决定时提供输入，并查看完整的执行时间线。业务工作区负责表达“要完成什么”，Skill 负责描述“如何完成”，Task 负责记录“这一次完成得怎样”。

## 模拟患者和情景训练

模拟患者不是一段固定人设，而是一个可编辑、可复用的病例版本。档案可以包含：

- 基本背景与当前困扰；
- 生活背景和近期经历；
- 患者目标、训练目标和隐藏顾虑；
- 表达习惯、沟通风格和披露偏好；
- 事件时间、影响、稳定 ID 和披露层级。

训练时，患者模型只接收当前允许披露的事实。教师可以从界面构建或修改患者、复制为新场景、保存新版本，并把场景分配到课程中。详见[模拟患者使用说明](docs/simulated_patients.zh.md)。

## 界面和运行方式

启动后，统一工作台提供以下入口：

- **工作台**：进入专业工作区和运行状态；
- **任务与历史**：优先查看正在执行和需要处理的技能、抽取、专家及情景批次任务，支持历史筛选、结果重开和归档；关联的抽取步骤归到同一工作流下面；
- **模型与连接**：分别配置、测试和保存 LLM 与 embedding；
- **对话分析、知识抽取、知识与索引**：完成数据、知识和检索流程；
- **情景控制台、专家工作台、支持助手**：进行模拟训练、回应审阅和文本支持任务。

所有模块由一个本地应用进程管理，浏览器默认访问 `http://127.0.0.1:5176/`。不需要为每个业务模块单独启动一组服务。

### 支持助手与证据

工作台、教学反馈与支持对话可以共用一份已校验的双语督导索引。检索返回中文原则及其英文描述和双语标签。联合模式还可根据原则和当前步骤建议合适的 Skill。

支持对话先检查风险和当事人的意愿。要求倾听、拒绝练习或结束交谈时，暂停普通检索。编辑保存为草稿，只有重新构建、核验并选用后，检索才会读到修订内容。

## 快速开始

以下命令面向首次安装。使用 Python 3.11 或 3.12 和 Node.js 22.12+，从仓库根目录构建四个网页。macOS 可用 `shasum -a 256` 替代 `sha256sum`。已有 Python 3.9 环境时，参见[macOS 环境设置](docs/deployment.zh.md#macos-上已有-python-39-虚拟环境)。

[源码与 wheel 部署](docs/deployment.zh.md) · [Ubuntu 22.04 离线包](docs/deployment_offline.zh.md) · [资源安装与重建](docs/resource_installation.zh.md)

```bash
git clone --single-branch --branch release/bilingual-retrieval \
  https://github.com/roytian1992/TheraSkillAgent.git TheraSkillAgent-bilingual
cd TheraSkillAgent-bilingual
git rev-parse HEAD
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build

export THERASKILL_AGENT_ROOT="$HOME/TheraSkill-bilingual"
theraskill-agent project init "$THERASKILL_AGENT_ROOT"
theraskill-agent status --json

(cd resources && sha256sum -c tsa-supervision-zh-en.zip.sha256 && sha256sum -c tsa-supervision-bge-m3.zip.sha256)
theraskill-agent knowledge install --archive resources/tsa-supervision-zh-en.zip
theraskill-agent knowledge install --archive resources/tsa-supervision-bge-m3.zip
theraskill-agent index verify --index tsa-supervision-bge-m3
theraskill-agent knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en

theraskill-agent ui --host 127.0.0.1 --port 5176
```

打开 [工作台](http://127.0.0.1:5176/)。以上命令可在没有模型的情况下安装并启用资源。实际查询需要在另一终端[启动匹配的 BGE-M3 服务](docs/deployment.zh.md#4-连接模型)，再在工作台检索 `peer pressure`。使用对话功能前，在「模型与连接」配置对话模型。

每次重新打开终端时，请激活虚拟环境并导出相同的 `THERASKILL_AGENT_ROOT`。已有活动索引的工作区请按[版本管理说明](docs/knowledge_and_indexes.zh.md)切换。

## 模型配置

对话和向量检索分别配置。配套索引使用下方的本地 BGE-M3 参数。其他端点可按[资源安装说明](docs/resource_installation.zh.md)从同一知识源重建索引。

```yaml
active:
  llm: local_llm
  embedding: local_embedding

llm:
  model: 你的LLM模型名
  base_url: https://你的LLM服务/v1
  api_key: ""

embedding:
  model: bge-m3
  revision: cls-sha256-b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38
  base_url: http://127.0.0.1:18193/v1
  endpoint: http://127.0.0.1:18193/v1/embeddings
  encoding_format: base64
  workers: 1
  batch_size: 32
```

本机配置放在工作区的 `$THERASKILL_AGENT_ROOT/configs/theraskill/providers.local.yaml`。对话模型使用 OpenAI 兼容接口，本地 BGE-M3 服务返回 1024 维向量。

也可以使用 CLI 检查配置：

```bash
theraskill-agent provider list
theraskill-agent provider check --kind llm --live
theraskill-agent provider check --kind embedding --live
```

## 知识资源和索引

仓库内的 `examples/knowledge/demo.jsonl` 是一个小型格式示例，可以在没有模型的情况下建立词法索引：

```bash
theraskill-agent index plan --knowledge examples/knowledge/demo.jsonl --mode lexical
theraskill-agent index build --knowledge examples/knowledge/demo.jsonl --id demo-v1 --mode lexical
theraskill-agent index verify --index demo-v1
theraskill-agent index search --index demo-v1 --query uncertainty
```

[双语督导知识包与索引](resources/README.md)含 362 条候选原则、1,842 个场景入口、647 对中英文标签和预计算的 BGE-M3 向量。应用提供 62 张候选 Skill 卡。训练材料仍待专家复核。

在[知识与索引](docs/knowledge_and_indexes.zh.md)页面可查看标签命中原因和关联步骤。也可在[情景控制台](docs/simulated_patients.zh.md)直接编写模拟病例。

## 开发和验证

```bash
python -m pip install -e '.[dev,retrieval]'
npm ci
npm run build
python scripts/release_source.py --check-git
python -m pytest -q -o addopts='' \
  tests/test_standalone_kernel.py tests/test_theraskill*.py \
  --ignore=tests/test_theraskill_agent_regression.py
```

代码、提示词、Skill、索引构建器和界面源码都在本仓库中。模型权重、原始患者资料、机构数据和自有知识集按项目部署单独提供。

## 项目边界

TheraSkillAgent 面向心理咨询与心理治疗的研究、教学、训练和内容工程。真实临床使用需要机构流程、数据授权和专业人员参与；仓库不包含真实患者资料，也不把合成场景当作临床诊断或治疗结论。

软件采用 MIT License。数据集、研究材料、模型和心理健康内容的授权条款分别由其来源决定。
