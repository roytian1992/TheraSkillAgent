# 离线安装 TheraSkillAgent

这份应用离线 ZIP 面向与制作机器相同的 **Ubuntu 22.04 x86_64** 服务器。服务器
不需要联网，也不需要预先安装 Python、Conda、Node 或项目的 pip 包。安装器不用
root 权限。系统需有 `bash`、`tar`、`unzip` 和 Ubuntu 22.04 自带的 glibc。

应用包包含项目 wheel、构建好的网页、Python 3.12 运行时、它所需的 Linux 共享
库（包括 OpenMP/libgomp），以及全部 Python 依赖 wheel。它不包含知识、模拟场景、
模型权重或 vLLM 服务。支持对话另需把 Git 仓库中的 V8 资源带到目标机器。

## 安装应用

```bash
unzip TheraSkillAgent-app-offline-ubuntu22.04-x86_64-*.zip -d ~/theraskill-app
cd ~/theraskill-app
sha256sum -c SHA256SUMS
./install_offline.sh
```

安装器把自带 Python 解包到 `~/TheraSkillAgent/.runtime`，运行 `conda-unpack`，
并使用隔离的 `pip --no-index` 从包内 wheelhouse 安装应用和检索依赖。它不读取
目标机的用户 Python 包，不访问网络，也不会更改系统 Python、安装知识或场景。
安装后执行以下命令。

```bash
~/TheraSkillAgent/.runtime/bin/theraskill-agent --project ~/TheraSkillAgent status --json
~/TheraSkillAgent/start_offline.sh --host 0.0.0.0 --port 5176
```

浏览器打开 `http://服务器地址:5176/`。这个启动脚本已复制到安装目录，解压目录可以
在确认安装成功后移走。前台按 Ctrl-C 停止。`/health` 应返回 `status: ok`；只有网页
正常启动还不能证明模型或知识已就绪。服务器允许其他设备访问 5176 时，应把端口限制
在可信网络内。

## 在界面连接已有 vLLM

首次打开首页，在 **模型与连接** 中分别填写 LLM 和 Embedding 的模型名、Base URL、
密钥，以及 Embedding endpoint。点击 **测试当前配置**，两项都显示 `ok` 后点击
**保存配置**，或直接点 **测试通过后保存**。启动工作台不要求模型已连接；对话、生成、
语义索引等任务则需要对应模型服务。已有 vLLM 由服务器自行管理，安装器不会启动它。

不使用网页时，也可编辑安装目录中的本机文件：

```bash
cp ~/TheraSkillAgent/configs/theraskill/providers.local.example.yaml \
   ~/TheraSkillAgent/configs/theraskill/providers.local.yaml
chmod 600 ~/TheraSkillAgent/configs/theraskill/providers.local.yaml
vi ~/TheraSkillAgent/configs/theraskill/providers.local.yaml
```

填写实际模型名和 OpenAI 兼容端点；LLM、embedding 可以是不同服务：

```yaml
active:
  llm: local_llm
  embedding: local_embedding
llm:
  model: 你的LLM模型名
  base_url: http://127.0.0.1:8000/v1
  api_key: ""
embedding:
  model: bge-m3
  base_url: http://127.0.0.1:8081/v1
  endpoint: http://127.0.0.1:8081/v1/embeddings
  api_key: ""
```

```bash
~/TheraSkillAgent/.runtime/bin/theraskill-agent --project ~/TheraSkillAgent provider check --kind llm --live
~/TheraSkillAgent/.runtime/bin/theraskill-agent --project ~/TheraSkillAgent provider check --kind embedding --live
```

如果已有服务开启了 API key 验证，两个 `api_key` 必须填写各自服务实际使用的值；
项目中的模板密钥只是占位符。两个检查都为 `ok` 才表示模型可用。应用只占用一个
网页/API 端口，模型端口由已有 vLLM 提供。

图文操作指南随程序安装到 `~/TheraSkillAgent/docs/user_guide.zh.md` 和
`user_guide.en.md`，配图也在同一个 `docs/images/user-guide/` 目录。

## 配置支持对话与其他资源

将 Git 仓库中的 `resources/` 复制到 `~/TheraSkillAgent/resources/`。先停止前台应用，首次安装执行以下命令。

```bash
cd ~/TheraSkillAgent
(cd resources && sha256sum -c support-v8-rc3.tar.gz.sha256)
mkdir -p data/theraskill
tar -xzkf resources/support-v8-rc3.tar.gz -C data/theraskill
export THERASKILL_V8_DIR="$PWD/data/theraskill/support-v8"
.runtime/bin/python -c 'from domains.theraskill.support_v8 import Library, resource_dir; print(Library(resource_dir()).identity)'
./start_offline.sh
```

应看到 `v8-b9931b6e1360388e`。工作台使用自有知识文件时，通用索引仍需单独构建与启用。情景控制台可手动创建病例。详细步骤见[资源安装](resource_installation.zh.md)和[模拟患者](simulated_patients.zh.md)。
