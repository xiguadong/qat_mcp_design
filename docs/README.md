# docs/ 文档总路由

本页是 `axera-qat-mcp` 的文档总路由与唯一逐篇登记入口，按主题登记文档用途、状态与链接。规则见根目录 [AGENTS.md](../AGENTS.md)；源码开发与验证在 `devhost:~/workspace/axera-qat-mcp` 完成。

## 约定文件

| 文件 | 内容 |
| --- | --- |
| [AGENTS.md](../AGENTS.md) | 项目与文档约定：工作位置、目录与主题、命名与编号、路由、内容规范、HTML 阅读版、cache 与远端操作 |
| [design/README.md](design/README.md) | `design/` 主题分路由 |
| [design/details/README.md](design/details/README.md) | `design/details/` 详细设计分路由 |
| [process/README.md](process/README.md) | `process/` 推进与验收分路由 |
| [analysis/README.md](analysis/README.md) | `analysis/` 主题分路由 |
| [scripts/audit_docs.py](../scripts/audit_docs.py) | 编号、路由登记、链接与 HTML 同步检查（只读，有 error 时退出码 1） |

## design

需求、方案与设计决策。

| 编号 | 文档 | 用途 | 状态 |
| --- | --- | --- | --- |
| 00 | [axera-qat-mcp 需求说明](design/00_axera-qat-mcp_requirements.md) | 项目定位与目标、SFL 术语、使用场景及流程/接口/知识库基础需求 | 需求草案（已追加 10 段细化状态说明） |
| 01 | [axera-qat-mcp 架构设计](design/01_axera-qat-mcp_architecture.md) · [HTML](design/01_axera-qat-mcp_architecture.html) | 参与角色、四层模块架构、三角色流程与两张图、阶段闭环与下发粒度、核心数据模型与存储规则、接口能力面与故障恢复策略 | 设计稿（2026-11-26 同步工具命名细化说明），已做 Core 与恢复范围的架构对照 |
| details/00 | [axera-qat-mcp 详细设计总览](design/details/00_axera-qat-mcp_overview.md) · [HTML](design/details/00_axera-qat-mcp_overview.html) | 以 C4 Level 3、时序图与 OPM 三视图统一五份专题详细设计的组件边界、共享对象约定 v1、23 个工具命名、状态与失效语义 | 设计稿（2026-11-27 评审仲裁 v1 冻结），已做 Core 与恢复范围的架构对照 |
| details/01 | [SFL 流程引擎与状态存储详细设计](design/details/01_axera-qat-mcp_sfl-engine.md) · [HTML](design/details/01_axera-qat-mcp_sfl-engine.html) | 包布局、Pydantic v2 模型、Hybrid 注册框架、状态机、内置 `op`/两阶段异步 `job`、`Run Store` 单事务提交与 `reconcile` 算法 | 设计稿（2026-11-27 评审修订 v1），Core 流转与恢复已实测，分层及存储另有复核记录 |
| details/02 | [Service API、MCP 与 CLI 接口规范](design/details/02_axera-qat-mcp_interface-spec.md) · [HTML](design/details/02_axera-qat-mcp_interface-spec.html) | `Python Service API` / MCP / CLI 接口、通道权限校验、统一信封、23 工具规范（含 `rule.*` 与 `stage.refresh`）、分层错误码封闭集与退出码 | 设计稿（2026-11-27 评审修订 v1），已有 CLI、Python 与 stdio MCP 的实现和复测记录 |
| details/03 | [AXERA QAT 默认阶段规格详细设计](design/details/03_axera-qat-mcp_qat-stages.md) · [HTML](design/details/03_axera-qat-mcp_qat-stages.html) | 基于 `devhost` 四仓源码核对的默认 10 段 `snake_case` `StageSpec`、产物与两步哈希绑定、`external_intake` 路径、挂载规则及回退矩阵 | 设计稿（2026-11-27 评审修订 v1），S0–S7 已用 YOLO26n 实测，S8 编译与 S9 板测待测 |
| details/04 | [Harness 风格知识库与 Prompt 装配详细设计](design/details/04_axera-qat-mcp_knowledge-prompt.md) · [HTML](design/details/04_axera-qat-mcp_knowledge-prompt.html) | 本地文档 + 轻量图谱知识库、确定性检索与防越权红线、`Prompt Assembler` / `TaskPack` / 不可变快照与 6 维 `deps_fingerprint` 刷新 | 设计稿（2026-11-27 评审修订 v1），已实测静态知识与任务快照，图谱待后续触发 |
| details/05 | [Gate 两级规则与项目适配检查脚本详细设计](design/details/05_axera-qat-mcp_gate-rules.md) · [HTML](design/details/05_axera-qat-mcp_gate-rules.html) | 语法级通用规则 + LLM 生成项目适配脚本目录/`rsv1:` 版本/执行协议/防“自我放行”治理、语义级 rubric 与聚合真值表 | 设计稿（2026-11-27 评审修订 v1），已实测内置规则与人工处置，项目脚本治理待后续触发 |

## process

项目推进计划、MVP 裁剪边界与阶段验收目标。

| 编号 | 文档 | 用途 | 状态 |
| --- | --- | --- | --- |
| 00 | [axera-qat-mcp 项目推进计划](process/00_axera-qat-mcp_plan.md) | `M0`–`M3` 推进顺序、实施与验收安排，以及面向人的运行报告待办 | M0–M2 各 5 项已通过，板测待设备指定（2026-11-30） |
| 01 | [axera-qat-mcp 阶段验收目标](process/01_axera-qat-mcp_acceptance.md) | `L1`–`L4` 验收分级口径、验收靶子基线、`M0`–`M3` 客观过关用例表、首期封顶边界与验收回填记录表 | M0–M2 共 15 项已通过，含 Core 数值、恢复实跑和退回记录（2026-11-30） |

## analysis

调研、评审、兼容性 / 性能分析与实验记录。

| 编号 | 文档 | 用途 | 状态 |
| --- | --- | --- | --- |
| 00 | [AXERA-TECH QAT 相关仓库调研](analysis/00_axera-qat_repository-survey.md) · [HTML](analysis/00_axera-qat_repository-survey.html) | AXERA-TECH 组织内 QAT 相关仓库的定位、技术路线、精度证据、代码血缘与未验证项 | 调研完成（2026-11-06），论文格式润色版 |
| 01 | [Core 与恢复流程的设计符合性审查](analysis/01_axera-qat-mcp_design-conformance.md) · [HTML](analysis/01_axera-qat-mcp_design-conformance.html) | 按设计条款查阅默认入口、分层、任务快照、交付门禁及接手实测 | Core 与恢复已通过返工复验，含公开范围与旧运行接手实测（2026-11-30） |

## 其它主题

| 目录 | 内容 | 当前状态 |
| --- | --- | --- |
| [models/](models/) | 模型结构、权重、形状、数据流和推理流程 | 预留，尚无文档 |
| [templates/](templates/) | 可复用的文档骨架 | 预留，尚无模板 |

`models/`、`templates/` 目前只有 `.gitkeep`；落地首篇文档时同时建立该目录的 `README.md` 分路由并在此登记。

## 维护

- 新增文档按 [AGENTS.md](../AGENTS.md) 分配编号，落盘后在同一次改动中登记本页与对应主题分路由，说明用途、阅读场景与状态。
- Markdown 是正文来源；已有同名 HTML 阅读版时在同一条目补链接，正文更新后重新渲染并核对 SHA-256。
- 文档删除、移动或重命名后同步修正两处路由与相对链接，不保留失效条目。
- 本页、`AGENTS.md`、各 `README.md` 与 `.gitkeep` 不参与编号；约定文件只维护 Markdown。
