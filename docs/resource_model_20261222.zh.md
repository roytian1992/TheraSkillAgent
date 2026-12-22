# 知识索引与 Simulation 场景资源的区别

## 知识链路

知识 JSONL 或知识包是源材料。工作台中的“构建可检索版本”会把源材料构建成一个候选 Index，检索方式可以是关键词或 BGE-M3 语义与关键词混合。构建完成后还要执行验证、行为比较和启用。Build 不会自动替换当前使用的版本。

因此，`Index` 在首页就绪检查中指知识库的可检索索引，不是原始知识文件，也不是 Simulation 场景包。

## Simulation 链路

Simulation 有两类功能。

1. 场景控制台可以构建单个患者/训练场景，也可以按课程目标批量生成场景。生成结果会经过质量检查和人工审核，审核通过后才能保存为课程或用于训练。
2. 已整理好的场景包可以作为独立 simulation resource 安装。它包含 `scenarios/scenario_registry.jsonl` 以及患者、案例和其他场景素材。场景包不会创建知识 Index，也不会替换知识库。

## 当前审计中的具体含义

本轮使用的是隔离的 `HERMES_HOME`，里面没有预装通用知识 Index 和 simulation 场景包，所以 readiness 显示它们未启用。这只说明测试目录没有安装资源，不代表 Build 或场景生成能力不存在。RC3 的 Support Assistant 资源通过独立的 `THERASKILL_V8_DIR` 配置，因而可以单独工作。

