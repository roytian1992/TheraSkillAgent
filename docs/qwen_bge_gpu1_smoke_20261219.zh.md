# GPU:1 本地模型与联动 smoke

2026-12-19

## 运行环境

- GPU:0 未修改，保留给其他任务。
- GPU:1 同时运行 Qwen3.8-27B 和本地 BGE-M3。
- Qwen 绑定 `127.0.0.1:8002`，BGE-M3 绑定 `127.0.0.1:8081`。
- Qwen 使用 vLLM，单卡张量并行，最大上下文 32,768。
- Qwen 请求开启 thinking，温度为 0。
- 知识资源为 RC2 `support-v8-joint`，资源身份为 `v8-11aaa96b05ae7c83`。

两个接口均已通过健康检查。GPU:1 在两项服务稳定后占用约 72.8 GiB，GPU:0 的占用未发生启动动作引起的变化。

## 两轮真实引擎 smoke

使用本地 Qwen3.8-27B 运行 TheraSkill 引擎，BGE-M3 负责检索，输入是新的开发用教学对话，不进入知识库或训练数据。

| 回合 | 输入意图 | 路由状态 | 返回结果 |
| --- | --- | --- | --- |
| 1 | 把复习任务拆成第一步 | `fresh / start-communication / check` | 生成了三项小步骤，并询问选择的科目 |
| 2 | 明确不想继续练习 | `decline / pause-scope / pause` | 明确停止推进，没有继续给练习建议 |

第一回合耗时约 36.9 秒，第二回合约 23.9 秒。两回合均返回 6 条知识单元，来源索引和知识 SHA-256 一致。

第二回合出现 `skill_step_links_not_returned`。这表示卡片步骤存在候选链接，但最终证据列表没有返回这些链接。系统现在会显式记录该警告，评测时应把它计入证据可用性，而不能把卡片说明当成知识证据。

## 服务目录

GPU:1 的服务目录为 `/project_c20250513/241404044/users/roytian/models/services/qwen38_8002_gpu1_20261219`。其中 `serve.sh` 通过 `CUDA_VISIBLE_DEVICES=1` 启动 Qwen，`run_bge.sh` 启动 BGE-M3。两个服务只监听回环地址。GPU:0 上原有服务没有被停止或改写。

包含本轮修复的安装包和 RC3 私有资源位于 `/project_c20250513/241404044/users/roytian/TheraSkillAgent/artifacts/v8-rc3`。`SHA256SUMS` 已在本机核对通过。

RC3 的默认模型配置已将 Qwen thinking 设为开启，预算为 512 tokens。隔离环境安装 RC3 后，配置解析得到 `Qwen3.8-27B` 与 `{"type":"enabled","budget_tokens":512}`。若某个实验需要关闭 thinking，应在该实验的独立配置中明确记录，不能依赖服务端默认值。

这次 smoke 只验证了本地部署、thinking 请求、结构化路由、状态延续和证据警告。它没有提供心理学有效性、治疗效果或真人迁移证据。

## 同卡并发检查

随后以最多 4 路并发分别请求 Qwen 和 BGE-M3。Qwen 的 4 个短 JSON 请求全部成功，总耗时 3.94 秒。BGE-M3 的 4 个 embedding 请求全部成功，总耗时 0.08 秒。检查结束时 GPU:0 仍为约 47.7 GiB 显存占用，GPU:1 约 73.9 GiB，没有发生显存错误或服务重启。

这个并发结果只代表短输入和较小输出，不代表长会话或高并发生产容量。正式实验仍应设置请求队列、超时、显存告警和失败重试上限。
