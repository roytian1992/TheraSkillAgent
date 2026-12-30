# 部署 TheraSkillAgent

[English](deployment.en.md) · [离线安装](deployment_offline.zh.md) · [资源安装](resource_installation.zh.md) · [使用指南](user_guide.zh.md)

本文适用于 `release/bilingual-retrieval` 分支的 `0.6.0rc4.dev7`。建议分开保存代码、可写工作区和模型权重。以下命令面向 Bash 或 zsh，工作区示例为 `$HOME/TheraSkill-bilingual`。

| 需要的功能 | 运行条件 |
|---|---|
| 打开工作台、查看配置、导入和校验资源 | 应用和已构建的网页 |
| 按标签、主题、Skill 或步骤浏览 | 启用双语知识和配套索引，可在模型离线时浏览 |
| 用中文或英文提问检索 | 上述两份资源和匹配的 BGE-M3 服务 |
| 支持对话、模拟会谈、生成课程反馈 | 配置能访问的对话模型，按任务准备知识或场景 |
| 对召回的候选进行二次排序 | 可选的本地 M3 重排服务，默认关闭 |

## 1. 安装应用

源码和 wheel 任选一种。无网的 Ubuntu 22.04 x86_64 服务器可直接使用[离线安装包](deployment_offline.zh.md)。

### 从 Git 安装

使用 Python 3.11 或 3.12、Node.js 22.12 以上的 22.x 版本和 npm。在仓库根目录一次构建四个网页。常规运行只需 Python。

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
```

源码 ZIP 用户可直接进入解压后的仓库根目录，从创建虚拟环境开始。制作 wheel 时，先完成网页构建，再执行 `python -m pip install build` 和 `python -m build`。缺少任一网页或入口引用的脚本、样式时，构建会停止。

### 从 wheel 安装

在交付目录执行。wheel 内含四个网页，模型启动脚本在 `scripts/TheraSkill/`，双语资源在 `resources/`。单独取得 wheel 时，可从相同提交的源码补齐这两个目录。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install ./theraskill_agent-0.6.0rc4.dev7-py3-none-any.whl
```

### macOS 上已有 Python 3.9 虚拟环境

退出旧环境。用 `python3.12 -m venv .venv312` 新建目录，再执行 `source .venv312/bin/activate` 和 `python --version`。确认是新解释器后，继续上面的安装步骤。macOS 可以用 `shasum -a 256` 代替 `sha256sum`。

## 2. 初始化独立工作区

首次安装请选择空目录。在以后每个应用终端中重新激活虚拟环境并导出同一个 `THERASKILL_AGENT_ROOT`。也可在子命令之前传 `--project /绝对路径`。

```bash
export THERASKILL_AGENT_ROOT="$HOME/TheraSkill-bilingual"
theraskill-agent project init "$THERASKILL_AGENT_ROOT"
theraskill-agent status --json
```

检查返回的 `version` 和 `project_root`。`project init` 仅补齐缺少的模板。知识、索引、状态和本机配置保存在工作区。旧工作区的配置会继续生效，升级时应核对实际的模型参数。

## 3. 安装双语知识和索引

从包含 `resources/` 的目录执行。校验、安装和完整性验证均可离线完成。最后一条命令用于**首次启用空工作区**。已有活动索引时，请按[版本切换流程](knowledge_and_indexes.zh.md)提交效果对比和复核记录。

```bash
(cd resources && sha256sum -c tsa-supervision-zh-en.zip.sha256 && sha256sum -c tsa-supervision-bge-m3.zip.sha256)
theraskill-agent knowledge install --archive resources/tsa-supervision-zh-en.zip
theraskill-agent knowledge install --archive resources/tsa-supervision-bge-m3.zip
theraskill-agent index verify --index tsa-supervision-bge-m3
theraskill-agent knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en
```

本版索引标识为 `idx_77cd0068762c4be64bc5ee22`，含 362 条督导原则、1,842 个情境入口、647 对中英文标签和 2,690 个向量。62 张候选 Skill 卡中有 60 张已关联原则。也可以在工作台「知识与索引」分别导入知识包和索引包，验证后启用。

练习用的虚构场景可单独安装。场景包提供同一案例的中英文版本。首次安装后重新打开「情景训练」即可查看。在有多个场景包的工作区，检查是否已明确选择其他场景目录。

```bash
(cd resources && sha256sum -c tsa-simulation-demo-v2.zip.sha256)
theraskill-agent simulation install --archive resources/tsa-simulation-demo-v2.zip
```

## 4. 连接模型

### 检索服务

索引已预计算。自然语言查询仍需编码。随包配置指向 `http://127.0.0.1:18193/v1/embeddings`，使用 BGE-M3、CLS 池化和 1,024 维归一化向量。[资源安装指南](resource_installation.zh.md)列出了权重摘要、配置及其他端点的重建步骤。

若没有已匹配的服务，在**独立模型环境**中准备完整本地模型目录，并在另一终端从源码或交付目录运行以下命令。参考环境为 PyTorch 2.7.1、sentence-transformers 5.2.0、transformers 4.53.3、FastAPI 0.115.9、Uvicorn 0.40.0。脚本仅在 CPU 上加载本地权重，前台运行，需保持该终端打开。

```bash
python scripts/TheraSkill/serve_local_bge.py --model-dir /path/to/bge-m3 --port 18193
```

回到**应用环境**测试。第一条查询检验英文别名，预期命中 `T33`。第二条检验双语标签交集和 Skill 步骤，预期命中 `A1`。

```bash
curl -fsS http://127.0.0.1:18193/health
theraskill-agent provider check --kind embedding --live
theraskill-agent index search --runtime --index tsa-supervision-bge-m3 \
  --query "pressure to fit in" --filters '{"tag":"pressure to fit in"}'
theraskill-agent index search --runtime --index tsa-supervision-bge-m3 \
  --query "我愿意试试，但不确定会不会有用" \
  --filters '{"tags_all":["willingness","试行"],"skill_step":"assent-outcome.1"}'
```

若使用可选重排，另开一个终端启动服务，并在启动工作台前导出 `THERASKILL_SUPERVISION_RERANK_PORT=18194`。见[重排和严格模式](knowledge_and_indexes.zh.md)与[检索验证](retrieval_validation.zh.md)。

### 对话模型

在工作台「模型与连接」填写 OpenAI 兼容的模型名、Base URL 和必要的密钥。也可编辑工作区下的 `configs/theraskill/providers.local.yaml`。只需覆盖要修改的字段。密钥只放在本机，并限制该文件权限。模型模板默认连接本机 `http://127.0.0.1:8002/v1`。

```yaml
llm:
  model: your-model-id
  base_url: http://127.0.0.1:8002/v1
  api_key: ""
  assistant_timeout_seconds: 60
```

`theraskill-agent provider list` 显示配置。`theraskill-agent provider check --kind llm --live` 会实际发送一次测试请求。工作台「测试当前配置」只测试连接，「测试通过后保存」需要两个连接都通过。也可以在卡片上单独测试一个服务。同一服务留空保留已存密钥。更换协议、主机或端口后请按需重新填写密钥，保存空值会清除旧密钥。

助手每次请求默认等待常规请求超时与 60 秒中较短的时长。使用慢速推理服务时，可在「模型与连接」单独调整助手请求超时。`llm.assistant_timeout_seconds` 接受 1 至 3600 的整数秒。一次任务可能包含多次请求。用实际模型完成一条去标识化的练习，根据耗时调整设置。

## 5. 启动和验收

```bash
theraskill-agent ui --host 127.0.0.1 --port 5176
```

打开 [工作台](http://127.0.0.1:5176/)。本地进程提供全部网页和业务模块。远程服务器可在本机执行 `ssh -N -L 5176:127.0.0.1:5176 user@server`。使用 Ctrl+C 关闭前台进程。

在另一终端检查以下两个接口。`/health` 检查应用，`support_supervision.ready` 应为 `true`，表明工作区已选中可用的督导资源。实际模型连接以第 4 步为准。

```bash
curl -fsS http://127.0.0.1:5176/health
curl -fsS http://127.0.0.1:5176/api/resources/readiness
```

在「知识与索引」试搜 `peer pressure`，打开命中详情查看双语标签与关联步骤。课程和情景练习另见[课程指南](learning.zh.md)和[模拟场景](simulated_patients.zh.md)。

## 6. 更新与恢复

先停止本次应用，备份工作区及其 `configs/`、`data/`、`state/`、`skills/local/` 和 `artifacts/`。在源码根目录确认分支正确、工作树干净，再更新并重建网页。

```bash
git branch --show-current
git status --short
git pull --ff-only origin release/bilingual-retrieval
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build
export THERASKILL_AGENT_ROOT="$HOME/TheraSkill-bilingual"
theraskill-agent status --json
theraskill-agent index verify --index tsa-supervision-bge-m3
```

更新代码与切换知识版本分开操作。已安装同一资源时直接验证即可。新版本应先在独立工作区验证，再根据[工作流说明](workflows.zh.md)切换。恢复时将已验证的应用版本与同一时间的工作区备份配对使用。

| 现象 | 处理 |
|---|---|
| 页面空白或资源 404 | 确认四个网页构建完成，检查当前解释器和应用进程，重启后强制刷新 |
| 索引校验通过，检索失败 | 核对工作区、端口、模型名和 revision。配置改变时从知识源构建新索引 |
| 资源 ID 已存在 | 使用 `theraskill-agent knowledge list` 检查已安装版本。新内容使用新 ID |
| 对话请求返回 401 或输出截断 | 检查模型名、URL、密钥及服务的输出上限。必要时设置 `llm.max_output_tokens`，按服务能力选择推理参数 |
| 任务中断 | 在「任务与历史」查看失败步骤、证据与可恢复的检查点，参见[工作流](workflows.zh.md) |
