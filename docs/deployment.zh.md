# 部署 TheraSkillAgent

[English](deployment.en.md) · [离线安装](deployment_offline.zh.md) · [资源安装](resource_installation.zh.md) · [使用指南](user_guide.zh.md)

GitHub 默认分支为 `main`。以下命令适用于 Bash。代码或安装包、可写工作区和模型权重可以分别放在自己选择的目录。端口使用随应用提供的默认值。

| 需要的功能 | 运行条件 |
|---|---|
| 打开工作台、查看配置、导入和校验资源 | 应用和已构建的网页 |
| 按标签、主题、Skill 或步骤浏览 | 启用双语知识和配套索引，可在模型离线时浏览 |
| 用中文或英文提问检索 | 上述两份资源和匹配的 BGE-M3 服务 |
| 支持对话、模拟会谈、生成课程反馈 | 配置能访问的对话模型，按任务准备知识或场景 |
| 对召回的候选进行二次排序 | 可选的本地 M3 重排服务，默认关闭 |

## 1. 安装应用

源码和 wheel 任选一种。无网的 Ubuntu 22.04 x86_64 服务器可直接使用[离线安装包](deployment_offline.zh.md)。

### 从 Git 或源码 ZIP 安装

推荐使用 Python 3.11 或 3.12、Node.js 22.x（至少 22.12）和 npm。用 `python3 --version` 检查解释器，必要时将下文的 `python3` 换成本机对应命令。常规运行无需 Node.js。

新克隆时，先在任意空目录打开终端。末尾的 `.` 指当前目录，命令会跟随仓库默认分支。输出应显示 `main...origin/main`。

```bash
git clone https://github.com/roytian1992/TheraSkillAgent.git .
git status --short --branch
```

若已解压源码 ZIP 或已经克隆，直接进入含有 `pyproject.toml` 和 `package-lock.json` 的根目录。从这里安装应用并构建四个网页。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build
```

### 从 wheel 安装

在只含一个应用 wheel 的交付目录中执行。wheel 已含四个网页。若只取得 wheel，请从匹配的交付包或源码中补齐 `resources/` 和 `scripts/TheraSkill/`，供导入资源和启动本地模型使用。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ./theraskill_agent-*-py3-none-any.whl
```

## 2. 初始化独立工作区

在上一步的目录中继续。可预先将 `THERASKILL_AGENT_ROOT` 设为自选的绝对路径。未设置时，以下示例在当前目录旁创建同名加 `-workspace` 的目录，需要对上级目录有写权限。首次安装用空目录，已有用户应指向原来的工作区。

```bash
export THERASKILL_AGENT_ROOT="${THERASKILL_AGENT_ROOT:-${PWD}-workspace}"
theraskill-agent project init "$THERASKILL_AGENT_ROOT"
theraskill-agent status --json
```

检查 `version` 和 `project_root`。应用只补齐缺少的模板。知识、索引、任务和本机配置保存在工作区。以后每次启动都在应用目录激活 `.venv` 并导出相同的工作区路径。移动源码或更换安装目录后，请显式指定原工作区。单条命令也可使用 `theraskill-agent --project "$THERASKILL_AGENT_ROOT" status --json`。

## 3. 安装知识、索引与场景

按[资源安装指南](resource_installation.zh.md)选择一种方式。

- **[命令行](resource_installation.zh.md#5-命令行安装)**　在包含 `resources/` 的目录校验并导入知识和索引。需要练习案例时再安装场景包。
- **[网页](resource_installation.zh.md#2-在网页安装资源)**　先按第 5 步启动工作台，打开「知识与索引 → 添加知识」，逐个导入 ZIP、验证并启用。按标签浏览可在连接模型之前完成。

首次启用后应看到 362 条原则。已有活动索引的工作区请按[版本切换流程](knowledge_and_indexes.zh.md)处理。

## 4. 连接模型

### 检索服务

索引已预计算。自然语言查询仍需编码。随包配置指向 `http://127.0.0.1:18193/v1/embeddings`，使用 BGE-M3、CLS 池化和 1,024 维归一化向量。[资源安装指南](resource_installation.zh.md)列出了权重摘要、配置及其他端点的重建步骤。

若没有已匹配的服务，在**独立模型环境**中准备完整本地模型目录，并在另一终端从源码或交付目录运行以下命令。参考环境为 PyTorch 2.7.1、sentence-transformers 5.2.0、transformers 4.53.3、FastAPI 0.115.9、Uvicorn 0.40.0。将 `BGE_MODEL_DIR` 设为该模型目录的绝对路径。脚本在 CPU 上加载本地权重，需保持该终端打开。

```bash
python scripts/TheraSkill/serve_local_bge.py \
  --model-dir "${BGE_MODEL_DIR:?请先设置本机 BGE-M3 权重目录}" --port 18193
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

若使用可选重排，另开一个终端启动服务，并在启动工作台前导出 `THERASKILL_SUPERVISION_RERANK_PORT=18194`。见[本地重排与情境判断](knowledge_and_indexes.zh.md#6-可选的本地重排)。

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

先停止应用并备份整个工作区，包括 `configs/`、`data/`、`state/`、`skills/local/` 和 `artifacts/`。Git 用户在源码根目录运行 `git status --short --branch`。先保存本地改动，确认工作树干净。

### 曾经只克隆过其他分支

仅当本地没有跟踪 `origin/main` 时执行一次。以下命令假设远端名为 `origin`。若已有 `main` 缺少上游，可切换后用 `git branch --set-upstream-to=origin/main main` 设置。目录名可保持原样，分支由 Git 管理。

```bash
git remote set-branches --add origin main
git fetch origin
git switch main
git status --short --branch
```

### 日常更新

确认当前是 `main...origin/main` 后，按当前上游快进更新。若 Git 提示分叉，请先核对本地提交。使用自定义工作区时，运行前恢复原来的 `THERASKILL_AGENT_ROOT`。最后一行仅用于已安装配套索引的工作区。

```bash
git pull --ff-only
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build
export THERASKILL_AGENT_ROOT="${THERASKILL_AGENT_ROOT:-${PWD}-workspace}"
theraskill-agent status --json
theraskill-agent index verify --index tsa-supervision-bge-m3
```

使用 wheel 或源码 ZIP 时，请在独立目录安装新版并指向备份后的原工作区。再次启动前核对 `project_root`。

更新代码与切换知识版本分开操作。已安装同一资源时直接验证即可。新版本应先在独立工作区验证，再根据[工作流说明](workflows.zh.md)切换。恢复时将已验证的应用版本与同一时间的工作区备份配对使用。

| 现象 | 处理 |
|---|---|
| 页面空白或资源 404 | 确认四个网页构建完成，检查当前解释器和应用进程，重启后强制刷新 |
| 索引校验通过，检索失败 | 核对工作区、端口、模型名和 revision。配置改变时从知识源构建新索引 |
| 资源 ID 已存在 | 使用 `theraskill-agent knowledge list` 检查已安装版本。新内容使用新 ID |
| 对话请求返回 401 或输出截断 | 检查模型名、URL、密钥及服务的输出上限。必要时设置 `llm.max_output_tokens`，按服务能力选择推理参数 |
| 任务中断 | 在「任务与历史」查看失败步骤、证据与可恢复的检查点，参见[工作流](workflows.zh.md) |
