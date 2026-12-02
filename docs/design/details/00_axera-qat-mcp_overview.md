# axera-qat-mcp 详细设计总览

> 本文档位于 `docs/design/details/`，上承 [00_axera-qat-mcp_requirements.md](../00_axera-qat-mcp_requirements.md) 与 [01_axera-qat-mcp_architecture.md](../01_axera-qat-mcp_architecture.md)，下启 5 份专题详细设计，通过 **C4 Level 3 组件图**、**跨组件运行时时序图** 与 **OPM 对象—过程生命周期图** 三个互补视角统一各专题边界、共享对象约定（v0）、接口命名与关键运行语义，作为并行撰写各专题详细设计的对齐基线。

## 1. 详细设计文档分工与需求追溯

### 1.1 五份专题详细设计边界

`docs/design/details/` 采用独立编号空间：`00` 为本总览，其余 5 份专题详细设计按模块解耦边界拆分：

| 规划编号 | 规划文件名 | 负责范围 | 对外提供的设计约定 | 明确不越界编写 |
| --- | --- | --- | --- | --- |
| `01` | `01_axera-qat-mcp_sfl-engine.md` | 编排引擎、通用框架与存储底座（`SFL Flow Engine`、`Built-in Step & Job Manager`、`Run Store`、通用 `Registry` 框架、通用 `Gate & Reconcile` 执行与核验框架） | Pydantic v2 核心模型与包布局、阶段五步闭环与合法流转表、Hybrid 注册/加载/校验 API、单事务提交机制与 `reconcile` 核验算法 | MCP/CLI 传输细节、具体 AXERA QAT 业务阶段清单、具体 Gate 规则与脚本规范、Prompt 模板与知识图谱内容 |
| `02` | `02_axera-qat-mcp_interface-spec.md` | 接口适配与服务入口（`Python Service API`、`MCP Server`、`CLI ax_qat`） | `<resource>.<action>` 工具全集、统一 `ServiceResponse` / `ErrorDetail` 信封与错误码枚举、通道权限校验（如拦截 MCP 调 `stage.waive`）、JSON Schema 导出约定、CLI 子命令与退出码 | 状态机内部流转实现、原子写/日志重放细节、具体阶段与 Gate 规则校验逻辑 |
| `03` | `03_axera-qat-mcp_qat-stages.md` | AXERA QAT 业务域 10 段流程规格（默认 10 段规格文件、阶段步骤与产物绑定、回退目标映射） | 10 个默认 `snake_case` 阶段规格（含 `S0`–`S9` 简写对照）、每段 subflow/任务组切分、基于源码核对的真实产物清单与哈希绑定、每段挂载的 `rule_id` 清单及回退目标表 | 通用引擎状态机、`Registry` 加载器与 `reconcile` 算法、通用/适配 Gate 脚本执行规范、MCP/CLI 协议封装、知识库底层检索 |
| `04` | `04_axera-qat-mcp_knowledge-prompt.md` | 知识库与引导装配（`Prompt Assembler`、`Knowledge Router`） | Harness 风格本地双形态知识库（front-matter Markdown + 轻量 YAML/JSON 图谱）、路由查询与 `kb_refs` 锚点格式、Prompt 模板结构、`TaskPack` 内容装配、快照留痕与 `stale` 判定 | `Registry` 加载与管理、通用状态持久化、任何影响 gate 真值的判定逻辑 |
| `05` | `05_axera-qat-mcp_gate-rules.md` | Gate 规则体系与项目适配检查脚本（语法级通用规则库、LLM 生成的项目适配检查脚本机制、语义级 rubric 与人工确认规范） | 两级规则分层（语法级：通用内置函数/CLI + 项目适配脚本；语义级：rubric 与 `stage.confirm`）；LLM 生成项目适配脚本的受控目录布局、统一执行协议、SHA-256 冻结、防“自我放行”审核与 `rule_set_version` 变更传播机制 | 通用状态机与 `Run Store` 实现、MCP/CLI 协议封装、10 段完整阶段拓扑编排、知识库检索实现 |

> 共享框架切分说明：`Stage & Subflow Registry` 由 `01`（通用加载器与注册 API）与 `03`（默认 10 段规格文件）协同；`Gate & Reconcile Engine` 由 `01`（通用执行框架、唯一落盘提交与 `reconcile` 算法）、`03`（每段挂载哪些 `rule_id` 及 `on_fail` 回退目标）与 `05`（语法级通用/LLM 项目适配规则规范、语义级 rubric 与防自我放行机制）协同；`04` 不拥有 `Registry`。

### 1.2 上位需求追溯

| 上位需求（[00_requirements](../00_axera-qat-mcp_requirements.md)） | 本总览承接位置 | 承接专题详设 |
| --- | --- | --- |
| 流程需求：Stage 记录 subflow/checkpoints、开发者可自行注册 Stage/Subflow、默认阶段、`SFLContext` 管理上下文与导出加载 | §2、`§4`、`§5.1`、`§5.2`、`§5.3` | `01`（引擎/上下文/注册框架）、`03`（默认 10 段规格）、`05`（两级 Gate 规则与适配脚本） |
| 接口需求：提供 CLI（`ax_qat`）与 Python API（及架构增补的 MCP）、运行时维护 `SFLContext` 并按规则落盘状态与产物 | §2、`§3`、`§5.1` | `02`（API/MCP/CLI）、`01`（状态落盘） |
| 知识库需求：通过文档与知识图谱双形态知识库驱动 subflow 推进 | §2、`§4`、`§5.4` | `04`（本地双形态知识库与 Prompt 装配） |

## 2. 静态组件架构（C4 Level 3）

C4 Level 3 图展示单个 `AxeraQatMCP Service` 容器（单一 Python 包/进程）内部的全部核心组件、外部调用者、外部工具链与持久化存储边界，并明确**单一事务提交者**边界与组件到 `01`–`04` 的归属。

![AxeraQatMCP C4 Level 3 Component Architecture](assets/00_axera-qat-mcp_overview/c4-level3/diagram.svg)

读图约定：

- 左侧外部调用者（中性灰）统一汇聚到 `Python Service API`：`AI Agents` 经 `MCP Server`，`Human / CI` 经 `CLI (ax_qat)`，`Python Callers` 经进程内调用；不采用 `MCP Server` 通过子进程调用 `CLI`。
- **代码理解与执行边界（MCP 无 LLM 能力）**：仅有容器外的 `AI Agents` 负责阅读目标仓库模型源码、调整配置并运行训练/导出脚本（`AI Agents → User Target Repo`）。`Prompt Assembler` **不访问 `User Target Repo`**，只基于 `SFLContext` 归一化元数据、模板与 `Knowledge Router` 命中的经验文档组装任务包；`Run Store` 对 `User Target Repo` 仅做确定性只读校验（读取 `git HEAD` 基线与核验脚本 `sha256`）。
- **容器内组件着色图例仅适用于 `AxeraQatMCP Service` 边界内部**：蓝色 = `02`，青色 = `01`，琥珀色 = `01 / 03`（框架归 `01`、规格与规则归 `03`），紫色 = `04`。右侧 `Stage Spec Files (03)` 是供 `Registry` 加载的本地声明式阶段规格文件（支持包内默认与用户覆盖），声明 10 段拓扑、任务组切分、预期产物、规则与回退目标，而非独立外部服务。
- **单一事务提交者（Single Transaction Committer）**：`SFL Flow Engine` 是唯一面向 `Run Store (SSOT)` 发起写入提交的组件。`Gate & Reconcile Engine`、`Prompt Assembler`、`Step & Job Manager` 仅返回计算结果、快照内容或作业事件，统一由 `SFL Flow Engine` 经 `Run Store` 原子落盘，避免各组件各自写盘导致 `SFLContext`、`journal` 与子文件脱节。
- 虚线箭头表示只读查询、配置加载、哈希核验或参考读取，实线箭头表示控制流或写入。

图源：[view.yaml](assets/00_axera-qat-mcp_overview/c4-level3/view.yaml)、[manifest.json](assets/00_axera-qat-mcp_overview/c4-level3/manifest.json)。

| 组件 | 归属详设 | 关键职责与边界 |
| --- | --- | --- |
| `MCP Server` / `CLI (ax_qat)` | `02` | 轻量适配层，仅做协议/参数转换、通道标识注入与输出格式化，不包含业务逻辑 |
| `Python Service API` | `02` | 统一进程内服务入口；负责入参 Pydantic 校验、调用通道权限校验（本地单机部署无网络鉴权）并封装统一 `ServiceResponse` |
| `SFL Flow Engine` | `01` | 唯一状态机、流转裁决器与事务提交者；控制五步闭环，统一经 `Run Store` 提交权威状态 |
| `Built-in Step & Job Manager` | `01` | 执行内置确定性步骤（`op`）；启动、轮询、取消并回报脱离 session 的异步作业（`job`）事件 |
| `Run Store (SSOT)` | `01` | 封装 `.axq/` 目录读写、Pydantic 序列化、原子写、`journal.ndjson` 追加、派生 `STATE.md` 折叠与乐观并发 `revision` 检查 |
| `Stage & Subflow Registry` | `01`（框架）/ `03`（默认规格） | 混合模式：三层加载并校验声明式阶段规格，按 `handler_id` 绑定 Python 步骤与规则函数 |
| `Gate & Reconcile Engine` | `01`（框架/核验）/ `03`（阶段挂载）/ `05`（规则与适配脚本规范） | 执行单步语法 lint、段末语法/语义规则求值与磁盘一致性核验，返回结构化 `RuleResult` / `GateVerdict`；调用通用校验工具（如 `AXERA_QUANT_SPEC`）及受控项目适配检查脚本 |
| `Prompt Assembler` / `Knowledge Router` | `04` | 基于本地 Markdown + YAML/JSON 图谱检索参考经验，生成 `TaskPack` 与快照内容；结果标注 `advisory: true`，不参与 gate 真值判定 |

## 3. 跨组件运行时交互（Sequence）与接口基线

时序图将最左侧留给 **`Target Repo & Local Env`** 与 **`AI Agent / CLI (Primary Executor)`**，直观体现系统的真实分工：**大部分重型 QAT 工程任务（读模型代码、拆分给子 Agents、写量化配置、跑 PTQ/QAT 训练与 ONNX 导出、遇错排查返工、补齐缺失证据）均由 Agent 在本地环境完成**；右侧 MCP 仅负责按 `StageSpec` 装配任务包、执行确定性规则校验、管理作业句柄与原子记账。

![AxeraQatMCP Cross-Component Runtime Sequence](assets/00_axera-qat-mcp_overview/sequence/diagram.svg)

读图约定：

- 8 条生命线左侧 2 列为 Agent 侧执行环境与执行主体，右侧 6 列为 MCP 内部组件（括号内为归属详设）；所有写 `Run Store` 箭头仅由 `SFL Flow Engine` 发出，所有面向调用方的响应均由 `Service API (02)` 统一包装为 `ServiceResponse` 返回；写调用均携带公共参数 `expected_revision`（及可选 `idempotency_key`）。
- 三个虚线组合片段（含两个 Agent 侧核心执行高亮框）对应三段运行时路径：
  1. **`[phase] stage.enter`（消息 1–6）**：MCP 校验上游 gate/豁免、加载 `StageSpec`、打开新 `aNN`（唯一开启点）、预取知识并冻结快照、运行阶段开头可选内置 `op` 并一次性原子提交（`rev+1`）。
  2. **`[loop] stage execution`（消息 7–18）**：
     - **取包与 Agent 核心重活（7–10c）**：`stage.next` 严格只读不推进，返回 `TaskPack`；随后进入左侧琥珀色 **`Agent-Side Core Work`** 框——Agent 在 `Target Repo & Local Env` 中阅读模型源码、可选拆分给子 Agents、编写量化配置并执行训练/导出脚本，将产物落盘到 `.axq/.../aNN/` 并计算 `sha256`。
     - **单步语法校验与 Agent 本地返工（11–15）**：Agent 调 `stage.submit_step` 提交产物与哈希，MCP 运行确定性单步语法规则；若失败则返回带 `rule_id` 与 `kb_refs` 的 `ErrorDetail`（13a），进入左侧红色 **`Agent-Side Retry Fix`** 框，由 Agent 对照 `kb_refs` 在本地修正产物并沿用当前 `aNN` 重提（13b）；通过后 MCP 原子提交证据并视配置连跑后续内置 `op` 或启动异步 `job`（14–15）。
     - **异步作业跨会话接手（16–18）**：长耗时作业脱离会话运行，跨会话调用方经 `job.status`（严格只读）查态，终态后经 `job.sync`（写动作）入账并递增 `revision`。
  3. **`[alt] stage.check, confirm / waive & routing`（消息 19–28）**：`stage.check` 求值后由 `Flow Engine` **在本次调用内立即原子提交** `GateVerdict`、`SFLContext` 与 `journal`（`rev+1`）；若为 `undetermined`，Agent 可回到 `Target Repo & Local Env` 补齐证据（24a）或请人工提交 `stage.confirm`（24b–25）；最后依结论走 `stage.update(advance|retry|rollback)` 或 Human-only CLI `stage.waive`（26–28）。

图源：[view.yaml](assets/00_axera-qat-mcp_overview/sequence/view.yaml)、[manifest.json](assets/00_axera-qat-mcp_overview/sequence/manifest.json)。

### 3.1 内置 `op` 与异步 `job` 的驱动与跨会话接手约定

- **只读接口绝不调度**：`stage.next`、`job.status`、`run.status`、`env.doctor`、`kb.search` 为严格只读操作，不触发内置 `op`、不修改 `revision`、不隐式推进状态。
- **写动作驱动至下一阻塞点**：仅写动作 **`stage.enter`**、**`stage.submit_step`** 与 **`job.sync`** 负责将连续的内置确定性步骤（`op` / 启动 `job`）推进到下一个阻塞点（需 Agent 判断的任务组、运行中的异步 `job`、或段末 `stage.check`），从而原生支持“Agent 任务组 ↔ 内置 `op`/异步 `job`”任意交替。
- **跨会话接手与终态入账**：异步长任务（如训练、导出、编译）独立于单次 CLI/MCP 会话运行；发起方退出后，下一位 Agent 或新 CLI 通过 `run.status` 找回活跃 `job_handle`，以 `job.status` 查询进度；当作业进入终态（`succeeded` / `failed` / `cancelled`）但尚未入账时，`job.status` 在 `next_actions` 中提示调用 **`job.sync`**，由 `job.sync` 复算产物哈希、提交权威状态并按终态决定继续推进、重试或交人处理。

### 3.2 统一接口命名、CLI 映射与返回基线（约束 `02_interface-spec`）

- **全量 23 个工具（22 核心 + 1 可选）严格采用 `<resource>.<action>` 命名**：
  - 环境自检：`env.doctor`
  - Run 生命周期：`run.init`、`run.status`、`run.export`、`run.resume`、`run.reconcile`
  - 阶段与步骤驱动：`stage.enter`、`stage.next`、`stage.refresh`、`stage.submit_step`、`stage.check`、`stage.confirm`、`stage.update`、`stage.waive`
  - 长任务管理：`job.status`、`job.sync`、`job.cancel`
  - 适配规则治理：`rule.list`、`rule.register`、`rule.validate`、`rule.approve`、`rule.revoke`
  - 知识辅助：`kb.search`（可选）
- **通道枚举与授权约定**：全系统统一 `channel: mcp | cli | python`；`signer` 全流程统一使用 `^human:[A-Za-z0-9._-]+$` 格式（引擎直接赋 `judge = signer`，不再重复拼接 `human:` 前缀）。`stage.waive`、`rule.approve`、`rule.revoke` 为 Human-only 治理写动作：**`mcp` 通道一律返回 `forbidden`**，`cli` 及带合法 `human:<id>` 的受信任进程内 `python` 通道允许。
- **CLI（`ax_qat`）↔ Tool 映射约定**（具体参数与退出码由 `02` 定义）：

| CLI 子命令形态 | 对应 Tool | 通道说明 |
| --- | --- | --- |
| `ax_qat doctor` | `env.doctor` | 只读，CLI/MCP 共用 |
| `ax_qat init \| status \| export \| resume \| reconcile` | `run.init \| status \| export \| resume \| reconcile` | 顶层常用生命周期快捷命令 |
| `ax_qat stage enter \| next \| refresh \| submit \| check \| confirm \| update \| waive` | `stage.enter \| next \| refresh \| submit_step \| check \| confirm \| update \| waive` | `refresh` 用于 open attempt 原地刷新快照；`waive` 仅限 CLI/受信任 Python |
| `ax_qat job status \| sync \| cancel` | `job.status \| sync \| cancel` | 长任务探活、终态入账与取消 |
| `ax_qat rule list \| register \| validate \| approve \| revoke` | `rule.list \| register \| validate \| approve \| revoke` | 适配脚本治理；`approve`/`revoke` 仅限 CLI/受信任 Python |
| `ax_qat kb search` | `kb.search`（可选） | 只读辅助检索 |

- **写动作原子提交与失败不变性**：每次成功的写动作（`run.init`、`run.resume`、`run.reconcile`（仅非 `dry_run` 且实际产生状态变更时）、`stage.enter`、`stage.refresh`、`stage.submit_step`、`stage.check`、`stage.confirm`、`stage.waive`、`stage.update`、`job.sync`、`job.cancel`、`rule.register`、`rule.validate`、`rule.approve`、`rule.revoke`）在单次事务内落盘对应明细、更新 `SFLContext.json`（`revision + 1`）、追加 `state/journal.ndjson`（从日志尾部取 `seq` 与前驱哈希）并刷新派生 `STATE.md`。**任何返回 `ok=false` 的拒绝调用（包括 `strict=true` 门禁拦截与单步语法拒收）均不修改 `SFLContext` 权威状态、不递增 `revision`**（纯审计拒收事件 `mutates_state=false` 同样从日志尾部递增 `seq` 维持哈希链连续）。支持先查 `idempotency_key`、再查 `expected_revision` 的幂等与并发控制。

### 3.3 人工确认、`stage.waive` 授权边界与 `--strict` 门禁路由

- **区分正常人工确认与豁免**：
  - **`stage.confirm`**：正常语义级人工复核动作，入参统一 `decisions: [{rule_id, decision: pass|fail, comment, rubric_responses?}]`、`signer`（`human:<id>`）、`rule_set_version`（必须同时等于当前生效规则版本与最新 `GateVerdict.rule_set_version`；若审批升级后尚未重跑 `stage.check`，须先重跑 `stage.check` 再确认）与 `evidence_refs`（引擎在确认事务内实时复算磁盘哈希，失配即拒绝）。
  - **`stage.waive`**：例外放行动作（`waiver_kind: skip_stage | advance_with_defect | override_undetermined`），**`mcp` 通道一律返回 `forbidden`**；须提供 `reason`、`signer`、`evidence_refs`（`skip_stage` 无 `open` attempt 时接受经哈希绑定的 `env_probe_ref` 或基线引用）与 `expected_revision`（同时校验哈希与 `freshness != stale`）。豁免只追加 `Waiver` 并写入 `StageRuntimeState.active_waiver_ref`，**绝不改写历史不可变 `GateVerdict` 文件**（历史 `GateVerdict.waiver_ref` 保持 `null`）。
- **`--strict` 归属与放行复核**：`strict` 为请求级布尔参数（默认 `false`，只读接口允许透传但仅回显不拦截），由 `02` 解析透传，由 `01` 在 `stage.update(advance)` 与跨段 `stage.enter` 执行拦截；**拦截返回 `ok=false` 且不修改 `run_state` 与 `revision`**。此外，`advance` 与跨段 `enter` 放行前须对上游 `GateVerdict.evidence_refs` 复算磁盘哈希，失配即置 `integrity=dirty` 并拒绝推进。
- **裁决 × 模式路由约定**：

| `GateVerdict` | 默认模式（`strict=false`） | 严格模式（`strict=true`） | 推荐常规出路 |
| --- | --- | --- | --- |
| `pass`（语法全过，所需语义项已通过或按 `confirmation_policy` 免签） | 允许 `stage.update(advance)` | 允许 `stage.update(advance)` | 推进下一段 |
| `undetermined`（已完成步骤的证据缺失/哈希漂移、含未锁盘必检脚本或待人审） | 建议补证、`rule.approve`+重验或 `stage.confirm`；带未定项强推须 Human `stage.waive` | 无 `Waiver` 拒绝 `advance`（`ok=false`，`rev` 不变） | 补齐证据或锁盘后重跑 `stage.check`，或人审 `stage.confirm` |
| `fail`（规则失败、或已审批脚本磁盘哈希漂移触发篡改阻断） | 建议 `retry` / `rollback`；脚本篡改已置 `dirty` 禁止豁免，常规业务失败强推须 Human `stage.waive` | 无 `Waiver` 拒绝 `advance`（`ok=false`，`rev` 不变） | 按 `on_fail`（按 `priority` 首匹配）执行 `retry` / `rollback` |

## 4. 对象与状态变换（OPM 流程图）与一致性语义

OPM（ISO 19450）图从**对象状态空间与过程变换**视角串起四份详设：明确将权威日志 `Journal (SSOT)` 与可重建派生视图 `STATE.md` 拆分为两个对象，展示 `Reconcile` 回写 `SFLContext` 的 `clean/dirty` 闭环，并展示 `Human Approver` 经 `stage.confirm`（正常语义确认）与 `stage.waive`（CLI 豁免）两条不同路径介入。

![AxeraQatMCP OPM Object-Process Lifecycle](assets/00_axera-qat-mcp_overview/opm/diagram.svg)

读图约定：

- **矩形**为数据对象，底栏（compartment）列出其最小共享状态空间；**青色椭圆**为系统过程。
- **实线箭头**表示创建或状态变换；**琥珀/蓝色虚线**表示规则约束、人工确认/豁免或校验读取；**紫色虚线**专指 `Local KB` 与 `Prompt & KB Snapshot` 的参考读取（`advisory`）——图中无紫色边指向 `Evaluate / Confirm Gate`，固化“知识不改变 gate 真值”的红线。
- **`Stage Attempt (aNN)` 唯一开启点**：仅 `Enter Stage (stage.enter)` 创建并打开新 `aNN`；`Route or Waive (stage.update)` 仅翻转 `SFLContext` 的当前阶段/待重入状态并追加记录，不直接创建 `aNN`。

图源：[view.yaml](assets/00_axera-qat-mcp_overview/opm/view.yaml)、[manifest.json](assets/00_axera-qat-mcp_overview/opm/manifest.json)。

### 4.1 核心对象最小共享状态集（冻结枚举边界，完整状态机留给 `01`）

| 对象 | 权威性 | 最小共享状态空间 | 说明 |
| --- | --- | --- | --- |
| `SFLContext` | SSOT | 生命周期 `run_state`: `init \| active \| blocked \| completed`<br>完整性 `integrity`: `clean \| dirty`<br>交付范围 `delivery`: `in_progress \| core_delivered \| e2e_verified` | 三维分离：external 阶段未执行时可封顶 `completed` + `core_delivered`（且允许后续对 external 段直接 `stage.enter` 激活至 `e2e_verified`）；`dirty` 允许同段修复重入与 `reconcile`，禁止跨段推进 |
| `Journal`（`state/journal.ndjson`） | SSOT | `append_only` | 只追加事件底座，提交时从日志尾部取 `seq` 与前驱哈希确保哈希链连续 |
| `STATE.md` | Derived View | `folded \| rebuildable` | 可随时删除并从 SSOT 重建的人读摘要，绝不作为状态判定依据 |
| `Stage Attempt (aNN)` | SSOT（Append-Only） | `open \| completed \| failed \| superseded` | 由 `stage.enter` 唯一开启；历史目录冻结不删；已结案且 `active_verdict_stale=true` 时允许原地只读复验 `stage.check` 追加新判定 |
| `Evidence & Refs` | SSOT 绑定凭据 | `staged \| verified \| stale \| missing` | 大文件（`> 1 MiB`）只存引用与哈希，校验与放行前复算；未锁盘必检脚本单步 `pass` 暂存为 `staged`，锁盘后由 `stage.check` 转 `verified` |
| `Gate Verdict` | SSOT（Append-Only） | `pass \| fail \| undetermined` | 每次 `stage.check` / `stage.confirm` 当次原子提交并复位 `active_verdict_stale=false`；非短路聚合且 `fail > undetermined > pass`；已审批脚本哈希漂移当次落盘 `fail` + `dirty` + 自动吊销 |
| `Async Job Handle` | SSOT | `created \| running \| cancelling \| succeeded \| failed \| cancelled \| unknown` | 启动采用“先落 `intent.json` 再 spawn”两阶段防重复；取消须确认进程组已退出才转 `cancelled`；`job.sync` 遇 `running`/`cancelling` 返 `JOB_STILL_RUNNING` |

### 4.2 重试粒度与下游失效传播（`stale`）统一约定

为避免口头“重试”在不同详设中产生歧义，四类修正/重试及规则升级对 `Attempt` 与下游状态的影响统一如下：

| 场景与触发动作 | 作用范围 | 是否新开 `aNN` | 旧记录保留方式 | 下游失效传播（`stale`）与恢复入口 |
| --- | --- | --- | --- | --- |
| 单步提交语法被拒后重交（`stage.submit_step` 失败再交） | 当前未接纳的单步 | **否**（沿用当前 `aNN`） | 失败尝试仅记纯审计事件（`mutates_state=false`），不改 `revision` | 无（该步尚未影响下游） |
| 已接纳单步重跑（`stage.submit_step(replace_accepted=true)`） | 当前段内该单步 | **否**（沿用当前 `aNN`，追加新证据引用） | 经追加事件将旧证据指针标 `superseded`，不改写冻结文件 | 沿本段步骤依赖图（`depends_on` + 产物输入/输出推导边）标下游步骤、本段判定及依赖快照为 `stale`；同段快照由 `stage.refresh` 原地重装配 |
| 规则升级 / 审批锁盘（`rule.approve` / `rule.revoke`） | 挂载该规则的阶段 | **否**（保留原 `aNN` 与冻结物理证据） | 追加新 `rule_set_snapshot` 并递增内容寻址 `rule_set_version` | 仅标本段及下游段 `active_verdict_stale=true` 与快照 `stale`（**不标未变动的物理证据为 `stale`**），允许直接重跑 `stage.check` 复用原产物复验 |
| 整段换尝试重试（`stage.update(retry)`） | 当前整个阶段 | **是**（`update` 置 `pending_reenter`，下次 `stage.enter` 唯一开启 `aNN+1`） | 旧 `aNN` 目录冻结不删，经追加事件标 `superseded` | 当前段既有判定失效；若重产被下游消费的产物/基线，所有消费方证据、报告、确认单与快照标 `stale` |
| 跨段回退（`stage.update(rollback, target)`） | 回退至最早产生该证据的 `target` 段 | **是**（回到 `target` 后由 `stage.enter` 开启 `target` 的 `aNN+1`） | 追加 `rollbacks/` 记录；沿途历史 attempt 保留不删，生效指针标失效 | `[target, current]` 区间（含 `target` 自身判定）所有下游阶段、证据、gate 与 Prompt/KB 快照统一标 `stale` |

## 5. 跨详细设计全局技术基线与共享对象约定（v1 合稿冻结）

### 5.1 跨详设共享对象约定（以 `01` Pydantic v2 模型与 `02` 错误码闭集为唯一权威）

全部共享对象使用 **Pydantic v2** 建模，由 `01` 维护核心包布局与唯一权威模型，`02` 导出 MCP JSON Schema 与错误码闭集，`03`/`04`/`05` 严格复用下列精确字段名与类型：

| 共享对象 | 归属（定义 / 填充 / 消费） | 冻结核心字段与类型约定 |
| --- | --- | --- |
| `StageSpec` / `StepSpec` | `01` 定义与加载 / `03` 填充默认规格 / `01,04,05` 消费 | `stage_id`, `alias`, `stage_kind` (`core\|external\|custom`), `spec_version`, `external_intake_supported`, `required_doc_ids[]`, `subflows[]` (`step_id`, `title`, `exec_mode: op\|job\|agent`, `handler_id?`, `inputs[]`, `outputs[]`, `depends_on[]`, `skip_on_external_intake`), `task_groups[]`, `checkpoints[]` (`checkpoint_id`, `required_evidence_ids[]`, 按精确 `evidence_id` 校验), `artifacts[]`, `rules[]` (`RuleSpec`), `on_fail[]` (`rule_id`, `priority`, `symptom_match?`, `recommended_action`, `target_stage_id`), `prompt_template_ref` (`tmpl.<stage_id>.v1`) |
| `RuleSpec` / `RuleResult` / `GateVerdict` | `01` 定义模型与提交 / `05` 规范两级规则与适配脚本协议 / `03` 声明阶段挂载 / `01,02` 消费 | `rule_id`（统一 `syn.builtin.*` / `syn.adapted.<stage_id>.*` / `sem.builtin.*` / `sem.stage.<stage_id>.*`）, `rule_level`, `rule_origin`, `scope` (`step\|stage`), `required`, `confirmation_policy` (`always_human\|human_on_warning\|auto_if_metrics_pass`), `impl_version?`, `params{}`; `RuleResult` 含 `result`, `raw_result?`, `approval_status?`, `script_sha256?`, `detail: dict`; `GateVerdict` 含 `verdict_id`, `stage_id`, `checkpoint_id`, `attempt_id`, `verdict`, `rule_set_version`（唯一内容寻址 `rsv1:<sha256[:16]>`）, `checks[]`, `evidence_refs: list[EvidenceRef]`, `judge` (`mcp\|human:<id>`), `confirmations: list[ConfirmationRecord]`, `waiver_ref: None`（历史不可变）, `at` |
| `TaskPack` | `01` 迭代定位与模型 / `04` 装配内容 / `02` 透传承载 | `run_id`, `stage_id`, `attempt_id`, `task_group_id`, `goal`, `shared_constraints`, `steps[]` (`step_id`, `title`, `status: StepStatus`, `acceptance_criteria`), `prompt_snapshot_ref: SnapshotRef`, `knowledge_snapshot_ref: SnapshotRef`, `rendered_prompt`, `upstream_evidence_refs[]`, `knowledge_refs[]` (`advisory: true`), `knowledge_match_status`, `section4_integrity_sha256` |
| `EvidenceRef` | `01` 定义与哈希核验 / `03` 声明产物 / `01,02,03,05` 消费 | `evidence_id`, `stage_id`, `attempt_id`, `path`（相对路径或规范化外部引用）, `sha256`, `bytes`, `kind`, `storage_mode` (`inline\|external_ref`, 阈值 `1 MiB`), `produced_by`, `binding_id?`, `freshness` (`staged\|verified\|stale\|missing`) |
| `ErrorDetail` | `02` 定义信封与错误码闭集 / `03,05` 提供 `rule_id` / `04` 提供 `kb_refs` | `code`（严格取自 `02` 闭集）, `domain`, `severity` (`error\|fatal`), `message`, `rule_id?`, `kb_refs[]` (`{doc_id, anchor, title, advisory: true}`，其中 `doc_id` 为点分标识、`anchor` 为无 `#` 的 `kebab-case` slug) |
| `SnapshotRef` | `04` 生成内容与唯一指纹算法 / `01` 落盘追踪 / `01,04` 消费 | `snapshot_id`, `kind` (`prompt\|knowledge_route`), `stage_id`, `attempt_id`, `task_group_id`, `path` (`prompts/<stage>/<snapshot_id>.md` / `knowledge/<snapshot_id>.json`), `sha256`, `deps_fingerprint`（唯一 6 维公式，含 `template_sha256` 与 `baseline_files_sha256`，不含裸 `git HEAD` 与 `user_notes`）, `corpus_version`, `freshness` (`fresh\|stale`), `created_at` |
| `ServiceResponse` | `02` 定义与封装 / `01` 返回业务负载 | 执行状态字段 (`ok`, `code`, `message`), 错误详情 (`error: ErrorDetail \| null`), 上下文定位 (`run_id`, `revision`, `run_state`, `stage_id`, `stage_state: StageState`), 负载 (`result`, 失败为 `null`), 引导与证据 (`next_actions: list[NextAction]`, `blocked_by: list[Blocker]`, `evidence[]`, `warnings[]`) |

### 5.2 混合式注册机制、三层覆盖与 Additive-Only 超集校验

- **混合注册**：`StageSpec` 的静态拓扑、任务组、产物、规则引用与回退目标以声明式 YAML/JSON 定义；确定性内置步骤（`op`/`job`）与语法级校验规则通过 Python 注册表按 `handler_id` 绑定；加载器自动将 `StepSpec.inputs`/`outputs` 推导补全为 `depends_on` 边并校验 DAG 无环。
- **三层覆盖优先级与超集保护**：**包内默认规格 → 用户项目/配置目录覆盖 → run 内显式注册（`register_spec()`）**；覆盖默认 `core` 阶段时，校验新规格的 `builtin + required=true` 规则集合必须为默认规格的超集（禁止删减或降级必检内置规则）。项目适配脚本的运行期哈希与审批状态权威落于 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json`，不依赖 `run.init` 冻结的 `specs_snapshot.json`。

### 5.3 默认阶段命名规范与口径消歧

- **类型与实例消歧**：`stage_kind` 定义阶段类型（`core` / `external` / `custom`）；AXERA QAT 默认流程包含 **10 个阶段实例（8 个 `core` + 2 个 `external`）**。该口径细化并取代早期 [00_requirements](../00_axera-qat-mcp_requirements.md#L46) 中的“默认 9 种类型”及旧版路由中的“八段流程”（上位文档已追加状态说明并保留原始记录）。
- **Checkpoint 映射**：需求中的 `checkpoints`（复数）默认映射为**一段一出口 gate**（`checkpoint_id = stage_id`）；`StageSpec.checkpoints[]` 与 `GateVerdict.checkpoint_id` 保留复数/标识字段以兼容未来单段多检查点扩展。
- **命名约定**：系统内 `stage_id`、目录名与接口参数一律使用语义化 **`snake_case`**，`S0`–`S9` 仅作为项目专有术语简写（`alias`）：

| 术语简写 | `stage_id`（`snake_case`） | `stage_kind` | 阶段定位 |
| --- | --- | --- | --- |
| `S0` | `float_baseline` | `core` | 浮点模型基线与评估口径锁定 |
| `S1` | `quantizability_audit` | `core` | 算子可量化性审计与必要图改写 |
| `S2` | `quant_config_design` | `core` | 全局与分区域（regional）量化配置设计 |
| `S3` | `ptq_baseline` | `core` | PTQ 基线校准与量化损失评估 |
| `S4` | `qat_training` | `core` | QAT 训练编排与最优 checkpoint 选型 |
| `S5` | `quant_onnx_export` | `core` | PT2E 转换与 QuantONNX 导出及数值对齐 |
| `S6` | `qdq_compliance` | `core` | QDQ 规范合规检查与告警处置 |
| `S7` | `compile_config` | `core` | Pulsar2 编译配置生成与节点名核对 |
| `S8` | `pulsar2_compile` | `external` | Pulsar2 工具链编译（生成 `.axmodel`） |
| `S9` | `board_eval` | `external` | 板端精度与时延实测验收 |

### 5.4 Harness 风格本地双形态知识库

- 文档层为带 YAML front-matter 元数据（`stage_id`、`chip`、`model_domain`、`error_codes`、`evidence_level`）的本地 Markdown 文档库，其中 `error_codes` 严格引用 `02` 定义的错误码枚举；
- 图谱层为轻量化 YAML/JSON 结构化文件，表达“算子/错误症状 → 根因 → 排查策略 → 对应文档”的关系边；
- 运行时在内存执行确定性标签过滤与图遍历检索，零外部图数据库/向量库依赖，随仓库版本化并记录 `corpus_version`。

### 5.5 源码证据口径与四类贯通场景要求

- **`03_qat-stages` 源码核对前置口径**：落稿前须核对远端 `devhost:~/workspace/axera-qat-mcp/cache/qat-survey-20261106/repos/` 中全部 4 个缓存仓（背景见 [00_axera-qat_repository-survey.md](../../analysis/00_axera-qat_repository-survey.md)）：
  - 有 `.git` 的仓库按 commit 引用：`QAT.axera@4195cbd6f19f`、`QAT.Ultralytics@4c9f2a9413cf`；
  - 无 `.git` 的仓库按归档提交或目录树/文件哈希引用：`AXERA_QUANT_SPEC@d84e6ca5ffa9bb77623bc541fc74245024d93ad9`（取证起点 `src/verify_qat_onnx.py` `parse_arguments` L18–35 与 `main` L38–61）及 `yolov5-qat`（记录目录树哈希）。
- **五篇详设须共同贯通的四类核心运行场景**（确保接缝处接口与状态完全咬合）：
  1. **缺证/待人审分支**：`undetermined` 下的补证重验、正常人工 `stage.confirm` 与 Human-only `stage.waive` 在 `default` / `--strict` 下的完整响应与状态落盘；
  2. **判定已返回、推进前中断恢复**：`stage.check` 返回 `fail` 后会话断开，新 Agent 经 `run.status`/`run.reconcile` 恢复上下文，以及携带同一 `idempotency_key` 超时重发的结果；
  3. **长作业跨会话接手**：CLI/Agent 启动训练作业后退出，新会话找回 `job_handle`、只读轮询 `job.status` 并在终态经 `job.sync` 入账推进；
  4. **单步重提 vs 整段重试与上游变更失效传播**：单步语法拒收就地修正 vs 量化配置变更（或项目适配检查脚本变更）触发下游 PTQ/QAT 证据与 Prompt 快照标 `stale` 并开启新 `aNN`。

## 6. 审阅确认点、已执行检查与未验证项

### 已确认进入并行撰写的基线（01–05 专题详设）

1. **阶段口径与命名**：10 个默认 `snake_case` 阶段实例（8 核心 + 2 external，`S0`–`S9` 作简写）及默认“一段一出口 gate”；
2. **共享对象约定 v0**：§5.1 中 7 个共享对象的字段名与 `01`–`05` 归属分工；
3. **关键控制边界**：`SFL Flow Engine` 单一事务提交者、`stage.confirm` 与 Human-only CLI `stage.waive` 分离、`--strict` 请求级拦截、`job.sync` 显式入账，以及 `05` 承接两级 Gate 规则与 LLM 生成项目适配检查脚本规范。

### 已执行检查

- 三张 `dgraph` SVG 均通过 `dgraph` schema / semantics / svg-geometry-and-identity 及 `verify_viewspec` 校验（0 error、0 warning）。
- 三套共 6 份持久化图源（`view.yaml`、`diagram.dsl.yaml`）均以标准 YAML 1.2 导出，并通过系统 Ruby `Psych`（`YAML.safe_load`）解析 → `dgraph.viewspec.validate_spec` → `dgraph.verify.verify_viewspec` → `dgraph.svg.render_svg` 与磁盘 SVG 逐字节一致的真实往返验证，3 份 `manifest.json` 全部哈希匹配。
- 仓库文档审计 `python3 scripts/audit_docs.py .` 通过（0 error、0 warning，HTML 与 Markdown SHA-256 同步）。

### 未验证项

- 本总览全部组件划分、接口命名、共享对象约定与运行语义均为设计提议，尚未在远端开发主机实现并执行并发/崩溃恢复与端到端测试。
- `03_qat-stages` 所需的远端 `devhost` 缓存源码逐项取证尚未在详设中落稿；Pulsar2 编译与板端实测行为均未验证。
- 三张 SVG 虽已完成 `dgraph` 自动几何校验与局部光栅预览，完整宽幅版面及离线 HTML 交互效果建议在浏览器中人工目检确认。

### 2026-11-30 实施复核

本轮使用八个 Core 阶段，显式选择冒烟配置时使用三个阶段。对组件分层、写入中断、证据失效和新会话接手已作单独复核。全量工具与 M3 外部阶段的范围仍按原设计登记。[设计符合性与实测证据](../../analysis/01_axera-qat-mcp_design-conformance.md)
