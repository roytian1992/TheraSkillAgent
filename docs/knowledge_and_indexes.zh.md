# 知识、索引与独立资源包

## 双语督导检索

按[安装说明](resource_installation.zh.md)启用匹配的知识源和混合索引。工作台、教学反馈和支持对话读取选定版本。知识源含 362 条中文候选原则，配有英文检索描述。每条有中英文标签和可追溯的场景入口。62 个候选 Skill 共 166 步，其中 60 个 Skill 的 82 个步骤有明确知识关联。

- 在主输入框用中文或英文描述问题。系统综合正文、英文描述、场景、BM25 和标签信号。相同原则的多个入口合并返回。
- 已知主题时，在标签框输入 `同伴压力`、`peer pressure` 或 `pressure to fit in`。别名显示为受控标签。还可叠加主题和 Skill，或点结果中的标签重新检索。
- 展开命中依据可看见召回入口、分项贡献和关联步骤。场景和标签只用于定位。引用只包含原则正文。Skill 关联不代表用户同意进行练习。
- 通过 `tag`、`tags` 或 `tags_all` 筛选时可用两种语言和已登记别名。`tags_zh` 和 `tags_en` 只接受对应语言的规范名称。一个字段内多个值取并集，`tags_all` 取交集，不同字段始终取交集。指定步骤时使用从 1 开始的 `skill_step`。
- 仅有知识源时可以构建词法索引用于诊断。完整的支持对话需要 BGE‑M3 混合索引。直接编辑仅开放中文标题和正文。改变含义时，需同时核对英文描述、标签和对应步骤。

```bash
theraskill-agent index search --runtime --index tsa-supervision-bge-m3 --query "我愿意试试，但还不确定会不会有用" --filters '{"tags_all":["willingness","试行"],"skill_step":"assent-outcome.1"}'
```

### 可选的本地重排和严格模式

源码提供独立的 CPU 重排服务，需已安装 torch、transformers 和本地单分数 M3 权重。服务只接收查询与候选原则组成的文本对。生成式模型调用数为零。

该版本核对 `model.safetensors` 的 SHA-256，预期值为 `d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286`。本地服务还需要 FastAPI 和 Uvicorn。

```bash
python scripts/TheraSkill/serve_m3_reranker.py --model-dir /path/to/bge-m3-reranker --port 18194
```

在启动应用的终端设置 `THERASKILL_SUPERVISION_RERANK_PORT=18194` 并导出，可重排前十项。取消该变量即使用快速模式。精确查找规范标签、场景或标题时跳过重排。`THERASKILL_SUPERVISION_CONTEXT=1` 启用可选情境判断，可能拦截含相同词的无关任务，也可能漏掉真实问题。默认关闭。两个开关与索引版本应一起记录。


### 按条件浏览

在「查找知识」保留空问题，输入标签或选择主题、Skill 与具体步骤，点击「浏览条目」。每页最多 20 条。工作台从已启用或指定的双语版本读取完整匹配集合，按条件取交集，显示实际数量。此路径无需请求向量服务，也不产生相似度分数。英文标签可定位中文正文。

填写问题后会在筛选范围内检索。如果没有足够相关的结果，可保留筛选条件、清空问题再浏览。若条件之间没有交集，先去掉步骤或主题，逐个加回条件。展开一条结果核对原文、关联技能和命中原因。

## 输入

接受发布 JSONL（`release_unit_id`、`content`、`retrieval_policy`）以及通用 JSONL（见 `schemas/knowledge.schema.json`）。原始数据集和旧研究目录不是依赖。通用格式至少包含稳定 `id`、`title` / `text`；默认候选不参与检索，需 `review_status=approved/released` 且检索策略明确允许。构建本身不会审批候选。

原字段不同可使用 JSON 映射文件，如 `{"id":"record.id","text":"content.summary"}`，CLI 传 `--mapping mapping.json`；这是字段路径映射，不执行自定义代码。

`examples/knowledge/demo.jsonl` 是自编小样例。自备通用知识文件和模拟素材可分别安装。

## 构建和查询

```bash
theraskill-agent index plan --knowledge examples/knowledge/demo.jsonl --mode lexical
theraskill-agent index build --knowledge examples/knowledge/demo.jsonl --id demo-v1 --mode lexical
theraskill-agent index verify --index demo-v1
theraskill-agent index search --index demo-v1 --query uncertainty
theraskill-agent knowledge activate --index demo-v1
theraskill-agent knowledge list
```

默认新建索引使用 hybrid 和 BGE-M3，产物位于 `data/theraskill/indexes/<id>/`。它同时生成主 FTS、英文分区 FTS、metadata、compact-label SQLite 和向量文件。英文分区索引让语言过滤不必扫描全量混合语料；旧索引没有该文件时仍可正常使用，只是可能较慢。只有显式指定 `--mode lexical` 时才构建词法索引，该模式不调用 embedding 服务，适合稀疏检索诊断或兼容用途。

```bash
theraskill-agent index plan --knowledge examples/knowledge/demo.jsonl --mode hybrid
theraskill-agent index build --knowledge examples/knowledge/demo.jsonl --id demo-bge --mode hybrid
theraskill-agent index search --index demo-bge --query uncertainty
```

`plan` 扫描输入并估计请求量，不发 embedding 请求。磁盘估算为粗略值，完整文件的扫描和 hash 会耗时。`build` 调用 `providers.yaml` 的 `embedding` 服务，该配置只接受 `bge-m3`；可在该块设置 `dimensions`、`batch_size`、`revision`。`dimensions` 会发送给服务，并验证响应。模型服务不提供 revision 时应自行维护配置版本，系统无法识别同名服务在后台静默换权重。

## 查询理解和功能路由

```mermaid
flowchart LR
    A[问题与当前功能] --> B[本地查询理解]
    B --> C[知识范围与硬过滤]
    C --> D[中文词元与英文 BM25]
    C --> E[可选 LLM 查询规划与向量/标签召回]
    D --> F[RRF 融合与功能策略排序]
    E --> F
    F --> G[来源、证据用途与检索诊断]
```

Agent 知识搜索工具、CLI 和知识工作台共用查询理解与功能策略。查询理解统一 Unicode 和常见转录标点，识别中文、英文或混合语言，提取任务类型、风险用语、概念与有限查询变体。只对实际出现的概念作中英文扩展，例如「灾难化」扩展为 cognitive reframing / alternative thought；不是把每个 skill 的所有关键词都拼进问题。没有明确功能时返回 `suggested_skill`；已有功能选择保持明确，不会被关键词静默覆盖。风险线索用于路由提示，不是最终风险判断。

本地层不调用模型。高级 hybrid 路径在其上调用现有 LLM planner，补充上下文理解和查询改写；LLM / embedding 不可用时运行带相同功能策略的词法回退，并报告原因。仅标点等信息不足的查询返回 `needs_clarification` 和空结果。

planner 提示词注入当前索引的真实元数据值，避免自行编造知识类型或证据等级。JSON 或元数据校验失败时，默认最多进行两次真实模型尝试（独立 planner CLI 可用 `--validation-attempts` 设置 1–3 次），记录每次状态、索引值清单与提示词 hash。仍失败则明确进入已有的策略词法回退，不把无效计划标记为成功。模型仅被要求紧凑输出，不在本地截断答案。

| 功能 | 知识范围重点 |
| --- | --- |
| 支持对话 | 回应风格、咨询过程、心理教育 |
| 风险分流 | 临床风险评估、风险相关回应与心理教育 |
| 认知重构 | 方法 rubric、心理教育、回应风格与风险边界 |
| REBT | 方法 rubric、信念工作相关过程与心理教育 |
| 情景生成 | 合成对话方法、咨询过程、方法 rubric 与回应风格 |
| 回复审核 | 咨询过程、方法 rubric、构建审核方法、回应风格与心理教育 |

功能同时限制允许的知识家族和禁用路由；合成对话构建方法只进入生成或审核功能。候选/记账记录不能通过回填进入普通支持。路由偏好在范围内影响排序，显式 `filters` 则是硬约束：同一字段的多个值按 OR、不同字段按 AND 组合。支持 `family`、`language`、`dataset`、`evidence_tier`、`knowledge_type`、`route`、`risk` 及其标准元数据字段名。

本地检索会为功能最优先的知识家族保留一条匹配证据。若全局候选被大量回应示例占满，会在相同查询、相同硬过滤下定向召回主家族，再按相关性排列其余结果。没有文本匹配时不会用该类别的任意记录填充；结果中的 `selection_reason: skill_primary_evidence` 可用于追踪这一选择。

硬约束在候选召回前生效。LLM 猜测的范围可以放宽；用户过滤和功能边界始终保留，包含 required-family 回填、policy 回填和最终融合。未知过滤字段或旧索引缺少所需列会明确报错，避免静默忽略。

FAISS 使用选择器在近邻选择前应用元数据范围，避免先取全局前 N 条再过滤时，符合语言等条件的知识被提前挤出候选池。

高级检索的独立通道使用有上限的线程池并行召回，本地查询理解的词法通道与真实 LLM 规划重叠执行。范围 ID 在单次请求内只生成一次；小范围结果按索引文件指纹与完整过滤条件缓存，索引或过滤改变后重新计算。范围计数和规划器元数据清单也按索引版本复用，模型生成的查询计划仍每次真实请求。

新构建在写入词法索引时同步保存 `metadata_inventory.json`，包含五类真实元数据值；复用词法索引时一并复制。旧索引缺少该文件时，以一次流式扫描生成运行目录中的 `planner_inventory.json`，随后可跨进程复用，不修改已发布索引。新索引的清单可随完整性验证后的索引一起迁移；损坏或失效缓存会重新生成。

明确限定英文时，词法、标签和 required-family 通道共同使用已有英文分区；没有语言约束时不会因问题是英文而缩小知识范围。required-family 回填逐家族补足缺失候选，避免大量问答记录占满限额导致方法量规完全缺席；放宽的只是模型建议条件，用户硬过滤与功能禁用范围仍生效。认知重构与 REBT 均检查前五条是否包含方法量规。这个修正可能改变排序，应与单纯的耗时优化区分。

混合检索使用 `faiss-cpu>=1.13.2` 的只读 Flat 索引映射和 `IDSelectorArray`，避免每个小范围查询先复制整个大型分片。ID 映射采用紧凑行号数组。映射节省的是无关向量的预加载；无过滤的全局精确查询仍可能读取大量向量。

高级 bundle 增加 `timings`，planner 增加清单缓存来源、模型耗时和总耗时。支持/专家 provenance 与知识搜索工具的 diagnostics 同时保留这些信息和通道超时 warnings。并行阶段有重叠，不能把各阶段相加当作总时间。

新索引在主 SQLite 中额外构建中文二、三字词元 FTS 表，解决默认 tokenizer 对连续中文召回不足的问题。无需安装中文分词包。历史索引仍可走子串回退，但可能较慢；用新 ID 重建索引才能启用中文词元索引和完整语言过滤。新增投影版本会产生新的索引身份，不复用旧构建检查点。默认不会把查询语言当成硬过滤，因此允许中英文知识互相召回。

```bash
# 不需要模型或索引，单独检查 query understanding
theraskill-agent index understand \
  --query '最近经常灾难化，想学习认知重构' \
  --skill cognitive-reframing-support

# 比较功能路由与语言约束
theraskill-agent index search --index demo-v1 \
  --query '核对原文证据' \
  --skill therapy-response-reviewer \
  --filters '{"language":"zh"}'
```

检索结果包含 `query_understanding`、`skill`、`retrieval_mode`、索引身份、命中记录与 warnings；高级 Agent 路径另有证据角色、允许/禁止用途、规划状态和策略检查。CLI / 工作台的索引测试使用本地 BM25 或 BM25+向量融合，不调用 LLM planner；Agent 知识搜索工具使用高级查询规划、标签、向量和策略重排，允许结果排序有所不同。

工作台可选择功能路由和语言过滤；结果直接展示查询理解、优先知识家族、识别概念、命中数量、语言和证据等级。LLM 与 embedding 分别读取 `providers.yaml` 的独立配置，不再显示无效的 embedding profile 名称输入。

中断后传相同参数并加 `--resume`。词法阶段中断会重建词法文件；已完成的 embedding 批次由 SQLite 事务保存，恢复时只补缺失记录。恢复前核对输入 hash、映射、投影版本、模型身份和已有词法文件；不兼容则拒绝。已完成索引不可覆盖，需使用新 ID。

输出清单记录所有文件 hash / 大小、输入知识 hash、模型身份、维度和覆盖数量。`total` 是知识总数，`indexed` 是可词法检索数量，`embedding_eligible` / `vectors` 是可嵌入 / 实际嵌入数量；不能把总知识数当向量数。

新增 BGE-M3 向量或更新同一模型的权重版本时，可用 `--reuse-lexical 已完成索引ID` 和新的输出 ID 复用词法文件。系统先验证源索引，要求知识 hash、投影版本和字段映射完全一致，再复制词法文件（包括可选的英文分区文件）；不会复用其他模型的向量。界面混合构建也提供此选项。

直接 `embedding` 配置可设置 `batch_size` 和 `workers`（默认 1，最高 32）。请求可并发执行，但向量批次与恢复游标按来源顺序提交，避免后完成的失败批次被跳过。这两个吞吐设置不影响模型身份。取消时可能已有未提交的请求在执行，恢复可能重复这部分请求，但不会漏掉或重复保存知识 ID。

服务支持二进制 embedding 响应时，可在 provider 文件设置 `embedding.encoding_format: base64`，减少传输与 JSON 解析开销。仍支持浮点数组响应；传输编码不改变模型、维度或索引身份。

可选 `embedding.max_batch_chars` 限制每个请求的文本总字符数，配合最高 512 条的 `batch_size`，避免一次聚合过多长记录。每条知识保持完整；单条超过预算时仍完整发送。该预算只控制分组，不是精确 token 计数，也不会截断知识。

网络盘上的完整校验可使用快速临时存储：`index verify` 和 `knowledge activate` 均支持 `--scratch-directory /path/to/fast-storage`。每个 SQLite 副本先核对清单 SHA-256，再执行完整性和数量检查，随后移除临时副本；空间至少容纳最大的 SQLite 文件。正式索引仍保存在安装目录中。

```bash
theraskill-agent index build --knowledge /path/to/knowledge.jsonl \
  --id knowledge-hybrid-v2 --mode hybrid --reuse-lexical knowledge-lexical-v2
```

## 安装、切换和界面

```bash
theraskill-agent knowledge install --archive /path/to/knowledge.tar.gz
theraskill-agent knowledge install --catalog /path/to/catalog.json --package demo
theraskill-agent knowledge activate --index demo-v1 --knowledge demo
theraskill-agent knowledge rollback
```

目录可以使用本地路径或 HTTPS URL，支持校验下载、分卷拼接和分卷断点继续。资源解包逐文件核对清单；拒绝路径越界、链接、重复成员或未声明文件。安装不会自动启用索引。下载前检查磁盘空间。取消下载保留已下载部分；本地解包进入原子安装阶段后会完成该阶段。

当前选择存储在 `active-index.json`，上一版本在 `previous-index.json`。知识版本与索引版本分别管理。切换新索引不覆盖原 `current` 知识发布物。知识搜索工具和候选去重会读取当前选择；向量不匹配时拒绝使用，通用搜索可回退到带策略的词法检索并报告原因。

工作台「知识与索引」提供 JSONL 上传（32 MiB 内）、本机大文件路径、构建任务、取消/恢复、包安装、校验、检索测试、启用/回滚和中英文切换。API 在现有 UI 服务的 `/api/resources`，无需新端口。后台任务写入 `state/resource-jobs`；单进程串行执行，索引目录另有进程锁。进程停止后任务显示中断，需显式继续。

`theraskill_resources` 工具与 `knowledge-index-manager` 技能使用同一任务实现，不需要界面服务才能调用。工具提交构建后返回 job ID，通过 `status` 获取最终结果。

## 单独打包

```bash
theraskill-agent knowledge pack --source examples/knowledge/demo.jsonl --output /tmp/demo.tar.gz --id demo --kind knowledge --license CC0-1.0
theraskill-agent knowledge pack --source data/theraskill/indexes/demo-v1 --output /tmp/demo-index.tar.gz --id demo-index --kind index
```

默认只输出可直接安装的资源包。只有准备托管下载目录时才加 `--catalog-record` 生成可选的 `.download.json`，把记录放入远程 catalog；本地安装不需要这一步。需要分卷时加 `--part-bytes 1073741824`，记录每卷顺序与 hash；分卷不可分别解压。

打包知识需要明确数据许可，参数不会替你确认第三方数据的再分发权。预构建索引也可能含原文，需遵守相同来源限制。模拟素材使用独立的 `simulation pack` 和 `simulation install`，必须包含 `scenarios/scenario_registry.jsonl`；输出扩展名 `.zip` 时使用 ZIP64。完整交付打包入口见[资源安装说明](resource_installation.zh.md)。公开 catalog 不填虚构 URL。

## 更换索引的效果门禁

首次初始化空设备可直接启用索引。已有活动索引时，先在「效果回归」建立基线、评价候选并人工复核，再执行 `theraskill-agent knowledge activate --index CANDIDATE_ID --behavior-report REPORT_ID`。界面的「知识与索引」和抽取工作流遵循相同门禁。完整性验证不会替代效果对比。详见[工作流说明](workflows.zh.md)。

工作台检索测试使用生产检索链路；CLI 加 `index search --runtime` 使用相同链路，默认 CLI 检索为不调用 LLM 的索引诊断。元数据范围统计使用选择性索引，CJK 词法优先保留精确交集命中，最终结果为每个必需家族保留证据位。缺少家族明确警告，显式语言/来源过滤不会被突破。

## 从回复证据查看和修订知识

工作台中指向通用索引的引用可以打开知识详情：正文、来源信息、适用范围及使用边界按字段展示，嵌套内容以分组和列表呈现。新回复会记录检索时的索引身份；切换活动索引后，仍可查看已安装的旧索引所对应的引用。缺少原始知识包时，显示已索引段落及其状态。

编辑流程：打开证据 →「在知识工作区打开」→ 修改字段并保存草稿 → 重新生成索引 → 校验候选、完成效果回归并启用。草稿与本次引用的内容分别展示，保存草稿不会改变历史回复，也不会立即改变活动检索结果。两处同时编辑同一条目时，过期保存会提示冲突，重新加载后再核对修改。

重建是后台资源任务，刷新页面后仍能查看进度；失败或中断可重试。每次任务固定知识源、修改版本和 embedding 身份。词法索引不请求模型，混合索引使用独立配置的 embedding 服务。当前修改会生成新的完整候选索引；大型知识库可能耗时较长并产生 embedding 请求，按钮不是只更新一条向量。候选校验、效果回归和启用沿用现有工作流。

首次打开大型知识源的条目时，后台会准备一次按来源校验值绑定的定位目录。在此期间先显示索引段落；目录就绪后按记录位置读取完整字段，不需要每次打开都扫描整个 JSONL。源文件发生变化会使定位目录失效。

备份时保留原始知识包、索引和活动选择，并保留项目中的以下目录：

- `data/theraskill/knowledge/edits.json`：按索引与来源隔离的修改草稿；
- `data/theraskill/knowledge/edit-snapshots`、`reindex-work`：任务使用的固定修改与物化知识；
- `state/resource-jobs`：后台资源任务记录；
- `data/theraskill/knowledge/source-catalog`：可重新生成的原文定位缓存。
