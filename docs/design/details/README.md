# design/details/ 主题分路由

本目录登记 `axera-qat-mcp` 的详细设计总览与各模块专题详细设计。顶层架构见 [01_axera-qat-mcp_architecture.md](../01_axera-qat-mcp_architecture.md)，项目规则见根 [AGENTS.md](../../../AGENTS.md)，文档总路由见 [docs/README.md](../../README.md)。

**范围**：以 `00` 详细设计总览（C4 Level 3 / 时序图 / OPM 三视图）统一边界与共享对象约定 v1，向下拆分为 SFL 流程引擎与存储、接口规范、AXERA QAT 默认 10 段规格、Prompt 与知识库路由、以及 Gate 两级规则与项目适配检查脚本五份专题详细设计。本目录为独立编号作用域，从 `00` 起排。

2026-11-30 已将本目录的设计与远端 Core 和恢复实现逐项对照。运行证据、首次退回原因及签收结果见[设计符合性审查](../../analysis/01_axera-qat-mcp_design-conformance.md)。

## 文档

| 编号 | 文档 | 用途 | 状态 |
| --- | --- | --- | --- |
| 00 | [axera-qat-mcp 详细设计总览](00_axera-qat-mcp_overview.md) · [HTML](00_axera-qat-mcp_overview.html) | 通过 C4 Level 3 组件图、跨组件运行时时序图与 OPM 对象—过程图统一五份专题详细设计的组件边界、共享对象约定 v1、23 个接口工具命名、状态与失效语义 | 设计稿（2026-11-27 评审仲裁 v1 冻结），已做 Core 与恢复范围的架构对照 |
| 01 | [SFL 流程引擎与状态存储详细设计](01_axera-qat-mcp_sfl-engine.md) · [HTML](01_axera-qat-mcp_sfl-engine.html) | 包布局、Pydantic v2 核心模型、Hybrid 注册加载器、五步闭环与状态迁移、内置 `op`/两阶段异步 `job` 调度、`Run Store` 单事务原子提交、失效传播与 `reconcile` 算法 | 设计稿（2026-11-27 评审修订 v1），Core 流转与恢复已实测，分层及存储另有复核记录 |
| 02 | [Service API、MCP 与 CLI 接口规范](02_axera-qat-mcp_interface-spec.md) · [HTML](02_axera-qat-mcp_interface-spec.html) | `Python Service API` / `MCP Server` / `CLI (ax_qat)` 进程内复用与通道权限校验、统一 `ServiceResponse`/`ErrorDetail`、23 个 `<resource>.<action>` 工具规范（含 `rule.*` 与 `stage.refresh`）、分层错误码封闭集与 CLI 退出码 | 设计稿（2026-11-27 评审修订 v1），已有 CLI、Python 与 stdio MCP 的实现和复测记录 |
| 03 | [AXERA QAT 默认阶段规格详细设计](03_axera-qat-mcp_qat-stages.md) · [HTML](03_axera-qat-mcp_qat-stages.html) | 基于 `devhost` 四仓源码核对的默认 10 段 `snake_case` `StageSpec`（`S0`–`S9` 简写）、任务组切分、真实产物与两步哈希绑定、`external_intake` 路径、挂载 `rule_id` 及 `on_fail` 回退/失效矩阵 | 设计稿（2026-11-27 评审修订 v1，已完成四仓静态源码核对），S0–S7 已用 YOLO26n 实测，S8 编译与 S9 板测待测 |
| 04 | [Harness 风格知识库与 Prompt 装配详细设计](04_axera-qat-mcp_knowledge-prompt.md) · [HTML](04_axera-qat-mcp_knowledge-prompt.html) | 本地 Markdown front-matter 文档层 + 轻量 YAML/JSON 图谱层、`Knowledge Router` 确定性检索与防越权红线、`Prompt Assembler` / `TaskPack` / 不可变快照与 6 维 `deps_fingerprint` 刷新机制 | 设计稿（2026-11-27 评审修订 v1），已实测静态知识与任务快照，图谱待后续触发 |
| 05 | [Gate 两级规则与项目适配检查脚本详细设计](05_axera-qat-mcp_gate-rules.md) · [HTML](05_axera-qat-mcp_gate-rules.html) | 语法级通用内置规则 + LLM 生成项目适配检查脚本的受控目录/生命周期/`rsv1:` 规则集版本/统一执行协议/五重防“自我放行”治理、语义级 rubric 与 `stage.confirm` / `stage.waive` 聚合规则 | 设计稿（2026-11-27 评审修订 v1，已核对 `AXERA_QUANT_SPEC` 等源码），已实测内置规则与人工处置，项目脚本治理待后续触发 |

## 维护

- 新建文档取本目录已用最大编号加一（当前为 `05`，下一篇是 `06`），命名遵循 `NN_axera-qat-mcp_<subtopic>.md`。
- 新增、删除、移动或重命名后同步本页、[docs/design/README.md](../README.md) 与 [docs/README.md](../../README.md)，不保留失效条目。
- 已有同名 HTML 阅读版时在条目内补链接；图表资产放本目录 `assets/<文档名>/`。
