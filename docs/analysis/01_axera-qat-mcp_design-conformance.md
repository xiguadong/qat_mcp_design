# Core 与恢复流程的设计符合性审查

## 审查结论

**当前结论（2026-11-30）**　远端 `main@144b223edb68` 已完成本轮 Core 与恢复流程的设计复核。最初的验收把阶段用例通过当作设计签收，漏掉了默认配置、包依赖方向和旧运行的规则语义。返工后，三个用户入口都默认走 S0–S7，旧 S4 能由一个全新会话接手并推进到 S5，要求人工签署的对照组仍被拦住。[本轮分项验收与证据](../process/01_axera-qat-mcp_acceptance.md)

2026-11-30 在 `devhost` 复核时，YOLO26n 已有一次真实的 S0–S7 交付记录。对同一软件的恢复候选做设计审查，另行发现影响使用入口、历史可重现性和交付可信度的问题。此前 M0、M1 各五项用例通过的结论仍可在原始记录中复查。仅凭这些用例，无法判定包依赖方向、历史快照以及其他授权和交付路径是否符合设计。[阶段验收记录](../process/01_axera-qat-mcp_acceptance.md)

审查以需求、架构及总览为起点，分别核对五份专题详设与当期范围。下表记录第一次复核时的事实，后续修订与复测另记。原始对照对象为 Core 签收提交 `082365095493`、错误模块归位提交 `2770b28f54e3`，以及 `1a1c608` 上尚在开发的 M2 工作树。源码路径均相对远端项目根目录。

## 首轮对照与退回原因

| 设计依据 | 复核对象 | 首轮查到的事实及影响 |
| --- | --- | --- |
| 需求 §1、架构 §3、总览 §5.3，详设 03 | 默认入口和八个 Core 阶段 | 明确指定 Core 时，八个阶段的名称、次序与实物证据吻合。常规 `init` 取 `registry/loader.py` 中的冒烟默认值，默认直接进入 S2，使普通调用者错过了 S0–S7 的完整路径。 |
| 架构 §2、总览 §2、详设 01 包间依赖矩阵、详设 02 §1 | Python Service、引擎与错误模型 | CLI 与 MCP 共用服务入口。引擎仍构造 `ServiceResponse`，注册表和知识库反向导入 `api.errors`。单独把顶层 `errors.py` 移回 API 没有恢复设计要求的依赖方向。 |
| 架构 §4.1–4.2、详设 01 §3.1 | 已建运行的阶段规格 | `specs_snapshot` 仅存概要。服务重启时按名称重读当前包的配置，同名配置更新后，原运行无法从快照恢复原规则及步骤。 |
| 架构 §4.1–4.2、总览 §3、详设 04 §1.3 | 阶段提示和知识快照 | 现有 `stage.next` 生成可读 TaskPack，引用静态 Markdown 并标明参考性质。入段时未封存原文，实测任务包无两个快照引用，打包也拿不到当时的提示和知识内容。 |
| 架构 §4.2–4.3、详设 01 §7.4 | 人员接手入口 | 当时的实际运行目录只有机器状态和分散的产物。M2 新增的导出命令可临时生成摘要，默认运行目录缺少 `state/STATE.md`。完整中文交付报告另有专门的验收场景。[报告待办](../process/00_axera-qat-mcp_plan.md#6-待办) |
| 总览 §3.3、详设 02 的 `stage.confirm`、详设 05 门禁聚合 | 人工逐项裁决 | 测试夹具同时含一条已过语法规则与一条未定的必审语义规则。只签已过语法项就得到整段 `pass`，原始检查仍显示语义项 `undetermined`。该路径已退回。 |
| 架构 §1.2、总览 §3.3、详设 03 交付范围与详设 05 证据绑定 | 最终封顶 | 在已通过的上游产物发生变化后，受查候选的 `stage.update(finalize_core)` 仍返回 `core_delivered`、`integrity=clean`。交付需像跨段推进一样重新核验证据。 |
| 架构 §4.3、详设 01 §7.4、详设 02 的 `run.export` | 交接归档 | 代码按文件大小扫描运行目录，包内缺少设计要求的外部证据路径、大小、哈希清单。导出目标的检查也未隔离权威记录。 |
| 架构 §6、详设 01 恢复策略、详设 02 作业工具 | 换会话、回退与长作业 | 已在隔离工作区观察到原 MCP 进程退出后真实训练仍在运行。回退复测还需分别核对失效投影、旧文件和重入 attempt。证据见分阶段验收记录。 |
| 总览 §3.1、详设 01 的调度循环 | 声明式作业 | 受查候选能用 `stage.enter` 显式启动训练子进程。阶段规格中声明的 `exec_mode=job` 未经独立作业适配器驱动，通用调度循环只处理了 `op`。两条入口需分别验证。 |

此外，独立评审抽查到可选规则可能影响整段真值、失败动作缺少可直接使用的回退目标、空证据的豁免，以及重提已接纳步骤后的下游失效传播。这些问题分别关联详设 05 §6、03 §5、02 §3.3.8 和 01 的重试规则。原始评审为远端 `cache/design_review_20261130/independent.md`，其中的行号对应开发中快照。

## 复现证据与范围

远端 `cache/design_review_20261130/probe/` 保留初审用的独立小规格和原始输出，可以分别复查默认入口、部分确认及末段封顶。该夹具检验控制流。真实模型、官方规范校验和编译配置的实物记录位于 `cache/m1_model_20261130/final/`，恢复演练位于 `cache/m2_review_20261130/`。

开发中的复验已取得两组实物结果。第一次八轮训练完成后，验收脚本在读取 checkpoint 时缺少目标仓导入路径，作业终态为失败。修正验收脚本后另开工作区重跑。原 MCP 服务退出后，新客户端读到训练进程仍在运行，新会话从 S4 接手，实际同步了最佳权重和选型文件并推进到 S5 待进入。协调者独立复核 36 项上游文件及引用哈希、一道同步回执、8 轮训练指标和新 Agent 的 MCP 记录。物理权重 SHA-256 为 `ecb0cad66e201cc0beffb8acb5f5874888b8aed58385fcb8721a1cde374bf275`。详见 `cache/m2_review_20261130/round3/handoff/independent_handoff_verified.json`。

在同一个已通过 S7 的真实 YOLO26n 运行副本上，协调者分别在封顶前和封顶后改变 S0 的浮点指标文件。返工中的候选在前一种情形拒绝封顶，在后一种情形经核验撤回当前交付标记。还原原始字节、重新核验并显式封顶后，两次都恢复为 `core_delivered`，S7 原 Gate 的 SHA-256 保持一致。证据为 `cache/design_review_20261130/premerge_before.log` 和 `premerge_after.log`。

修订后再次使用官方校验器产生的 S6 真实告警时，人审入口仍把内置处理函数承担的语义项当成硬语法。提交 `4687d63` 改为读取该次 Gate 冻结的 `rule_level`。同一个 warning-only 运行的两个副本分别由测试签署人通过和驳回，新的不可变判定与决定一致，严格推进只放行前者，MCP 自签均被拒绝。该测试签署仅用于隔离验收运行。详见 `cache/design_review_20261130/rule_level_pass/` 和 `rule_level_fail/`。

本轮仅验收到 Core 和恢复。S8 编译、S9 板测待设备指定，第二架构模型、知识图谱与项目适配脚本治理按计划后续触发。密码学审计链、公共乐观锁、幂等键与完整六维指纹按计划后置。普通运行的证据绑定、不可变提示快照和人读状态各有独立设计依据。[推进范围与裁剪](../process/00_axera-qat-mcp_plan.md)

## 如何解读设计中的数量和历史记录

| 设计中的约定 | 本轮的适用口径 |
| --- | --- |
| 详设 03 的十个默认阶段 | 完整设计含八个 Core 阶段和两个外部阶段。本轮按 D3 交付 S0–S7。显式选择 `smoke` 可复现 M0 的三段链。Core 的 `compile_config` 产物是编译配置，到 S8 才会实际编译 `.axmodel`。[D3 与 M3 范围](../process/00_axera-qat-mcp_plan.md#4-待拍板决策清单仅-5-项) |
| 总览 §5.1 的版本与历史 | `spec_version` 是阶段规格的版本。运行绑定到当时规格的实际内容哈希。旧运行有可比对的规范归档时按哈希恢复，无法证实时仍可读取、导出已有记录。封存功能上线前的 attempt 只能标记为 `legacy_unsealed` 重建任务说明。 |
| 详设 01、04 对回退的描述 | 历史 attempt 与实物哈希用于复现当时发生的事。现在还能用哪些结果，由当前状态和导出中的失效标记说明。回退后重入建立新 attempt，二者可以分别查证。 |
| 详设 01 的 `STATE.md` 与用户提出的运行报告 | 基础状态页可显示进行到哪个阶段、证据是否可信、下一步该做什么。完整报告还需汇总模型指标、官方校验及告警处置，并由未参与运行的人验收。[运行报告待办](../process/00_axera-qat-mcp_plan.md#6-待办) |

## 修订后的逐项复核

修订与复测由 Codex 和可见 Orca 终端内的 dsh-tui（`axera/deepseek-flash`）完成。Codex 独立检查了源码依赖、真实 MCP 交互、Git 历史以及产物字节和哈希。以下行号对应远端提交 `144b223edb684bee7efa01e53effcd6685c1f4e1`。源码位置相对 `src/axera_qat_mcp/`。本节的证据目录记为 `cache/design_review_20261130/accepted/144b223edb684bee7efa01e53effcd6685c1f4e1/`，归档、测试运行与工作区各自隔离。

| 设计依据 | 修订后的行为及复核证据 |
| --- | --- |
| 需求、架构 §3、详设 03 | 从全新工作区分别经 Python、CLI、MCP 初始化，三者均从 `float_baseline` 开始，共八段。显式 `smoke` 从 `quant_config_design` 开始，共三段。`registry/loader.py::profile_from_snapshot` L497 从冻结内容恢复规格，`load_profile_by_fingerprint` L400 按哈希匹配旧归档。见 `entry/summary.json`。 |
| 总览 §3、详设 02 §1 | `api/context.py::CallContext` L21 承载可信通道，`api/errors.py::ServiceError` L207 拥有公开错误约定，`api/envelope.py::ServiceResponse` L77 统一封装结果。引擎返回 `models/outcomes.py::EngineActionResult` L94。独立扫描 61 个 Python 文件，所查业务包对 API、CLI、MCP 的反向导入为 0，CLI/MCP 对存储和引擎的直接导入为 0。真实 MCP 客户端发现 16 个工具，每个都给出输入及输出 Schema。见 `layers/structural.json` 和 `package/check.json`。 |
| 架构 §4、详设 01 的调度与持久化 | `engine/scheduler.py::Scheduler.drive` L85 依次驱动声明的步骤。单独的 MCP 场景让一个 YAML 声明的真实子进程读取刚提交的文件并计算哈希，重启客户端后同步，只有一个作业和一份回执，下一任务组可读。`runner/adapters.py::resolve_launch_plan` L224 与 `runner/job_manager.py::launch` L254 分别负责适配和启动。`store/txn.py::UnitOfWork.commit` L139 与 `store/run_store.py::RunStore.recover_run` L165 实现写入与中断恢复。见 `declared/summary.json`。 |
| 架构 §4.2、详设 04 §6–7、详设 02 的 `stage.next` / `stage.refresh` | `knowledge/assembler.py::seal_knowledge_snapshot` L414、`seal_prompt_snapshot` L482 封存正文与引用。新进程读到相同任务包，读取前后 10 个运行文件的哈希一致。人为改写提示文件得到 `STATE_SNAPSHOT_CORRUPT`。另在独立安装树更新一篇知识原文，`stage.next` 返回 `STATE_SNAPSHOT_STALE` 并给出刷新动作。本次刷新沿用 `a01`，revision 从 2 升至 3，原文件保留且可验哈希。见 `snapshots/validated.json` 和 `refresh/summary.json`。 |
| 详设 05 §6、详设 03 的症状路由、详设 02 的裁决接口 | `gate/evaluator.py::aggregate` L81 只用必检规则决定段末真值。`gate/routing.py::select_failure_routes` L39 从实际失败项选择重试或回退。`engine/recovery.py::confirm` L1620 把签署人、逐条决定、规则版本及证据绑定到新的判定；`waive` L1960 核对授权及证据。MCP 拒绝自签，受信 CLI 可签署。见本目录的 `waive/` 及下文的真实告警复测。 |
| 详设 01 的失效传播与交接、详设 03 的交付范围 | `engine/flow_engine.py::_propagate_step_rerun` L2242 处理依赖步骤。`_delivery_chain_findings` L2956 核验交付链。已交付的真实运行分别在封顶前、封顶后改变上游文件，两次都阻止错误交付。S6 回退到 S2 后 60 项历史文件及引用逐项相同；交接归档中三项外部证据可按清单核验。见 `recovery_rollback.log`、`recovery_delivery_before.log`、`recovery_delivery_after.log`、`recovery_archive.log`。 |
| 详设 01 §3.1、详设 02 的错误与历史恢复 | `registry/loader.py::specs_snapshot` L587 保存完整有效值和显式人审声明。对照四个随 wheel 发布的历史归档与原 Git 提交的 YAML，声明和内容均吻合。用新服务读取此前被错误拦截的真实 S4，复核得到 `pass`，无需人签；旧 Gate 的 SHA-256 与 36 项上游记录均保持一致。见 `source_projection.json` 和 `legacy/archived_policy.json`。 |
| 详设 02 §1 的统一信封及只读接手 | `api/service.py::QatService._dispatch_request` L874 在选择运行规格时转换领域错误。真实 MCP 请求引用缺失或无效规格，分别得到 `REGISTRY_STAGE_NOT_FOUND`、`REGISTRY_SPEC_INVALID`。刻意损坏已建运行的规格后，仍可查询及导出；恢复返回 `STORAGE_CORRUPTED_SSOT`，状态文件逐字节相同。见 `boundary/summary.json`。 |

远端保留了具体布局差异。详设 01 的 `store/fs_store.py` 在实现中对应 `store/run_store.py` 和 `store/txn.py`。执行端在 `runner/`，旧 `jobs/` 模块负责已有调用的导入兼容。总览的 23 个工具中，本轮提供 16 个 MCP 工具和受信通道的 `stage.waive`；五个 `rule.*` 与可选 `kb.search` 属后续范围。手动刷新纳入本轮，使用已封存的规格、语料和证据摘要；完整六维自动刷新、公共并发版本参数与幂等重放仍按计划后置。

## 真实告警与恢复的签收结果

真实 Core 的 `valid` 复验从空工作区按默认路径走完 S0–S7，并获得 `core_delivered`。协调者再次直接调用官方 `verify_qat_onnx.py -c` 核验 YOLO26n 的交付 ONNX，得到 0 error、0 warning、1,025 个节点。模型 SHA-256 为 `a15731f8bb3236927ec3c269a22a600e9ae4a5dcacfe80ca7df385d3834e64db`。逐一核对 AX650 编译配置中的 22 个节点名均存在；同一批 COCO8 验证输入的浮点与最终 ORT mAP50–95 分别为 0.6880 和 0.6175。实物复验位于远端 `cache/m1_review_20261130/144b223edb684bee7efa01e53effcd6685c1f4e1/delivered/`。[指标口径与评估样本](../process/01_axera-qat-mcp_acceptance.md)

在同一提交上，协调者对官方校验器产生的一条真实 S6 告警分别签署通过与驳回。普通 MCP 调用代签被拒，当前待签清单与签署后的不可变判定都记录了具体规则，严格推进只在通过的副本成功。见 `signed_pass/`、`signed_fail/` 与 `signed_results.json`。

全新 dsh-tui 会话从磁盘查到 S4 的作业，完成了跨会话的真实八轮训练接手。接手前原服务已退出，新进程仍能看到训练在运行。新会话同步一次后通过 S4，最终停在 S5 待进入；只产生一份同步回执，36 项上游文件及引用均保持原值。定版的中文状态页写明已通过 5/8 个阶段。可复查 `handoff/independent_handoff_verified.json`、`handoff/takeover_wire.ndjson` 和 `handoff/.axq/runs/yolo_handoff/state/STATE.md`。[运行报告的后续验收](../process/00_axera-qat-mcp_plan.md#6-待办)

对旧记录的兼容有明确范围。来源可由 Git 归档核实的 M0/M1 规格按当时的声明执行。早期 v2 自定义快照缺少声明来源时，状态会标明 `legacy_unknown`，执行保留已记录的人审要求。对新建运行，单独移走源 YAML 并重启服务，隐式与显式人审的两份规则仍分别得到 `pass` 与 `undetermined`。见 `policies/policy_provenance.json`。
