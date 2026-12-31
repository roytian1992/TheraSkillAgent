# TheraSkillAgent
> [快速开始](#快速开始) · [使用文档](docs/README.md) · [双语督导原则与 Skill 卡](resources/README.md) · [版本记录](CHANGELOG.md)

TheraSkillAgent 是面向心理咨询训练的本地工作台。学员可以练习会谈，教师可以设计课程、查看原话和复核反馈。团队可以把去标识化的材料整理成可检索的督导知识。

[图文使用指南](docs/user_guide.zh.md) · [安装应用](docs/deployment.zh.md) · [安装知识与场景](docs/resource_installation.zh.md) · [离线安装](docs/deployment_offline.zh.md) · [English](README.md)

![工作台与八个专业工作区](docs/images/user-guide/workbench.png)

[装好资源](docs/resource_installation.zh.md)后，可从「情景训练」打开小林的虚构案例，或在「知识与索引」按 `同伴压力` 浏览材料。向助手发送去标识化的片段后，可以检查它选择了哪项任务、检索了哪些候选依据，再打开原文判断是否适用。

## 它解决什么问题

心理咨询训练通常涉及以下四类工作。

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

## 八个工作区

| 首页入口 | 从哪里开始 | 能得到什么 |
| --- | --- | --- |
| **情景训练** | 选择虚构案例或编辑模拟来访者档案 | 可恢复的练习会谈、逐轮记录和带原话的复盘 |
| **课程与学习进展** | 设置目标、选择案例，按学员标签分配 | 教学卡、微练习、反思、教师评价和进展记录 |
| **对话分析** | 粘贴文本或导入 TXT、Markdown、JSON、CSV、SRT、VTT 文件 | 说话人映射、原话与规范化文本、分析资料包 |
| **专家工作台** | 打开会谈或要审阅的咨询回应 | 有原话依据的评阅草稿、教师修订和导出文件 |
| **知识与索引** | 输入问题，或按主题、标签、技能和步骤筛选 | 原则、情境与命中依据，也可构建并验证候选索引 |
| **知识抽取** | 选择去标识化的材料，核对字段并试抽 | 有出处的候选知识和待复核的记录 |
| **自动化任务** | 描述目标，指定技能或让 Agent 选择 | 工具调用、待确认事项、保存的进度和结果 |
| **发布前效果检查** | 选择基线、候选版本和同一批案例 | 可逐项复核的比较报告 |

## 从备课到练习与反馈

在「课程与学习进展」中，可以先和课程 Agent 讨论教学目标，再从双语课程起点调整目标、知识卡与短练习，最后分配已审核的模拟案例。学员先练一段回应，再进入完整会谈，保存反思，并查看对应自己原话的反馈。

平台配置的 LLM 按目标逐项评阅，结合课程量规和适用的检索知识，校验对话及知识引文；未观察到的行为不强行打分。教师判断独立保留，进展同时记录提示条件、案例难度和量规版本。详见[课程与学习指南](docs/learning.zh.md)。

## 任务技能与督导知识

在「自动化任务」中选择任务技能，或由 Agent 根据目标选择。运行时读取技能说明，调用已注册的工具，并在需要用户补充材料或确认时暂停。下面列出内置任务技能。

| 用途 | 任务技能 |
| --- | --- |
| 整理与分析会谈 | `transcript-normalizer`、`transcript-evaluator`、`transcript-quality-reviewer` |
| 抽取与管理知识 | `dynamic-knowledge-extraction`、`knowledge-index-manager` |
| 准备模拟训练 | `simulated-patient-builder`、`synthetic-dialogue-builder` |
| 引导课程反馈的证据选择和评分留空 | `course-feedback-guidance` |
| 评阅与支持 | `therapy-response-reviewer`、`emotional-support`、`cognitive-reframing-support`、`rebt-belief-work-support`、`risk-triage` |
| 管理运行任务 | `theraskill-agent-operator` |

「知识与索引」中的督导 Skill 卡描述练习情境、咨询动作和步骤。打开命中记录可以查看关联步骤，再结合当事人原话判断是否适合本次练习。

## 在哪里跟进任务

学员与教师从工作区（Workspace）进入具体活动。技能（Skill）描述怎样处理这类任务，运行层（Runtime）调用工具并保存每一次执行记录（Task）。

在「自动化任务」里输入目标并开始执行。需要补充信息或确认时，打开「任务与历史」继续原任务。在这里也能查看工具调用、重新打开结果、归档或恢复记录。

## 模拟患者和情景训练

教师可以编辑模拟来访者档案、复制场景并保留原版本。档案涵盖以下信息。

- 基本背景与当前困扰
- 生活背景和近期经历
- 患者目标、训练目标和隐藏顾虑
- 表达习惯、沟通风格和披露偏好
- 事件时间、影响、稳定 ID 和披露层级

训练时，患者模型只接收当前允许披露的事实。教师可以从界面构建或修改患者、复制为新场景、保存新版本，并把场景分配到课程中。详见[模拟患者使用说明](docs/simulated_patients.zh.md)。

## 界面和运行方式

启动应用后打开 `http://127.0.0.1:5176/`。各工作区由同一个应用进程提供。

- **工作台** 汇总八个工作区、待办任务和资源状态。
- **助手** 接收去标识化片段，用于讨论案例和评阅回应。
- **任务与历史** 可筛选记录、处理待办并重新打开结果。
- **模型与连接** 可分别配置和测试对话模型与 BGE-M3。

### 支持助手与证据

工作台、教学反馈与支持对话可以共用一份已校验的双语督导索引。检索返回中文原则及其英文描述和双语标签。联合模式还可根据原则和当前步骤建议合适的 Skill。

支持对话先检查风险和当事人的意愿。要求倾听、拒绝练习或结束交谈时，暂停普通检索。编辑保存为草稿，只有重新构建、核验并选用后，检索才会读到修订内容。

## 快速开始

从 Git 安装推荐使用 Python 3.11 或 3.12、Node.js 22.x（至少 22.12）和 npm。若已下载安装包，请直接阅读 [wheel 部署](docs/deployment.zh.md) 或 [Ubuntu 离线安装](docs/deployment_offline.zh.md)。

### 1. 取得源码

在自己选定的空目录里打开终端。末尾的 `.` 表示当前目录。Git 默认检出 `main`。已有源码时，从仓库根目录继续下一步。已有安装请按[更新说明](docs/deployment.zh.md#6-更新与恢复)操作。

```bash
git clone https://github.com/roytian1992/TheraSkillAgent.git .
git status --short --branch
```

### 2. 启动工作台

确认 `python3 --version` 符合要求。以下命令使用已有的 `THERASKILL_AGENT_ROOT`。未设置时，工作区与源码目录同级，名称在源码目录名后加 `-workspace`。可提前将变量设为任意可写的绝对路径。请记下 `status` 返回的 `project_root`，以后继续使用同一目录。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build
export THERASKILL_AGENT_ROOT="${THERASKILL_AGENT_ROOT:-${PWD}-workspace}"
theraskill-agent project init "$THERASKILL_AGENT_ROOT"
theraskill-agent status --json
theraskill-agent ui --host 127.0.0.1 --port 5176
```

### 3. 导入知识和练习案例

打开[工作台](http://127.0.0.1:5176/)，在「知识与索引 → 添加知识」依次选择 `resources/` 中的[知识、索引与可选场景](resources/README.md)。按[图文说明](docs/resource_installation.zh.md)验证并启用索引。

- **浏览知识**　问题留空，在标签框输入 `peer pressure` 并点「浏览条目」。应看到条目 `T33`。浏览无需模型。
- **自然语言检索**　按[模型配置](docs/deployment.zh.md#4-连接模型)接入与索引匹配的 BGE-M3。
- **练习会谈**　在「模型与连接」测试对话模型，进入「情景训练」打开已安装的虚构案例。

更多操作见[知识与索引](docs/knowledge_and_indexes.zh.md)、[图文使用指南](docs/user_guide.zh.md)和[全部文档](docs/README.md)。

## 开发和验证

检索校验、冻结版本和指标解释见[检索验证](benchmarks/README.md)。自备材料的脚本示例见[知识抽取工具](extraction/README.zh.md)。

```bash
python -m pip install -e '.[dev,retrieval]'
npm ci
npm run build
python scripts/release_source.py --check-git
python -m pytest -q -rs tests
```

代码、提示词、Skill、索引构建器和界面源码都在本仓库中。模型权重、原始患者资料、机构数据和自有知识集按项目部署单独提供。

## 项目边界

TheraSkillAgent 面向心理咨询与心理治疗的研究、教学、训练和内容工程。真实临床使用需要机构流程、数据授权和专业人员参与；仓库不包含真实患者资料，也不把合成场景当作临床诊断或治疗结论。

软件采用 MIT License。数据集、研究材料、模型和心理健康内容的授权条款分别由其来源决定。
