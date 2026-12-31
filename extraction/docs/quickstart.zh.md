# 抽取脚本的输入与模型配置

先按[抽取工具说明](../README.zh.md)进入仓库内的 `extraction/` 并激活环境。示例使用随源码提供的短文本。自有数据放在独立目录，单文件使用 `--source`，数据集脚本按各自的 `--source-root` 设置。

## 预览计划

```bash
python scripts/run_dynamic_extraction.py \
  --source examples/input/cpsycoune_demo.json \
  --goal "抽取支持者回应策略" \
  --plan-output work/response_strategy.plan.json \
  --dry-run
```

查看 `work/response_strategy.plan.json` 中的目标、字段和证据规则。预览使用本地模板。若需要模型提出字段，可在配置后选择 `--planner model`。两种计划都需先检查。

## 连接模型

将 `MODEL_CONFIG` 设为仓库外自选的配置文件绝对路径。首次配置时将模板复制到该位置，保留已有配置。

```bash
(umask 077 && cp -n configs/model_config.yaml "${MODEL_CONFIG:?请先指定本地配置文件的绝对路径}")
```

在仅本人可读的本地副本中填写 `model.name`、`model.base_url` 和 `model.api_key`。独立脚本直接读取 `api_key`，仅设置模板中的 `api_key_env` 无法满足此项检查。请将含密钥的副本保留在仓库外。脚本通过 `--model-config "$MODEL_CONFIG"` 使用副本。工作台模型设置单独保存在应用工作区内。

## 检查候选

按[动态抽取说明](dynamic_extraction.zh.md)检查候选结构、原文证据和失败清单。小样本通过后再扩大范围。整理后的材料需经审核才能用于构建索引，已启用版本的替换流程见[知识与索引](../../docs/knowledge_and_indexes.zh.md)。
