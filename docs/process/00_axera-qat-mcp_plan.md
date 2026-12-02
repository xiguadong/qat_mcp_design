# axera-qat-mcp 项目推进计划

> **定位**：本文件是项目的执行控制面，只规定**分期顺序、每期做什么与明确不做什么、以及需要人工拍板的极少数决策**；所有里程碑（`M0`–`M3`）与 [01_axera-qat-mcp_acceptance.md](01_axera-qat-mcp_acceptance.md) 的验收用例严格一一对应。
>
> **执行状态**（2026-11-30）：M0、M1、M2 各 5 项验收通过。本轮范围为 Core 与恢复流程，M3 板测待指定设备后启动。各期结论以[阶段验收记录](01_axera-qat-mcp_acceptance.md)为准。

## 1. 推进原则（三条硬约束）

1. **按模块落实设计**。架构与总览规定组件职责和依赖方向。实现某一模块时，检查对应详设中的接口、状态、持久化语义和失败路径。里程碑的裁剪以 §3 为据；交付时列出实际偏差及证据。[架构](../design/01_axera-qat-mcp_architecture.md) · [详细设计总览](../design/details/00_axera-qat-mcp_overview.md)
2. **代码即 Schema 权威，实跑驱动收敛**：具体字段、错误码与工具入参以远端源码（Pydantic 定义）为单一事实来源，回归 [架构设计 §7 刻意留白](../design/01_axera-qat-mcp_architecture.md#L290-L297) 的约定；用真实模型运行暴露的问题反向删改详设，而不是在纸面上追求完备。
3. **先切垂直闭环，后补治理加固**：先在 `devhost` 跑通一个能用的最小端到端切片，把动态脚本治理、图谱知识库、哈希链审计、并发乐观锁等高复杂度机制全部后置，直到真实使用证明确有需要再引入。

2026-11-27 的计划将详设列为“按需参考池”。2026-11-30 发现默认入口、接口分层和历史快照有偏差，已修订第 1 条和各期的设计依据。审查记录保留了当时的偏差和退回证据。[本轮设计审查](../analysis/01_axera-qat-mcp_design-conformance.md)

## 2. 里程碑总览（M0 → M3）

| 里程碑 | 目标定位 | 核心交付物（落于 `devhost`） | 对应验收章节 | 当前状态 |
| --- | --- | --- | --- | --- |
| **M0** | 最小可跑骨架（Walking Skeleton） | 远端建仓、极简状态引擎、8 个最小接口（Python API + CLI + 薄 MCP Server）、2–3 条基础语法检查 | [验收 §3.1](01_axera-qat-mcp_acceptance.md#31-m0-最小可跑骨架验收) | 已通过，`5abb019de92a`（5/5） |
| **M1** | 单模型 Core 链路贯通（`S0`–`S7`） | 精简版 8 个 `core` 阶段规格、核心哈希绑定、静态 Markdown 经验文档、`AXERA_QUANT_SPEC -c` 校验封装、封顶 `core_delivered` | [验收 §3.2](01_axera-qat-mcp_acceptance.md#32-m1-真实模型-core-链路验收) | 已通过，`082365095493`（5/5） |
| **M2** | 换 Agent 接手、长任务与回退恢复 | `run.resume` / `run.reconcile`、脱离会话异步 `job`、精准回退与下游 `stale` 传播、`stage.confirm` / CLI 专属 `stage.waive` / `--strict` | [验收 §3.3](01_axera-qat-mcp_acceptance.md#33-m2-换-agent-接手与回退验收) | 已通过，`144b223edb68`（5/5） |
| **M3** | 外部阶段与按需高级治理 | `S8`/`S9`（Pulsar2 编译与板端实测 / `external_intake`）、第二模型验证；图谱知识库与 `rule.*` 适配脚本治理按需启用 | [验收 §3.4](01_axera-qat-mcp_acceptance.md#34-m3-外部阶段与按需扩展验收) | 按需触发 |

## 3. 分阶段范围与裁剪边界

### 3.1 M0：最小可跑骨架（先验证交互形态与基本控制流）

- **本期要做（In-Scope）**：
  - 在 `devhost:~/workspace/axera-qat-mcp` 初始化源码仓库、`pyproject.toml` 与 `cache/venv/` 运行环境（遵守 [AGENTS.md](../../AGENTS.md) §9 远端 cache 边界）。
  - 极简 `SFLContext` 与目录落盘（单文件原子写 `SFLContext.json` + `stages/<stage>/aNN/` 留痕）。
  - **8 个最小接口**（1 个只读自检 + 7 个流程动作），由 `Python Service API` 统一实现、`CLI (ax_qat)` 与最小 `MCP Server` 薄封装：`env.doctor`、`run.init`、`run.status`、`stage.enter`、`stage.next`、`stage.submit_step`、`stage.check`、`stage.update`。
  - 声明式 `StageSpec` 最小加载器（先用 2–3 个精简阶段打通 `enter → next → submit_step → check → advance/retry`），接入 2–3 条硬语法规则（如量化配置 JSON Schema / 位宽枚举校验、产物文件存在性与 SHA-256 核验）。
- **明确不做（Out-of-Scope）**：
  - 不做 `journal.ndjson` 哈希链、乐观锁 `expected_revision`、幂等键 `idempotency_key`、`STATE.md` 折叠视图；
  - 不做异步 `job.*`、知识图谱、`deps_fingerprint` 刷新、`stage.waive`、`--strict`、任何 `rule.*` 项目适配脚本机制。
- **本期设计依据**　[01_sfl-engine](../design/details/01_axera-qat-mcp_sfl-engine.md)（包布局与状态字段名）、[02_interface-spec](../design/details/02_axera-qat-mcp_interface-spec.md)（统一返回信封与命名）。

### 3.2 M1：单模型 Core 链路贯通（S0–S7，用真实模型检验设计）

- **本期要做（In-Scope）**：
  - 按 `snake_case` 阶段 ID 落地 `S0`–`S7` 8 个 `core` 阶段最小规格（每段只保留必要步骤与产物，不追求一次填满详设全部可选字段）。
  - 落地 4 类真实高价值确定性检查：
    1. `S1` FX 节点名导出与 `AXQuantizer.OPS` 算子覆盖审计（防静默漏标）；
    2. `S2` 量化配置位宽与 `module_names` 存在性校验；
    3. 关键上游哈希绑定（`quant_config` / `checkpoint` / `quant_onnx_slim` 防错配）；
    4. `S6` 真实调用 `AXERA_QUANT_SPEC/src/verify_qat_onnx.py -c`，区分 `error`（硬拦截）与 `warn`（强制显式处置，不静默放过）。
  - 静态本地 Markdown 经验文档库（按 `stage_id` 直接挂载进 `TaskPack`，标注参考性质、不改 gate 真值）。
  - 显式交付封顶：`S0`–`S7` 完成后标记 `core_delivered`，明确标示 `S8`/`S9` 未测。
  - **强制复盘动作**：用真实 Agent 跑完一遍后，根据实测体感裁剪/修正不合理的阶段拆分或提示词结构。
- **明确不做（Out-of-Scope）**：
  - 不做异步 `job` 调度（M1 允许由 Agent 在本地执行短/中耗时脚本并提交产物与哈希）；
  - 不做 `S8`/`S9` 编译与上板、不做知识图谱与复杂检索排序、不做 `rule.*` LLM 生成脚本治理。
- **本期设计依据**　[03_qat-stages](../design/details/03_axera-qat-mcp_qat-stages.md)（四仓源码核对事实与 S0–S7 产物/规则清单）、[04_knowledge-prompt](../design/details/04_axera-qat-mcp_knowledge-prompt.md)（`TaskPack` 结构与 Markdown front-matter）。

### 3.3 M2：换 Agent 接手、长任务与精准回退

- **本期要做（In-Scope）**：
  - 补齐 `run.resume`、`run.reconcile` 与 `run.export`：磁盘产物哈希复算、识别漂移并置 `dirty` 阻断推进，保证换一个无对话历史的 Agent 能无缝续跑。
  - 补齐脱离会话的异步长任务：`job.status`、`job.sync`、`job.cancel`（先采用简洁 PID/状态文件落盘，满足训练/导出跨会话接手即可）。
  - 补齐跨段 `rollback` 与下游 `stale` 失效标记，保留历史 `aNN` 目录只增不删。
  - 补齐人工治理最小闭环：`stage.confirm`（语义确认）、CLI 专属 `stage.waive`（MCP 通道拒绝）与 `--strict` 门禁开关。
- **明确不做（Out-of-Scope）**：
  - 不强行引入 `journal` 密码学哈希链、多进程并发乐观锁或 6 维 `deps_fingerprint`，除非 M1/M2 实测出现并发写坏或快照过期事故。
- **本期设计依据**　[01_sfl-engine](../design/details/01_axera-qat-mcp_sfl-engine.md)（`reconcile` 与 `stale` 传播）、[02_interface-spec](../design/details/02_axera-qat-mcp_interface-spec.md)（通道权限校验与错误码）。

### 3.4 M3：外部阶段与按需高级治理（非首期承诺）

- **外部阶段闭环（随环境就绪推进）**：在 `devhost` 或外部主机具备 `pulsar2 >= 3.4` 与目标开发板后，接入 `S8 pulsar2_compile` 与 `S9 board_eval`（含 `external_intake` 外部产物导入核验），达成 `e2e_verified`。
- **多模型泛化**：在第二个不同架构模型上复跑整套流程，验证核心引擎与具体模型解耦。
- **按需触发的高级机制（未达触发条件不开发）**：
  - `details/04` 的轻量 YAML/JSON 知识图谱与 `kb.search` → 仅当静态 Markdown 超过 ~20 篇且按阶段挂载出现上下文噪音时引入；
  - `details/05` 的 LLM 生成项目适配检查脚本（`rule.*` 5 工具、`rsv1:`、4 重沙箱、5 重防自我放行）→ 仅当至少接入 2 个模型后、确认通用内置规则反复不够用且需要脚本沉淀时引入。

## 4. 待拍板决策清单（仅 5 项）

以下决策确认后即可立即启动编码；若暂不调整，默认按“推荐默认”推进并在 M0/M1 实测后复核：

| 编号 | 决策问题 | 选项 | 推荐默认 | 当前状态 |
| --- | --- | --- | --- | --- |
| `D1` | M0 冒烟与 M1 真实模型靶子选哪一个？ | A. M0 用 `QAT.axera/minimum` 冒烟 + M1 用 `QAT.Ultralytics`（YOLO11/26）；B. M1 直接用你指定的新业务模型 | **A**（`devhost` 已有源码缓存，启动零阻塞；若有指定新模型可随时替换 M1） | 已按 A 启动，YOLO26n 权重及 COCO8 路径已核实 |
| `D2` | M0 是否直接带最小 `MCP Server`？ | A. M0 同步出 `Python API + CLI + 最小 MCP Server`；B. M0 先只出 `Python API + CLI`，M1 再包 MCP | **A**（薄 MCP 包装成本极低，早一天让 Agent 真跑就能早一天发现交互设计问题） | 采用 A |
| `D3` | M1 的阶段划分策略 | A. 保留 `S0`–`S7` 8 个 `stage_id`，但每段只放 1–2 个最小步骤；B. 先合并为 4 大段，M2 再拆 | **A**（阶段 ID 保持稳定不返工，单段内容尽量薄，避免交互啰嗦） | 采用 A |
| `D4` | `devhost` Python 环境与测试工具链 | 在 `devhost` 实测确认可用 Python / PyTorch / ONNX / ORT 版本后，在 `cache/venv/` 隔离建环境 | 遵守 [AGENTS.md](../../AGENTS.md) §9，**开机探测后再定版本** | 实测 Python 3.10.12、PyTorch 2.6.0+cu124、ONNX 1.19.1、ORT 1.21.0、pytest 9.1.1 |
| `D5` | M3 高级治理（`rule.*`、图谱、`journal` 哈希链）启动条件 | A. 按需触发（至少完成 2 个模型实跑后再评估）；B. 纳入 M2 必做 | **A**（防止过早工程化再次拖垮进度） | 采用 A，按 §3.4 触发 |

## 5. 执行与反向修订节奏

每个里程碑严格按四步闭环推进，不跨期堆叠未验证代码：

1. **确定当期验收内容**。列出当期全部 `AC-*` 用例及其涉及的设计条款，写明对应入口、持久化产物和失败时应观察到的行为。[阶段验收目标](01_axera-qat-mcp_acceptance.md)
2. **在 `devhost` 增量编码与单测**。实现当期功能及对应的设计约束，按 §3 保留延期项。
3. **执行验收并留痕**：在 `devhost` 跑通当期验收项，把实际命令、commit 与结果摘要回填至验收文档，原始日志留存远端 `cache/`；
4. **反向收敛设计**：把本里程碑实跑暴露出的过度设计或设计错误直接标出，裁剪或更新对应文档，再开启下一里程碑。

### 5.1 本次远端执行安排（2026-11-30）

| 顺序 | 实现与资源 | 验收动作 |
| --- | --- | --- |
| 1 · M0 | 初始化源码仓与项目内虚拟环境。实现统一 Service、CLI、stdio MCP 及三个冒烟阶段。使用极小卷积模型和缓存的官方校验器。 | 从空运行目录分别走 CLI 和 MCP；提交错误配置、修正重提、校验导出的 ONNX、关闭进程重读状态。记录参考仓前后状态。 |
| 2 · M1 | 使用缓存的 `QAT.Ultralytics@4c9f2a94`、已有 `yolo26n.pt` 与 COCO8。按八个稳定阶段贯通基线、算子审计、配置、PTQ、QAT、导出对齐、规范核验和编译配置。 | 在同一评估集上复算指标；分别注入不存在的节点、错配哈希及真实校验器可识别的违规与告警。核对交付状态，记录工具回合与卡点。COCO8 只支持小样本结论。 |
| 3 · M2 | 在已通过的 Core 实现上补接手、对账、导出、异步作业、回退与人工裁决。 | 新会话从磁盘接手；修改产物验证阻断；跨会话同步真实作业；检查回退前后的证据与 attempt 目录，分别经 CLI、MCP 复测权限和严格模式。 |
| 4 · M3 | 按 §3.4 核实第二架构、编译器和目标板条件。 | 有对应证据时执行各自的用例；编译、板测及高级治理分别登记实际状态。 |

每期先由实现者提交候选版本，再由协调者按同一提交独立复测。复现失败时在远端 `cache/` 保存输入、预期、实测及日志，退回修订；在新提交上重跑失败项与相关正向链路，再登记结论。

### 5.2 YOLO26n 实跑对接手流程的调整

2026-11-30，实跑 Agent 在最终交付运行中发起 44 次 MCP 业务调用，8 个阶段各读取一次 TaskPack、提交一次阶段输入、检查一次。S1 的插桩位置、S2 对上游配置的兼容性、S5 的对齐口径和 S7 的生成工具实际影响了交付。修订后的阶段提示和规则保留这四项，S1 要求在 `AXQuantizer.annotate` 入参处采集选择器索引，S2 接受上游原版配置，S5 要求数值及指标齐全，S7 使用目标仓原生 Pulsar2 配置格式。

M2 的接手演练复用已封存的 S0–S3 输入和实际 QAT 训练入口。原会话需要在退出前将作业与当前步骤及预期产物登记在磁盘上。新会话从 `run.status` 读取断点、作业标识和下一步，再通过 `job.sync` 导入实际完成的 checkpoint。验收保留两次会话各自的 MCP 记录，并比对上游 attempt 中的文件和 SHA-256。

## 6. 待办

- [ ] **高优先级 · 为每次运行生成面向人的状态与交付报告**（2026-11-30 提出，待排期）。已有中文 `state/STATE.md` 可查阶段、完整性和下一步。可比较的指标、告警处置和交付产物仍分散在不同文件中，接手人需要逐项查找。运行期间和交付后，都应能从该次运行的产物目录直接打开一份中文报告。

  报告首页应写明模型、运行标识、更新时间、当前阶段、已完成工作、阻塞原因和下一步。遇到长作业、告警或回退时，写清作业进度、待谁处理、哪些旧结果已失效。交付时汇总同口径的浮点与量化指标、规范校验结果、交付文件路径和实测范围，明确标出尚待板测的项目。关键结论附对应证据路径。

  验收时，分别选取一个受阻的运行和一个已交付的运行，让未参与执行的人仅凭报告说明进展、阻塞或交付结论及下一步，并找到支撑结论的产物。报告中的阶段、告警数、指标与交付状态应能和同一运行的持久化记录逐项核对。
