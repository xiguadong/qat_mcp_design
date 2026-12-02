# design/ 主题分路由

本目录登记 `axera-qat-mcp` 的需求、方案与设计决策文档。规则见根 [AGENTS.md](../../AGENTS.md)，总路由见 [docs/README.md](../README.md)。

**范围**：项目定位与边界、SFL 阶段模型、新仓库接入流程、验收与回退规则、接口与模块划分。不含具体实验记录与调研证据，后者在 [analysis/](../analysis/README.md)。

2026-11-30 已将本目录的设计与远端 Core 和恢复实现逐项对照。运行证据、首次退回原因及签收结果见[设计符合性审查](../analysis/01_axera-qat-mcp_design-conformance.md)。

## 文档

| 编号 | 文档 | 用途 | 状态 |
| --- | --- | --- | --- |
| 00 | [axera-qat-mcp 需求说明](00_axera-qat-mcp_requirements.md) | 项目定位与目标、SFL 术语、使用场景及流程/接口/知识库基础需求 | 需求草案（已追加 10 段细化状态说明） |
| 01 | [axera-qat-mcp 架构设计](01_axera-qat-mcp_architecture.md) · [HTML](01_axera-qat-mcp_architecture.html) | 参与角色、四层模块架构、三角色流程与两张图、阶段闭环与下发粒度、核心数据模型与存储规则、接口能力面与故障恢复策略 | 设计稿（2026-11-26 同步工具命名细化说明），已做 Core 与恢复范围的架构对照 |

## 子目录：详细设计（`details/`）

详细设计放在独立编号子目录 [details/](details/README.md) 中，由 `00` 总览统一约束五份模块专题详设：

| 编号 | 文档 | 用途 | 状态 |
| --- | --- | --- | --- |
| 00 | [axera-qat-mcp 详细设计总览](details/00_axera-qat-mcp_overview.md) · [HTML](details/00_axera-qat-mcp_overview.html) | C4 Level 3 组件图、跨组件运行时时序图与 OPM 对象—过程图统一五份专题详细设计的组件边界、共享对象约定 v1、23 个工具命名、状态与失效语义 | 设计稿（2026-11-27 评审仲裁 v1 冻结），已做 Core 与恢复范围的架构对照 |
| 01 | [SFL 流程引擎与状态存储详细设计](details/01_axera-qat-mcp_sfl-engine.md) · [HTML](details/01_axera-qat-mcp_sfl-engine.html) | 包布局、Pydantic v2 模型、Hybrid 注册框架、状态机、内置 `op`/两阶段异步 `job`、`Run Store` 单事务提交与 `reconcile` 算法 | 设计稿（2026-11-27 评审修订 v1），Core 流转与恢复已实测，分层及存储另有复核记录 |
| 02 | [Service API、MCP 与 CLI 接口规范](details/02_axera-qat-mcp_interface-spec.md) · [HTML](details/02_axera-qat-mcp_interface-spec.html) | `Python Service API` / MCP / CLI 接口、通道权限校验、统一信封、23 工具规范（含 `rule.*` 与 `stage.refresh`）、分层错误码封闭集与退出码 | 设计稿（2026-11-27 评审修订 v1），已有 CLI、Python 与 stdio MCP 的实现和复测记录 |
| 03 | [AXERA QAT 默认阶段规格详细设计](details/03_axera-qat-mcp_qat-stages.md) · [HTML](details/03_axera-qat-mcp_qat-stages.html) | 基于 `devhost` 四仓源码核对的默认 10 段 `snake_case` `StageSpec`、产物与两步哈希绑定、`external_intake` 路径、挂载规则及回退矩阵 | 设计稿（2026-11-27 评审修订 v1），S0–S7 已用 YOLO26n 实测，S8 编译与 S9 板测待测 |
| 04 | [Harness 风格知识库与 Prompt 装配详细设计](details/04_axera-qat-mcp_knowledge-prompt.md) · [HTML](details/04_axera-qat-mcp_knowledge-prompt.html) | 本地文档 + 轻量图谱知识库、确定性检索与防越权红线、`Prompt Assembler` / `TaskPack` / 不可变快照与 6 维 `deps_fingerprint` 刷新 | 设计稿（2026-11-27 评审修订 v1），已实测静态知识与任务快照，图谱待后续触发 |
| 05 | [Gate 两级规则与项目适配检查脚本详细设计](details/05_axera-qat-mcp_gate-rules.md) · [HTML](details/05_axera-qat-mcp_gate-rules.html) | 语法级通用规则 + LLM 生成项目适配脚本目录/`rsv1:` 版本/执行协议/防“自我放行”治理、语义级 rubric 与聚合真值表 | 设计稿（2026-11-27 评审修订 v1），已实测内置规则与人工处置，项目脚本治理待后续触发 |

## 维护

- 新建本目录文档取已用最大编号加一（含已删除的 `02`，本目录下一篇为 `03`）；`details/` 独立编号，见 [details/README.md](details/README.md)。
- 新增、删除、移动或重命名后同步本页与 [docs/README.md](../README.md)，不保留失效条目。
- 已有同名 HTML 阅读版时在条目内补链接。
