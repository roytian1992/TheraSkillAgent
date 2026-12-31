# 双语督导知识与检索索引 · Bilingual supervision resources

## 中文

本目录供心理咨询技能训练与督导研究的本地开发使用。知识和索引两份 ZIP 共享同一个知识源摘要。先[安装应用](../docs/deployment.zh.md)，再按[资源说明](../docs/resource_installation.zh.md)导入并启用。浏览标签无需启动模型。自然语言查询需要匹配的 BGE‑M3 服务。

| 文件 | 内容 |
|---|---|
| `tsa-supervision-zh-en.zip` | 362 条中文督导原则及英文检索描述，647 对双语标签，1,726 个检索别名，1,842 个场景入口 |
| `tsa-supervision-bge-m3.zip` | 2,690 个 1,024 维向量，含原则、英文描述、场景和双语 Skill 入口，附词法检索所需快照 |
| `tsa-simulation-demo-v2.zip` | 独立的虚构练习场景。提供中英文档案，解压前校验，安装后重新打开情景训练即可使用 |
| `*.zip.sha256` | 对应下载文件的完整性校验值 |

原始资料涉及 CPsyCounD、SoulChatCorpus 和 PsyQA。编辑过程把 3,199 条候选材料按用途审阅并汇总，将可用于训练的描述改写为学习者可以观察、询问或检查的会谈行为。源数据集名称仅用于追溯。可检索知识正文由标题和原则构成。场景帮助定位所属原则，不能作为案例证据。两条需要保护复核的原则及各自的场景均在包外。

`configs/theraskill/supervision_core_cards.json` 随应用提供 62 张候选 Skill 卡，计 166 步。208 条原则明确关联 60 张卡中的 82 步。关联关系供选择时参考。检索只返回候选，用户意愿、当前步骤及会谈边界决定后续处理。

这批材料由 Codex 整理，未完成独立专家审核。知识包和索引均为 `development-only`，保留来源与适用范围。包内没有模型权重、应用会话和旧问答文件。

## English

The knowledge and index ZIPs are paired local development resources for psychotherapy training and supervision research. [Install the app](../docs/deployment.en.md), then [add the resources](../docs/resource_installation.en.md). You can browse by tag offline. For natural-language queries, connect the matching BGE-M3 service. Each archive has a SHA‑256 sidecar.

The optional `tsa-simulation-demo-v2.zip` provides one fictional teaching case in both languages. Open Simulation again after installing it.

The knowledge archive contains 362 Chinese principles with English search descriptions, 647 paired tags, 1,726 aliases and 1,842 scenario keys. The BGE‑M3 index provides 2,690 vectors of dimension 1,024. The application supplies 62 candidate Skill cards with 166 steps. Explicit references connect 208 principles to 82 steps in 60 cards. A link does not authorize progression.

The source inventory traces back to CPsyCounD, SoulChatCorpus and PsyQA. Codex reviewed 3,199 candidate materials and wrote statements about observable counseling processes for use in training. Only the principle title and body form a citable passage. Scenario keys aid lookup. Two principles pending safeguarding review and their keys are excluded. Expert review remains pending. These derived resources are marked `development-only`. The archives exclude model weights, application sessions and the earlier question–answer files.
