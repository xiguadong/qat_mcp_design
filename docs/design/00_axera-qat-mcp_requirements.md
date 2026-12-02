# axera-qat-mcp 需求说明

## 1. 背景与目标

AXERA 的 QAT 交付链路分散在四个仓库里：量化器与 annotator 在 [QAT.axera](https://github.com/AXERA-TECH/QAT.axera)，任务适配与部署验收在 [QAT.Ultralytics](https://github.com/AXERA-TECH/QAT.Ultralytics)，配置 schema 在两处各自演进，QDQ 符合性规则在 [AXERA_QUANT_SPEC](https://github.com/AXERA-TECH/AXERA_QUANT_SPEC)。调研结论是：**这套东西能用，但每接一个新模型都要重新读一遍源码、猜一遍字段、试一遍位宽**（调研 4.1 节）。

本项目要做的是把这部分经验固化成"其他项目可以直接接入"的东西。目标有三条：

1. 新仓库接入 AXERA QAT 时，有确定的阶段划分和逐段验收规则，不靠"跑一下看看"；
2. 已接入仓库出问题时，能按症状定位到某一段并给出回退建议，而不是整体重跑；
3. 接入过程的状态对人和 agent 都可读、可重建，换一个 agent 接手不需要对话历史。



### 2 术语

本文统一使用 SFL 术语，与笔记中的简写对应：

| 术语 | 含义 | 本文位置 |
| --- | --- | --- |
| SFL | stage flow controller，流程控制器 |
| stage | 流程阶段 |
| subflow | stage 内的步骤序列 |
| checkpoint | stage 出口校验点 | 
| syntactic rule | 语法级规则，可机械判定（schema、位宽枚举、节点存在性） | 
| semantic rule | 语义级规则，需理解模型语义（pattern 归属、精度是否达标、口径是否一致） | 
| context | 阶段状态记录 |
| controller | 推进与回退的决策逻辑 |

## 3. 使用场景

| 场景 | 使用者动作 | 依赖能力 |
| --- | --- | --- |
| 新模型接入 | 读 playbook → 看图 → 写配置 → 交项目脚本训练 → 验收导出物 | 阶段规则、`inspect_onnx`、`lint_quant_config`、作业编排 |
| 精度掉点排查 | 定位偏差层 → 对照坑库 → 调 regional 切分 | 归因工具、坑库、`plan_regions` |
| 交付前合规 | 检查 QDQ 合规 → 生成转换配置 | `verify_quantonnx`、`gen_pulsar2_config` |
| 换 agent 接手 | 读状态 → 确认证据 → 继续当前段 | 状态文件、`reconcile` |

## 4. 需求说明

### 流程需求

- Stage 需要记录 subflow 以及 checkpoints
- Stage 可由开发者自行注册
- Subflow 可由开发者自行注册
- Stage 默认有9种类型
  > 状态说明（2026-11-26）：后续架构与详细设计总览已将默认阶段细化为 10 个 `snake_case` 阶段实例（8 个核心段 + 2 个 external 段，术语简写 `S0`–`S9`），并区分为 `stage_kind`（`core` / `external` / `custom`）与阶段实例，详见 [00_axera-qat-mcp_overview.md](details/00_axera-qat-mcp_overview.md)。
- 由 SFLContext 管理 QAT 过程中的上下文信息
  - SFLContext 需要记录一次 QAT 的过程中 包含了几个Stage
  - SFLContext 需要支持导出状态文件与加载，具体需求见接口需求
  - SFLContext 需要记录QAT过程中当前处于哪个Stage
  
  

### 接口需求

- axera-qat-mcp 需要提供 cli 接口与python 形式api接口
  - 例如 ax_qat init / update / check / export / resume 等
- 状态上下文信息在运行时记录与内存中，由SFLContext 保存
- 进展/状态/临时产物等信息需要保存到本地，按照规则保存;


### 知识库说明

- 需要一个知识库，来让subflow推进
- 知识库有文档以及知识图谱两种形态

