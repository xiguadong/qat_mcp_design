# axera-qat-mcp 架构设计

> 本文档定义 `axera-qat-mcp` 的**顶层架构**：参与角色与设计原则、内部模块分层、阶段控制流、核心数据模型与存储规则、接口能力面与故障恢复策略。

## 1. 参与角色与设计原则

### 1.1 参与者分工

系统涉及三个参与者，职责边界如下：


| 参与者         | 承担                                                                              | 不承担                                    |
| ----------- | ------------------------------------------------------------------------------- | -------------------------------------- |
| Human       | 提出 QAT 目标与约束（项目、模型、目标芯片、数据与评估口径、精度目标）；对语义级 gate 做最终确认；签署跳段或带缺陷推进的豁免             | 维护状态文件、指定每个阶段的 prompt                  |
| Agents      | 确认 run 边界；按任务组执行需要工程判断的步骤（可内部拆给子 Agents）；回传产物与证据哈希；依返回指引推进流程                    | 修改 gate 结论；绕过工具直接改写状态；绕过工具改动 gate 验收结果 |
| AxeraQatMCP | 流程状态机与证据账本：管理 run 与 `SFLContext`、初始化阶段 prompt 与知识路由、注册并执行校验规则、执行内置确定性步骤、签发长任务句柄 | 模型训练循环、修改调用方源码、pulsar2 编译、板端评测、保证模型精度达标或替代人工做最终精度验收 |


### 1.2 四条核心边界

1. **协议驱动，不碰业务源码**：Agent 通过 MCP JSON 工具调用获取流程与提交结果；MCP 只在自身 run 工作区和缓存引用内写入，绝不修改调用方仓库源码。
2. **状态单入口受控写入**：流程状态、gate 结论与证据索引只能经由 MCP 写入；Agent 只写出阶段产物。CLI 与 Python API 作为同一核心服务层的轻量接口，供人与 CI 查询状态和人工干预。
3. **长程任务脱离会话**：训练、导出、编译等长耗时任务以持久化作业句柄（job handle）异步跟踪，不占用 Agent 上下文，也不依赖 MCP 会话保活。
4. **证据驱动与知识解耦**：任何 gate 结论必须绑定证据哈希（大文件按引用登记），缺失证据时 fail-closed；知识检索只作执行参考（advisory），不改变 gate 真值。

## 2. 系统分层与模块划分

`axera-qat-mcp` 内部采用四层单向依赖架构（Layered Architecture，严格由上向下依赖）：接口适配层仅负责协议转换与参数校验，不包含业务逻辑；编排层与核心功能模块通过持久化层的抽象访问接口（Data Access Interface）读写状态，与底层存储介质和序列化格式解耦。

```mermaid
flowchart TD
    subgraph Callers["External Callers"]
        Agent["AI Agents"]
        HumanCI["Human / CI"]
    end

    subgraph Interface["1. Interface Layer (Lightweight Adapters)"]
        MCP["MCP Server"]
        CLI["CLI (ax_qat)"]
    end

    subgraph Orchestration["2. Service & Orchestration Layer"]
        PyAPI["Python Service API"]
        Engine["SFL Flow Engine"]
        Registry["Stage & Subflow Registry"]
    end

    subgraph Core["3. Core Capabilities Layer"]
        Runner["Built-in Step & Job Manager"]
        Gate["Gate & Reconcile Engine"]
        PromptKB["Prompt Assembler & Knowledge Router"]
    end

    subgraph Persistence["4. Persistence Layer"]
        Store["Run Store (SFLContext, Attempts, Evidence, Jobs)"]
    end

    Agent -->|"MCP JSON-RPC"| MCP
    HumanCI -->|"Terminal / Script"| CLI
    MCP --> PyAPI
    CLI --> PyAPI
    PyAPI --> Engine
    Engine --> Registry
    Engine --> Runner
    Engine --> Gate
    Engine --> PromptKB
    Engine --> Store
    Runner --> Store
    Gate --> Store
    PromptKB --> Store
```

`MCP Server` 与 `CLI` 并非互不关联，而是面向不同调用方（前者服务 AI Agents，后者服务人工终端与 CI 流水线），在进程内共同复用同一套 `Python Service API`；不建议由 `MCP Server` 通过子进程调用 `CLI`，以避免额外进程启动开销、命令行参数序列化失真及结构化错误信息丢失。外部 Python 脚本亦可直接调用 `Python Service API`。


| 模块                                  | 核心职责                                                        | 边界约束                                   |
| ----------------------------------- | ----------------------------------------------------------- | -------------------------------------- |
| Interface Layer（MCP Server / CLI）   | 面向 Agent 与人/CI 的协议/命令适配、参数基础校验与输出格式化                         | 轻量接口，不包含业务逻辑，不绕过 `Python Service API` 直写存储 |
| Python Service API                  | 统一进程内服务入口，对外屏蔽底层编排与存储细节                                     | 被 `MCP Server`、`CLI` 及 Python 调用方共同复用  |
| SFL Flow Engine                     | 管理 run 生命周期、阶段五步闭环与受控流转（advance / retry / rollback），计算下一步建议 | 只执行注册表允许的流转，不开放任意状态 patch              |
| Stage & Subflow Registry            | 维护默认 QAT 阶段模板与开发者自定义注册的 stage / subflow / rule 映射           | 通用引擎与 AXERA 业务阶段清单解耦，支持扩展与覆盖           |
| Built-in Step & Job Manager         | 连续执行内置确定性步骤（`op`）；签发、轮询与取消异步长任务句柄（`job`）                    | 作业状态持久化，不绑定内存会话                        |
| Gate & Reconcile Engine             | 执行单步语法校验、段末语法/语义 gate 求值，以及磁盘产物与声明状态的核验（reconcile）          | 只依据证据哈希与规则版本裁决，不受自由文本或参考文档影响           |
| Prompt Assembler & Knowledge Router | 基于阶段模板、上下文与知识库（文档/图谱）初始化任务包与知识路由并冻结快照                       | 知识检索结果标记为参考信息；未命中显式回报，不编造依据            |
| Run Store                           | 隔离单次 run 的状态、尝试记录、证据引用、豁免与作业持久化                             | 提供抽象读写接口，统一封装原子写、并发控制与存储介质（文件/数据库）     |


## 3. 核心流程与阶段模型

### 3.1 端到端协作流程

一次 QAT 接入 run 在三角色之间流转如下。图内标注的对象文件名（如 `SFLContext.json`、`gates/<stage>.json`）及底部字段均为概念示意，不作为冻结 Schema。

![AXERA QAT onboarding swimlanes and MCP tool calls](assets/01_axera-qat-mcp_architecture/diagram.svg)

读图约定：

- 三列对应 Human / Agents / AxeraQatMCP，自上而下为时间顺序；椭圆 `F1`–`F14` 为流程节点，矩形为该步产生的逻辑对象。
- 青色实线/虚线表示 Agents 与 AxeraQatMCP 之间的 JSON 工具请求与返回；琥珀色箭头表示 Human 与 Agents 之间的自然语言交接（范围输入与语义确认）；灰色 `retry` 回边表示重试回到执行段而不重做初始化。
- 首段的初始化与入段在图上合并标注为 `init() then enter()`，后续各段仅重复进入、执行、校验与路由。

图源：[view.yaml](assets/01_axera-qat-mcp_architecture/view.yaml)、[manifest.json](assets/01_axera-qat-mcp_architecture/manifest.json)。


| #   | 执行者    | 逻辑动作                            | 交互 / 产物概念    | 异常处置原则                      |
| --- | ------ | ------------------------------- | ------------ | --------------------------- |
| F1  | Human  | 提出目标：仓库、模型、目标芯片、评估口径与精度要求       | 自然语言输入       | 缺关键约束时初始化拒绝并列出缺项            |
| F2  | Agents | 检查环境与工具能力，确认本次 run 边界           | 能力自检请求       | 能力不足时直接回报，不猜测参数             |
| F3  | MCP    | 初始化独立 run 工作区并归一化输入基线           | run 工作区、输入基线 | 已有非空 run 拒绝覆盖，要求新建或恢复       |
| F4  | MCP    | 创建 `SFLContext`，加载阶段注册表并置首段待命   | `SFLContext` | 注册表校验失败则中止创建                |
| F5  | MCP    | 装配当前阶段 prompt 与知识路由快照           | prompt 与知识快照 | 必要知识缺失时显式报错，不生成半成品          |
| F6  | MCP    | 绑定当前阶段的语法级与语义级校验规则集             | 只读规则集绑定      | 规则与阶段定义不匹配时拒绝入段             |
| F7  | MCP    | 返回阶段计划、任务组概要与下一步动作              | 阶段计划         | 缺外部工具时显式标记阻塞或外部阶段，不静默降级     |
| F8  | Agents | 视需要把独立子任务拆给子 Agents（Agent 内部编排） | 子任务分发（可选）    | 子任务缺失回执时由核验流程标明缺口           |
| F9  | Agents | 按任务组执行需判断步骤，回传产物与哈希并跟踪长任务       | 阶段产物、大文件引用   | 单步语法校验不通过则带错误提示就地重试         |
| F10 | Agents | 汇总本段全部证据，发起段末 gate 求值           | 证据清单与校验请求    | 证据缺失或哈希不符直接判 `undetermined` |
| F11 | MCP    | 分别运行语法与语义规则，产出判定结论与理由           | gate 结论报告    | 证据不足只能输出 `undetermined`     |
| F12 | MCP    | 原子更新 `SFLContext`、记录审计轨迹并刷新人读摘要 | 上下文更新与审计记录   | 并发版本冲突时拒绝覆盖，要求重读重试          |
| F13 | Agents | 依返回指引执行推进、换 attempt 重试或回退       | 流转动作、回退记录    | 回退目标不明确时停在当前段交人决策           |
| F14 | Human  | 对语义级 gate 做最终确认，或签署跳段/带缺陷推进豁免   | 人工确认 / 豁免记录  | 未确认则保持未通过状态，strict 下禁止推进    |


### 3.2 阶段五步闭环与 Gate 策略

单个 stage 内部固定按五步循环流转：


| 阶段        | 做什么                                                       | 与两张图的对应                                                           |
| --------- | --------------------------------------------------------- | ----------------------------------------------------------------- |
| `enter`   | 校验上游 gate 或豁免；加载阶段定义、装配 prompt、知识快照与规则集                   | 图 1 `F3`–`F7`；图 2 `enter stage` → `load stage, prompt, rules, KB` |
| `execute` | 内置步骤由 MCP 连续执行；需判断步骤按任务组下发给 Agents 执行并提交                  | 图 1 `F8`–`F9`；图 2 中段执行循环                                          |
| `check`   | 单步提交时执行语法级校验；段末执行语法级 + 语义级 gate                           | 图 2 `validate against check rules`（单步）、`stage gate`（段末）           |
| `verdict` | 持久化结论（`pass` / `fail` / `undetermined`）、证据哈希、规则版本与判定者     | 图 1 `F11`                                                         |
| `route`   | `pass` 推进下一段；`fail` 重试或回退到最早产生该证据的段；`undetermined` 补证据或交人 | 图 1 `F13`                                                         |


配套裁决与流转约束：

- **建议式优先 + 严格门禁可选**：gate 默认为建议式（返回结论、证据与理由，允许专家经豁免带已知缺陷前进，避免逼使用者绕过工具）；`--strict` 模式下未通过 gate 则硬拒绝进入下一段。
- **语法与语义分离，缺证即未定**：语法规则由机器确定性判定；语义规则（如口径一致性、精度达标、结构改动合理性）需 rubric 或人工确认；任何缺失证据哈希的判定均按 fail-closed 拒绝或记为 `undetermined`。
- **受控推进与可追溯回退**：只允许相邻段推进，跳段须人签豁免；回退目标不是机械“退一步”，而是回到能产生该证据的最早阶段；每次重试/回退以新 attempt 追加，不删除历史记录。
- **外部阶段封顶声明**：编译、板端评测等依赖外部环境的阶段（external）未执行时，run 的交付状态必须显式标明封顶位置，不得声明端到端通过。

### 3.3 Subflow 形态与下发粒度

`execute` 内部是由注册表声明的步骤序列（subflow），按“执行者与验收方式”分为两类：


| 形态    | 执行者         | 表达方式                          | 验收方式                           |
| ----- | ----------- | ----------------------------- | ------------------------------ |
| 内置步骤  | AxeraQatMCP | 确定性代码逻辑或作业调度（`op` / `job`）    | 语法级规则，确定性机器判定                  |
| 需判断步骤 | Agents      | 自然语言任务包（prompt + 验收口径 + 参考知识） | 单步语法级 lint + 段末语义级 rubric / 人审 |


![Subflow execution inside one stage](assets/01_axera-qat-mcp_architecture/subflow-execution/diagram.svg)

读图约定：

- 蓝色为 Agents 动作，青色为 AxeraQatMCP 动作（知识库内置于服务端），琥珀色为校验分支。
- MCP 连续跑完内置步骤，只在遇到需判断步骤时向 Agent 下发任务包；知识库在下发前自动预取，执行遇错时可二次检索，但命中结果仅作参考，不改变 gate 真值。
- 图中第一个菱形（`pass?`）仅为**单步语法校验**，失败则返回类型化错误与提示就地重试；全部任务组完成后才进入段末 `stage gate`。

图源：[view.yaml](assets/01_axera-qat-mcp_architecture/subflow-execution/view.yaml)、[manifest.json](assets/01_axera-qat-mcp_architecture/subflow-execution/manifest.json)。

**下发、披露、验收与重试四维分离**是本架构的关键权衡：


| 维度        | 粒度选择                               | 原因                                                                   |
| --------- | ---------------------------------- | -------------------------------------------------------------------- |
| 下发（上下文边界） | **任务组**（共享同一配置与评估口径的相邻步骤，通常 1–3 步） | 防止口径漂移：若共享同一量化配置的步骤拆开下发，Agent 反复重新推断口径，错误往往到训练/导出后才暴露；机械步骤天然作为任务组断开点 |
| 细节披露      | **按需、逐步骤**                         | 先给任务组目标与共享约束，具体步骤细节按进度展开，避免一次塞爆上下文                                   |
| 验收        | **单步骤**                            | 证据哈希与规则结果必须落到具体步骤，否则失败无法归因                                           |
| 重试        | **单步骤**，下游标 `stale`                | 只重跑失败步，不连坐；下游是“上游输入失效”而非“自身失败”                                       |


## 4. 核心数据模型与存储规则

本章定义系统需要管理的核心数据对象、逻辑目录布局，以及落盘保存时的存储与读写规则。各文件内部的具体字段 Schema 与阶段内细分文件名在实现阶段确定，不在此提前冻结。

### 4.1 核心数据对象


| 数据对象                        | 逻辑职责                                                | 存储规则                                                            |
| --------------------------- | --------------------------------------------------- | --------------------------------------------------------------- |
| `Run`                       | 一次 QAT 接入的独立隔离工作区                                   | 单一可写命名空间，支持配置移出业务仓库；内部使用相对引用                                    |
| `SFLContext`                | 运行期权威上下文：run 身份、代码/模型/数据基线、已注册阶段序列、当前位置、生效判定与作业引用   | 文本可读、可序列化导出与加载；具体 Schema 由实现期模型定义                               |
| `Attempt`                   | 某阶段的某次尝试记录（输入证据、产出清单与本轮判定）                          | 只增不改（Append-Only）；新尝试把旧判定标为已取代，不覆写历史                            |
| `Evidence`                  | 阶段产物、评估/训练脚本及环境基线的可核验凭据                             | 小文件可直接留存并记哈希，大文件（权重、模型、日志等）只存引用与哈希，校验时复算；配置、基线或评估口径任一变化均使下游判定失效 |
| `Gate Verdict & Waiver`     | 阶段验收结论与人工豁免记录                                       | 绑定证据哈希、规则版本与判定者；豁免须记录理由与签署人                                     |
| `Prompt & Knowledge Snapshot` | 阶段实例化 prompt 与知识路由结果快照                              | 随阶段不可变留痕（Immutable Snapshot），解释“当时为何这样执行”；依赖变化时标过期并重新初始化        |
| `Job`                       | 长耗时任务的异步作业句柄与生命周期状态                                 | 独立持久化，脱离 MCP session 存活，支持重启后继续轮询或取消                            |


### 4.2 工作区目录布局

以下目录树表达各核心数据对象的磁盘分区与隔离边界（文件内部字段与 `aNN/` 下各阶段细分产物名在实现期确定）：

```text
<workspace>/.axq/                     # 可通过配置移出业务仓库；run 内一律使用相对路径
├── index.json                        # run 索引与当前 run 指针
└── runs/<run_id>/                    # 单次 QAT 接入的独立隔离工作区（Run）
    ├── SFLContext.json               # 运行期权威上下文（SSOT 入口）
    ├── state/                        # 审计记录（journal）与派生人读摘要（Derived View）
    ├── context/                      # 归一化输入基线（项目、模型、数据集、需求约束）
    ├── prompts/<stage>/              # 各阶段实例化 prompt 快照（不可变留痕）
    ├── knowledge/                    # 知识路由结果快照（不可变留痕）
    ├── stages/<stage>/               # 阶段状态与按次隔离的 attempt 目录
    │   └── aNN/                      # 单次尝试（只增不改）：输入证据、产物、大文件引用与本轮判定
    ├── gates/                        # 各阶段当前生效的 gate 结论（指向对应 attempt）
    ├── jobs/                         # 异步长任务句柄与运行状态
    ├── rollbacks/                    # 回退记录
    └── waivers/                      # 人工签署的跳段 / 带缺陷推进豁免记录
```

### 4.3 状态一致性与读写权限

- **单一事实来源与派生视图分离（Single Source of Truth vs. Derived View）**：`SFLContext` 与审计记录作为系统状态的唯一权威来源（SSOT），人读状态摘要等仅作为可随时删除重建的派生视图（Derived View）。当声明状态与磁盘实际产物出现偏差时，通过一致性核验（State Reconciliation）显式报告缺口，不静默以磁盘文件为准。
- **原子持久化（Atomic Persistence）**：状态与索引类数据的更新须保证原子可见性，避免并发读操作读到半写或损坏状态。
- **访问控制与写所有权（Write Ownership）**：


| 逻辑对象                    | MCP / CLI | Agents  | Human  |
| ----------------------- | --------- | ------- | ------ |
| 运行上下文、审计记录、gate 结论、作业状态 | 读写        | 只读      | 只读     |
| 阶段工作产物（当前 attempt 下）    | 只读（校验用）   | 写       | 只读     |
| 需求约束与人工豁免签署             | 只读 / 落盘记录 | 只读（可提请） | 写 / 签署 |
| Prompt 与知识路由快照          | 写（生成）     | 只读      | 只读     |


## 5. 接口能力面与交互约定

**本节定义能力分组与交互语义，而非冻结协议。** 正式工具命名、JSON Schema、错误码枚举与 CLI 参数表，在接口实现阶段由源码类型定义导出。

> 状态说明（2026-11-26）：详细设计总览 [00_axera-qat-mcp_overview.md](details/00_axera-qat-mcp_overview.md) 已将工具命名进一步统一为 `<resource>.<action>`（`env.doctor`、`run.*`、`stage.*`、`job.*`、`kb.*`），并细化补充了 `run.status`、`run.reconcile`、`stage.confirm` 与 `job.sync`。

### 5.1 MCP 候选能力分组

所有阶段内操作统一使用 `stage.` 前缀，避免 `stage` / `subflow` / `step` 多前缀混用引起歧义（图 1 中 `enter()`、`check()` 为对应简写）：


| 能力分组    | 代表工具（草案）                                           | 核心职责                                       | 改写状态      |
| ------- | -------------------------------------------------- | ------------------------------------------ | --------- |
| 环境自检    | `doctor`                                           | 探测运行环境、工具链能力与缺失项，划定本次 run 边界               | 否         |
| 生命周期    | `init`、`export`、`resume`                           | 创建 run、导出交接包、恢复前核验一致性                      | 是 / 否 / 是 |
| 阶段与步骤驱动 | `stage.enter`、`stage.next`、`stage.submit_step`    | 入段初始化计划、读取当前未完成任务包、提交单步产物并做语法校验            | 是 / 否 / 是 |
| 校验与豁免   | `stage.check`、`stage.waive`                        | 执行段末语法/语义 gate；记录人工签署的跳段或带缺陷豁免             | 是         |
| 受控流转    | `stage.update`                                     | 仅执行注册表允许的 `advance` / `retry` / `rollback` | 是         |
| 作业与知识辅助 | `job.status`、`job.cancel`、`kb.search`（可选）          | 轮询/取消长任务；执行遇错时按需检索知识库（预取由服务端自动完成）          | 否 / 是 / 否 |


关键交互约定：

1. **职责不可混用**：`stage.enter` 只初始化阶段计划、`stage.next` 只读不推进、`stage.submit_step` 只做单步语法校验、`stage.check` 才做段末 gate。
2. **拒绝任意修改**：状态变更只能通过语义化动作完成，不提供任意字段 patch 接口。
3. **响应自引导**：每次工具返回除业务结果外，统一携带当前所处阶段/状态、阻塞原因及推荐下一步动作（`next_actions`），使 Agent 无需猜测流程。
4. **安全写语义**：架构上要求写操作具备并发冲突检测与幂等重试能力，避免多方覆写或超时重发导致的重复推进。

### 5.2 交互时序示意（以进入 S2 编写量化配置为例）

假设前置阶段已通过，Agent 在 S2 执行量化配置步骤的典型交互顺序如下：


| 顺序  | 参与者         | 动作                             | 服务端响应 / 状态变化                                |
| --- | ----------- | ------------------------------ | ------------------------------------------- |
| 1   | Agent → MCP | `stage.enter`（进入 S2）           | 初始化本段 prompt、规则与计划摘要；`next_actions` 指向读取任务包 |
| 2   | Agent → MCP | `stage.next`（读取任务包）            | 返回当前任务组、步骤验收条件与匹配经验文档；**不推进进度**             |
| 3   | Agent（本地）   | 依据任务包生成量化配置并计算哈希               | 产物落到当前 attempt 目录；MCP 不替 Agent 写业务配置        |
| 4   | Agent → MCP | `stage.submit_step`（提交单步产物与哈希） | 执行单步语法检查（结构、位宽、模块名等）；通过才推进该步，不通过则原步重试       |
| 5   | Agent → MCP | 重复取组直到完成，随后调用 `stage.check`    | 执行段末 gate，写出结论与下一步建议                        |


### 5.3 CLI 与 Python Service API 定位

- `Python Service API` 是统一进程内服务入口；`MCP Server`（面向 Agent）与 `CLI`（例如 `ax_qat`，面向人工终端与 CI）均为其轻量封装，共享同一套编排引擎与 run 状态存储，不新增独立业务逻辑。
- `CLI` 负责人工查看进度、CI 流水线门禁（含 `--strict` 拦截）、人工豁免签署与离线一致性核验（`reconcile`）；支持人读摘要与机器可读 JSON 两种输出，结果与日志流分离，便于脚本消费。

## 6. 故障恢复策略


| 异常情形                  | 架构处置原则                                                  |
| --------------------- | ------------------------------------------------------- |
| 初始化中断                 | 保证 run 初始状态原子落盘；残留不完整目录由自检能力识别并清理                       |
| 进程重启 / 换 Agent 接手     | 读取人读摘要与权威状态 → 执行产物与状态核验 → 直接依据 `next_actions` 续跑，无需对话历史 |
| 状态与磁盘产物冲突             | 以核验报告标明缺口并将受影响状态标为不可信（`dirty`），要求重验 gate，不静默覆盖          |
| 语义 gate 无人确认          | 阶段停留在未通过状态并在下一步指引中提示需人工确认，不自动豁免                         |
| 外部工具链缺失（pulsar2 / 板端） | 对应阶段标为 external / 待外部完成，交付状态显式封顶，不假装通过                  |
| Prompt 或知识依赖过期        | 依赖指纹变化时标记快照过期，推进前强制重装配，旧快照保留可追溯                         |


## 7. 刻意留白与未验证项

### 刻意留白（不纳入架构文档）

- **`SFLContext` 及各持久化文件的内部精确 Schema**：由源码类型定义（如 Pydantic / dataclass）作为单一事实来源维护。
- **MCP 正式工具清单、参数 Schema、错误码表与 CLI 退出码**：在接口实现与规格冻结阶段由源码导出。
- **AXERA QAT 默认阶段注册表（S0–S9 各段具体产物清单与检查规则）**：属于业务域配置而非通用架构，待与远端 `QAT.axera` 及 `pulsar2` 实际输出对照后单独落文档或直接以代码注册表维护。

### 未验证项

- 本架构全部流程、模块交互与恢复策略均为设计提议，尚未在远端开发主机实现并执行端到端验证。
- 业务阶段划分及 external 阶段边界尚未与 `QAT.axera`、`QAT.Ultralytics` 及 `pulsar2` 实际运行产物核对。
- 正文引用的两张 SVG 架构图此前仅完成几何与身份校验，尚未完成人工目检。

### 2026-11-30 实施复核

已在远端通过 Python、CLI、stdio MCP 验证 YOLO26n 的八个 Core 阶段，并实测跨会话作业接手、上游证据漂移和回退。完整架构还包括 S8 编译和 S9 板测，本轮交付上限为 `core_delivered`。[设计符合性与实测证据](../analysis/01_axera-qat-mcp_design-conformance.md)
