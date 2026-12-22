# 正式论文实验前工程准备

TheraSkillAgent 督导自进化与支持对话 · 工程就绪记录 · 2026 年 12 月 22 日

## 状态结论

**研究运行器、支持对话条件验收和候选安装包已达到开发阶段工程就绪。** 这表示软件可以按冻结输入执行、留存审计信息、在中断后恢复，并以隔离测试复核。正式确认实验尚未启动，本记录不提供心理学效果、督导质量或临床有效性的证据。

本轮使用合成软件测试材料。五条件多轮支持测试通过测试替身完成响应生成。BGE-M3 的集成检查访问了现存 GPU 1 服务。另以一个虚构的一回合训练对话和两条预置指导执行了 DeepSeek-V4-Pro 开发配对预演。两臂均完成，接口返回模型 `DeepSeek-V4-Pro-0813`，共 2 次请求、3,775 tokens，thinking 字段存在。两臂请求摘要相同，指导文本不同。该次序固定为 A 后 E，未固定随机种子，因此只验证端点与配对运行链路，不作为实验比较或质量证据。没有调用 Qwen 或 Astra，没有生成正式病例，没有改动活动部署或 GPU 0。代码改动已在本地分支 `feature/skill-grounding` 提交。GitHub 推送仍需可用的 GitHub 身份凭据。独立的私有 support-v8 资源包没有进入 Git 提交。

## 已完成的工程工作

### 督导自进化配对运行

- 新增 `domains/theraskill/theraskill_simulation/paired_evaluation.py`，用于同一病例的 A/E 配对评分。两臂绑定同一冻结检索快照、知识摘要和显式的选卡或跳过结果。知识条目必须能规范化且不得重复。
- 两版都先通过共同预算检查。长对话需要取证时只构建一次共享证据，两臂使用相同证据、目标和知识。无法容纳的固定材料会在评分调用前失败并留下状态记录。超长知识原文不会被静默截短。
- 配对评分输入含受限的开发集示例。示例最多四条，来源组必须在冻结拆分清单中属于 development，且不能与被评分来源组重合。A/E 收到逐字一致的示例内容，来源标识不会进入模型评分载荷。
- 每次调用记录模型配置摘要、提示摘要、输入摘要、返回状态、使用量字段、调用次数和耗时。原始提示不落盘。阶段结果和可能包含原文引文的输出保存在本地私有目录。目录权限为 `0700`，记录权限为 `0600`。结果以原子方式写入并执行同步。
- 每对输入绑定案例、目标、公开对话、知识快照、指导版本、示例、提示、模型参数和代码摘要。断点续跑会复用已完成阶段。并发重复运行会被文件锁拦截。损坏结果、陈旧指导和变更过的检查点不会被静默接受。
- 新增 `study_runner.py`，按来源组验证数据分区和可见内容锁，逐拆分平衡 A/E 执行顺序，并最多允许四个独立 worker。清单仅写入摘要值，不写明文病例或来源组。整项研究运行另有独占锁。

### 支持对话与知识、Skill 联动

- 开发条件显式覆盖 `base`、`examples`、`skill`、`independent` 和 `joint` 五种配置。生产默认行为保持原样，条件开关仅由代码构造参数启用。
- 多轮集成测试经真实 `SupportSessionService`、SQLite 状态库和逐轮持久化路径，逐条件完成五轮交互。固定路由、提示和生成次数，验证五组间实际载荷字段差异符合预先定义。
- BGE-M3 资源检索单独验证五种材料条件的隔离和联动。该用例只验证候选材料与步骤联动进入请求的位置，不把检索命中当作回应质量结论。
- 行为评估将 `evidence_available`、`evidence_cited` 与 `evidence_used` 分开报告。只有实际存在且通过原文校验的引用才算使用证据。
- 支持步骤前进规则补充对直接同意、否定、疑问、引用、转述和改口的边界测试。有限句式规则只承担窄范围状态门控，不代替督导对话质量评估。

### Skill 与实验条件管理

- Skill 升级先写入临时区并验证，再切换活动版本。升级失败会恢复现有版本。回滚按父版本内容摘要定位，并核对备份与锁文件。
- 纠错记忆的 few-shot 入口只接受 development 来源。去理由消融同步移除嵌套解释。
- 根 `package.json` 和 `package-lock.json` 的版本与 Python 包版本对齐为 `0.6.0rc4.dev2`。本轮修正了旧的前端根版本仍显示 `0.6.0-rc.2` 的不一致。

## 软件验证

| 检查 | 结果 | 边界 |
|---|---:|---|
| 完整候选 Python 测试 | **689 通过、8 个警告、0 失败、0 跳过** | Python 3.12.7、pytest 8.4.2，修正资源路径后运行 101.57 秒。日志位于 `../TheraSkillAgent-deliverables/python-suite-current-20261222.log` |
| 配对督导和研究运行器 | 18 通过 | 合成模型客户端。包含同输入、共享长文本证据、开发示例拆分、乱序平衡、私有权限、续跑、返回模型不一致/缺失拦截和并发锁 |
| 支持多轮与五条件联动 | 3 项专项验收通过 | 5 条件各 5 轮的软件闭环使用测试替身生成。BGE-M3 资源条件分离另行验证 |
| 四个前端构建 | 全部通过 | Node 22.22.2、npm 10.9.7 和候选锁文件。日志位于 `../TheraSkillAgent-deliverables/frontend-build-current-20261222.log` |
| 模型端点开发预演 | 2 次 DeepSeek-V4-Pro 请求完成 | 单个合成 A/E 配对。非正式病例、非独立评阅、非质量比较。调用与输出摘要保存在私有本地目录 |
| 正式病例与确认统计 | 未执行 | 未创建确认集、人工标签或研究结论 |

完整测试在隔离 Python 环境运行，`CUDA_VISIBLE_DEVICES` 为空。BGE-M3 软件集成用例访问既有本机 HTTP 服务，该服务先前被确认绑定 GPU 1。本轮没有启动或重新配置它。浏览器测试使用用户缓存中的 Chromium 和临时提取的运行库，未安装系统包。模型端点预演使用 `/v1` 接口和用户在本轮重新提供的 key。最初认证探测曾收到 `Invalid token`，随后 models 查询通过，配对预演成功。未写入 key 或 endpoint 凭证至代码和日志。归档后的 `../TheraSkillAgent-deliverables/TheraSkillAgent-support-v8-rc3-private.tar.gz` 已在临时目录解压，并由 RC3 runtime 加载校验。3,199 条示例、62 张技能卡、3,261 × 1,024 的 BGE-M3 矩阵、文件哈希与步骤链接检查均通过。该包仍是研究候选，逐条来源许可标签予以保留。

测试运行器最初发现一处真实的默认条件字段回归，已修正为缺省生产模式。同时，第一轮外层环境把 `THERASKILL_AGENT_ROOT` 指向只包含语言测试资源的目录，触发了旧路径测试失败。去掉该覆盖并使用独立 `HERMES_HOME` 后，完整套件通过。复现时应按实验记录配置测试根目录。

## 复现入口与交付位置

- 主要代码位于 `TheraSkillAgent-v8-rc1/`。本任务相关代码已提交到本地 `feature/skill-grounding` 分支，工作树干净。GitHub 因当前环境没有可用账号凭据而拒绝推送。
- 研究工作树 `TheraSkillAgent/` 保留原有工作内容。工程记录将同步到该工作树的 `docs/` 便于查阅，候选代码仍以 `TheraSkillAgent-v8-rc1/` 为准。
- 运行器新增测试为 `tests/test_theraskill_paired_evaluation.py` 和 `tests/test_theraskill_study_runner.py`。
- 完整中文和英文记录与 `docs/experiment_log_20261222.md` 共同说明运行环境、命令、日志和边界。
- 机器可读源清单、构建 wheel、sdist、安装冒烟结果及本地源码包位于 `artifacts/paper-evaluation/20261222-engineering-ready/`。它们是私有本地候选材料，没有推送到远端。

## 研究执行仍需的人为输入

### 来源与拆分真实性

运行器验证拆分清单与测试输入之间的一致性，也验证公开文本摘要与独立可见性锁一致。它无法证明来源族归并完整、授权正确、改写材料无近重复，也无法证明清单由独立保管者签发。正式数据进入前仍需人工审查来源族、许可范围、开发/选版/审计/确认分区和盲码流程。

### 敏感数据保护

模型请求会发送冻结的评分输入。逐字内容和阶段结果可能出现在本地检查点。候选保存权限是本机目录级控制，尚未实现静态加密、密钥轮换或具有认证密钥的审计签名。敏感真实病例需要经过授权、去标识化、受控目录评估和数据保管方案批准。

### 督导与心理学效度

这些测试验证流程约束和可观察的请求差异。软件哈希与原文引用校验不验证心理学判断是否正确。原文盲判、反馈质量评分、专业督导裁决、评者一致性、样本分区和统计分析计划仍须按研究方案独立落实。运行器不生成病例，不伪造评审结论，也不自动批准 Skill 更新。

### 真实模型端点开发预演

已用一个纯合成配对任务完成技术预演。该次 A/E 顺序固定，未指定种子，不能当作行为质量或版本效应比较。后续模型研究仍需在正式运行前冻结种子、顺序、模型名和 thinking 设置。正式确认数据生成和条件比较保持关闭，直到研究团队冻结材料、评审程序、伦理/数据许可和统计规则。

## 给后续 Codex 的操作约束

1. 从 `TheraSkillAgent-v8-rc1/` 的当前文件树继续。运行 `git status --short` 后只处理目标文件，不清理已有修改。
2. 先阅读本文件英文版和 `docs/experiment_log_20261222.md`，核对本地 `verification-summary.json` 与源清单。
3. 任何开发试运行必须使用开发分区来源，保留确定性输入和输出摘要，不把模型建议写成专家裁决。
4. 不运行正式确认实验，不更改活动部署，不占用 GPU 0。用户已明确授权推送 `feature/skill-grounding`，取得可用 GitHub 身份凭据后再重试。私有 support-v8 资源包保持在 Git 之外。
5. 若运行结果、模型端点、提示、拆分、资源或代码变化，保留旧日志并另建带日期的新验证记录。

## 关键文件

- `domains/theraskill/theraskill_simulation/paired_evaluation.py`
- `domains/theraskill/theraskill_simulation/study_runner.py`
- `domains/theraskill/theraskill_simulation/learning_judge.py`
- `domains/theraskill/theraskill_simulation/feedback_evolution.py`
- `domains/theraskill/theraskill_support/engine.py`
- `domains/theraskill/support_v8.py`
- `theraskill_agent/skills.py`
- `tests/test_theraskill_paired_evaluation.py`
- `tests/test_theraskill_study_runner.py`
- `tests/test_theraskill_support_workflows.py`

## 2026-12-22 后续工程收尾

在原 RC3 验收之后，新增了独立的最小运行策略层 `theraskill_agent/runtime_policy.py`。它只记录并校验安全、对话边界、任务类型、会话阶段、用户意愿和证据是否可用，不把场景标签或细粒度动作扩展成新的运行时分支。该策略结果已写入 `RoutingDecision.runtime_policy`，供每个支持回合审计和实验复现使用。现有检索条件和活动部署行为没有被替换。

新增 `configs/paper_experiment_plan_v1.json` 与 `scripts/Simulation/validate_paper_experiment_plan.py`。验证器在不运行实验的情况下检查三项主实验、人工工时上限、确认实验关闭状态、模型和知识版本锁、盲法与统计计划字段。当前设计仍为 `pre_confirmatory_locked_design`，正式确认实验保持关闭。

本轮专项验证为 49 项通过、12 项因浏览器系统库或私有测试资源缺失而跳过。带真实 RC3 support-v8 资源和隔离测试环境的完整候选套件为 **700 通过、8 个警告、0 失败**，运行时间 114.23 秒。测试使用 Python 3.12.7、pytest 8.4.2、空的 `CUDA_VISIBLE_DEVICES`，没有改动 GPU 0。

代码已提交并推送到 GitHub `feature/skill-grounding`。当前应以 `git log -1` 和远端分支核对为准。提交仍未使用 GPG 签名，这是本机签名配置问题，不影响内容哈希和远端提交校验。
