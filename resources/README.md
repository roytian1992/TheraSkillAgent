# Support V8 RC3 · 支持对话示例与技能卡

The archive contains a Chinese response example collection, 62 research Skill cards, matching rules and 3,261 precomputed 1,024-dimensional BGE-M3 vectors. The runtime files preserve the original RC3 order and hashes. Model weights, provider settings, conversations with users of the app and the historical general index are excluded.

压缩包包含中文回应示例、62 张研究用 Skill 卡、匹配规则和 3,261 个 1,024 维 BGE-M3 向量。运行时五个文件与原 RC3 逐字节一致。模型权重、服务配置、应用用户会话和历史通用索引均不在包中。

## Install · 安装

Run from the repository root on a new installation. Set `THERASKILL_V8_DIR` in the process that starts the app. For a standalone download place the archive and its SHA-256 file together under `resources/`. On macOS use `shasum -a 256 -c` for the verification step.

首次安装时从仓库根目录执行。单独下载时，把压缩包和同名校验文件放在 `resources/` 下。macOS 可用 `shasum -a 256 -c` 校验。已有资源时选择新的空目录解压，在启动服务的进程中指定资源路径并重启。

```bash
(cd resources && sha256sum -c support-v8-rc3.tar.gz.sha256)
mkdir -p data/theraskill
tar -xzkf resources/support-v8-rc3.tar.gz -C data/theraskill
export THERASKILL_V8_DIR="$PWD/data/theraskill/support-v8"
python -c 'from domains.theraskill.support_v8 import Library, resource_dir; lib = Library(resource_dir()); print(lib.identity, len(lib.docs), len(lib.cards), lib.matrix.shape)'
```

Expected output after installing TheraSkillAgent · 安装应用后的预期输出

```text
v8-b9931b6e1360388e 3199 62 (3261, 1024)
```

The check is offline. Support retrieval uses the local BGE-M3 query service at `http://127.0.0.1:8081/v1/embeddings`. Configure the response model separately. General workbench indexes and simulation packages have their own installation paths.

上述校验无需联网。实际检索使用本地 BGE-M3 查询服务，生成回答还需要单独配置 LLM。工作台通用索引和模拟场景分别管理。支持对话不需要重新构建这批向量。

## Content and provenance · 内容与来源

| Source / 来源 | Examples / 示例 | Both turns match source / 两段均与来源一致 | Identifier cleanup only / 仅清理称呼等 | Edited reply / 改写回应 |
|---|---:|---:|---:|---:|
| [CPsyCounD](https://github.com/CAS-SIAT-XinHai/CPsyCoun) · Zhang et al., 2024 | 2,045 | 1,668 | 41 | 336 |
| [SoulChatCorpus](https://github.com/scutcyr/SoulChat) · Chen et al., 2023 | 611 | 538 | 0 | 73 |
| [PsyQA](https://github.com/thu-coai/PsyQA) · Sun et al., 2021 | 543 | 261 | 0 | 282 |
| Total / 合计 | 3,199 | 2,467 | 41 | 691 |

Each `retrieval_text` pairs a prompt with a response. Comparison uses the source question and answer or the corresponding dialogue turns, excluding speaker labels and outer line whitespace. All 3,199 prompts match the review inputs. Among the replies, 2,508 passed model screening unchanged, 635 are rewritten drafts and 56 are revisions. Selection and annotation alone do not establish independent principles or clinical validity.

每条 `retrieval_text` 由输入和回应组成。比较对象为原始问题和回答，或对应的说话人正文，去掉角色标签与行边空白。所有输入沿用审阅材料。回应中有 2,508 条经模型筛选沿用，635 条为改写草稿，56 条为局部修订。条数按示例统计，不能解释为独立的心理学原理或临床验证结果。

- `scene` appears on 2,366 examples and `move` on 2,966. Both contribute to ranking. 2,230 have both tags and 97 have neither. Some moves are editor-assigned, others use text patterns.
- 2,366 条带场景标签，2,966 条带动作标签，2,230 条两者都有，97 条两者都没有。动作来自编辑指定或模式匹配，标签参与排序。
- The cards specify entry, skip, step, exit and repair guidance. Of 166 steps, 155 link to 169 distinct examples across 569 candidate links. The runtime proposes a step. A link does not establish that an intervention occurred.
- 卡片包含进入、跳过、具体步骤、退出和修复条件。166 个步骤中有 155 个步骤关联候选示例，569 个链接去重后涉及 169 条示例。候选链接用于检索，不能证明实际执行了干预。

## Source notes · 来源说明

CPsyCounD is attributed to the CPsyCoun authors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include selection, removal of some identifiers, annotation and response editing as detailed above. For SoulChatCorpus and PsyQA consult the linked source projects and their usage terms. Per-row `license` strings reflect the ingestion metadata. The code license covers the software. Dataset terms remain separate.

CPsyCounD 来源及修改类型见上表。SoulChatCorpus 与 PsyQA 的使用说明见各自源项目。记录中的 `license` 保留导入时的元数据。仓库软件许可与各数据来源条款分别适用。
