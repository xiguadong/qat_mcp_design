# axera-qat-mcp 阶段验收目标

> 本文件为 `M0`–`M3` 定义可复现的验收场景。签收依据包含两部分，各用例的实际结果，以及当期实现与 `docs/design/` 对应条款的核对记录。[项目推进计划](00_axera-qat-mcp_plan.md)
>
> **状态**：基线拟定于 2026-11-27。2026-11-30 开始在 `devhost` 实施；下表登记各用例的验收状态，§5 保留各次复测结果。

原基线用里程碑实测结果判断设计是否落实。2026-11-30 复核后修订口径。各项实测只签收其覆盖的行为。涉及分层、状态、产物或协议的交付，还需引用对应设计条款，列出已实现、经计划延期和实际偏差。影响阶段裁决或历史恢复的偏差需退回复测。[设计符合性审查](../analysis/01_axera-qat-mcp_design-conformance.md)

## 1. 验收分级口径（禁止混用）

遵循 [AGENTS.md](../../AGENTS.md) §10 要求，每条验收结论必须标明实际达到的验证级别，不以低级别测试替代高级别验证：

| 级别 | 名称 | 覆盖范围 | 不能用来证明什么 |
| --- | --- | --- | --- |
| `L1` | 静态与单元测试 | `pytest` 单测、Pydantic 模型校验、mock 流程流转与规则函数测试 | 不能证明真实模型可跑通或 Agent 交互好用 |
| `L2` | 冒烟闭环 | 在 `devhost` 上用最小模型（如 Conv-BN-ReLU）或小样例走通 CLI + MCP 全流程 | 不能证明复杂真实模型的精度与部署兼容 |
| `L3` | 真实模型 Core 实跑 | 在 `devhost` 上由真实 Agent 通过 MCP 驱动目标仓库完成 `S0`–`S7` 及真实 `AXERA_QUANT_SPEC -c` 校验 | 不能证明 Pulsar2 编译与开发板实测通过 |
| `L4` | 外部工具链与板端 E2E | 经实际 `pulsar2 >= 3.4` 编译产出 `.axmodel` 并在目标开发板完成精度与时延实测 | 无（达到此级方可声明 `e2e_verified`） |

## 2. 验收靶子与证据基线

- **已确认存在于 `devhost` 缓存的只读参考资源**（取证见 [03_qat-stages §1.1](../design/details/03_axera-qat-mcp_qat-stages.md#L13-L22)）：
  - `QAT.axera@4195cbd6f19f`（含极简 `minimum/minimum_demo.py` 与 `resnet50/`）
  - `QAT.Ultralytics@4c9f2a9413cf`（含 YOLO11/YOLO26 配置、`train_qat.py`、`export.py`、`validate_onnx.py`）
  - `AXERA_QUANT_SPEC@d84e6ca`（含 `src/verify_qat_onnx.py`，支持 `-m` 与 `-c/--check-value`，退出码 `0/1/2`，注意 `warn` 不改变退出码 `0`）
- **靶子安排**：
  - `M0` 冒烟靶子：`QAT.axera/minimum/minimum_demo.py`（或等价极小 Conv-BN-ReLU 模型）+ `AXERA_QUANT_SPEC/src/verify_qat_onnx.py`；无需大型数据集，秒级可复现。
  - `M1`/`M2` 真实模型靶子采用默认候选 `QAT.Ultralytics` 的 YOLO26n。2026-11-30 已确认 `~/workspace/ultralytics_export/.validation/weights/yolo26n.pt` 可读，SHA-256 为 `9b09cc8bf347f0fc8a5f7657480587f25db09b34bf33b0652110fb03a8ad4fef`。同级 `datasets/coco8/` 的训练和验证划分各有 4 张带标注图片。
- **留痕红线**：每项验收通过必须记录远端 commit、运行环境、执行命令、核心输出摘要及远端 `cache/<topic>_<YYYYMMDD>/` 下的原始日志路径。

## 3. 分阶段验收用例

### 3.1 M0 最小可跑骨架验收

目标：证明“引擎 + CLI + 薄 MCP Server”在 `devhost` 上能真实驱动一个最小流程，且能拦住真实语法错误。

| 编号 | 验收场景 | 级别 | 触发动作 | 客观通过标准 | 当前状态 |
| --- | --- | --- | --- | --- | --- |
| `AC-M0-01` | 建仓、单测与环境自检 | `L1` | 在 `devhost` 独立 `cache/venv/` 运行 `pytest` 与 `ax_qat doctor` | 单测全绿；`doctor` 准确输出当前 Python/PyTorch/ONNX/`AXERA_QUANT_SPEC`/Pulsar2 可用性，缺工具显式报缺项而不崩溃 | 通过（2026-11-30） |
| `AC-M0-02` | 最小正向流程闭环 | `L2` | 通过 CLI 依次执行 `init → stage enter → next → submit → check → update(advance)` 走通至少 2 个冒烟阶段 | `.axq/runs/<run_id>/SFLContext.json` 原子更新，产物与 SHA-256 落盘可读，`next_actions` 指引与实际下一步一致 | 通过（2026-11-30） |
| `AC-M0-03` | 单步语法 Gate 负向拦截 | `L2` | 故意提交非法位宽或缺少必填字段的 `quant_config.json` 给 `stage.submit_step` | 返回 `ok=false` 且含明确 `rule_id` 与原因；当前步骤不推进、状态不被破坏；修正后重提可通过 | 通过（2026-11-30） |
| `AC-M0-04` | 最小 MCP Agent 实跑 | `L2` | 启动最小 MCP Server，由 AI Agent 仅通过 MCP 工具走完 M0 冒烟流程（含导出极小 QuantONNX 并校验） | 全程无需人工手改 `.axq/`；目标参考仓库源码保持 `git status` 干净（零改动） | 通过（2026-11-30） |
| `AC-M0-05` | 进程退出后状态还原 | `L2` | 终止 CLI/MCP 进程后重新执行 `ax_qat status` | 仅凭磁盘 `.axq/` 完整恢复当前阶段、已完成步骤、产物引用与下一步动作 | 通过（2026-11-30） |

### 3.2 M1 真实模型 Core 链路验收

目标：证明项目核心价值——能用一套确定规则与经验包，把**一个真实模型**从浮点基线一路稳健推进到合规 QuantONNX 与编译配置，并封顶为 `core_delivered`。

| 编号 | 验收场景 | 级别 | 触发动作 | 客观通过标准 | 当前状态 |
| --- | --- | --- | --- | --- | --- |
| `AC-M1-01` | 基线冻结与算子审计（`S0`–`S1`） | `L3` | 对靶子模型跑完 `float_baseline` 与 `quantizability_audit` | 落盘冻结浮点指标、评估口径与 FX `%node.name` 索引表；能识别不在 `AXQuantizer.OPS` 的算子或导出阻断项，不静默忽略 | 通过（2026-11-30） |
| `AC-M1-02` | 配置校验与导出对齐（`S2`–`S5`） | `L3` | 编写量化配置、运行 PTQ/QAT 导出 `opset >= 21` QuantONNX，并故意注入 1 次错误配置或错误权重 | 配置内不存在的 `module_names` 或非法位宽被 `S2` 拦截；配置/权重错配被哈希绑定拦截；正常路径产出 PyTorch vs ORT 数值与指标对照报告 | 通过（2026-11-30） |
| `AC-M1-03` | QDQ 规范核验与告警不漏放（`S6`） | `L3` | 在 `qdq_compliance` 真实调用 `AXERA_QUANT_SPEC/src/verify_qat_onnx.py -c`（含正常模型与故意构造违规/告警样例） | `error > 0` 必判 `fail`；`error == 0` 且存在 `warn` 时**不得自动判 `pass`**，必须输出告警清单并要求显式处置或人工确认 | 通过（2026-11-30） |
| `AC-M1-04` | 编译配置核验与 `core_delivered` 封顶（`S7`） | `L3` | 基于当前 `S5` QuantONNX 生成 `pulsar2_config.json` 并完成 `S7` 校验 | 校验 `model_type=QuantONNX` 且配置中引用的节点名全部存在于当前 ONNX；无本地 Pulsar2/板端时 run 显式封顶为 `core_delivered`，不宣称 `e2e_verified` | 通过（2026-11-30） |
| `AC-M1-05` | Agent 端到端实跑体验复盘 | `L3` | 由 AI Agent 走完靶子模型 `S0`–`S7` 后进行人工复盘 | 产出 1 份简短复盘记录（工具调用回合数、卡点、冗余步骤、有效/无效规则清单），并据此修订下一期计划或精简详设 | 通过（2026-11-30） |

### 3.3 M2 换 Agent 接手与回退验收

目标：覆盖 [需求说明](../design/00_axera-qat-mcp_requirements.md) 第 2、3 条核心目标——出问题能定位回退、换 Agent 接手无需对话历史。

| 编号 | 验收场景 | 级别 | 触发动作 | 客观通过标准 | 当前状态 |
| --- | --- | --- | --- | --- | --- |
| `AC-M2-01` | 无对话历史换 Agent 接手 | `L3` | 在 `S3` 或 `S4` 中途结束原 Agent 会话，开启全新无历史会话调用 `run.status` / `run.reconcile` 续跑 | 新 Agent 准确识别当前断点与已有证据，直接继续未完成步骤，未无故重跑已完成上游阶段 | 通过（2026-11-30，§5.7） |
| `AC-M2-02` | 磁盘产物篡改/缺失识别 | `L2` | 手工修改或删除某已通过阶段的落盘产物，执行 `run.reconcile` 或尝试推进 | 核验识别 SHA-256 失配或文件缺失，标明缺口并置状态不可信（`dirty`），阻断跨段推进 | 通过（2026-11-30，§5.7） |
| `AC-M2-03` | 异步长任务跨会话接手 | `L3` | 启动训练或导出长作业后关闭会话，新会话查询 `job.status` 并在作业结束后执行 `job.sync` | 作业脱离原会话继续运行；`job.status` 只读返回真实进度；`job.sync` 复算产物哈希并完成状态入账 | 通过（2026-11-30，§5.7） |
| `AC-M2-04` | 精准回退与下游失效传播 | `L2` | 在 `S5`/`S6` 触发回退至 `S2`（`stage.update(rollback)`） | `S3`–`S6` 既有判定与依赖证据全部标为 `stale`；历史 `aNN` 目录完整保留不被覆盖；重入 `S2` 开启新 attempt | 通过（2026-11-30，§5.7） |
| `AC-M2-05` | 人工确认与 CLI 专属豁免边界 | `L2` | 分别经 MCP 与 CLI 调用 `stage.waive`；并在 `--strict` 模式下尝试强推未通过阶段 | MCP 调 `stage.waive` 被拒（`forbidden`）；CLI 签署豁免后持久化签署人与理由；`--strict` 下无通过且无豁免的推进被硬拒绝且不改状态 | 通过（2026-11-30，§5.7） |

### 3.4 M3 外部阶段与按需扩展验收

| 编号 | 验收场景 | 级别 | 触发动作 | 客观通过标准 | 当前状态 |
| --- | --- | --- | --- | --- | --- |
| `AC-M3-01` | Pulsar2 编译与板端实测闭环（`S8`–`S9`） | `L4` | 本地运行或经 `external_intake` 导入 `pulsar2 >= 3.4` 产物 `.axmodel` 与板端精度/时延报告 | `.axmodel` 与上游 ONNX/配置哈希绑定一致、板端与浮点口径对齐、人工 `stage.confirm` 通过后方升格为 `e2e_verified` | 待环境就绪 |
| `AC-M3-02` | 第二模型复用验证 | `L3` | 使用与 M1 不同架构的第二个真实模型完整跑通 `S0`–`S7` | 核心流程引擎代码无需针对模型硬编码修改，差异全部收口在配置、模型侧脚本与知识条目中 | 按需触发 |
| `AC-M3-03` | 按需治理能力（仅立项引入后生效） | `L2` | 若引入图谱知识库或 `rule.*` 项目适配脚本治理，按对应需求补立专测 | 图谱检索命中不改 gate 真值；未人工锁盘的适配脚本不能单独把阶段判为 `pass` | 按需触发 |

## 4. 首期明确不纳入验收的封顶项

以下机制在 `docs/design/details/` 中有展开设计，但**刻意不纳入 `M0`–`M2` 验收门槛**，避免在核心链路跑通前消耗精力：

- Pulsar2 工具链编译实测与开发板上板评测（归 `M3`，无设备时统一封顶 `core_delivered`）；
- LLM 动态生成项目适配检查脚本及 5 态审批/4 重沙箱/5 重防自我放行机制（`details/05` 的 `rule.*` 体系）；
- 知识库轻量图谱层与 6 维 `deps_fingerprint` 自动刷新（`M1` 先用静态 Markdown 按阶段挂载）；
- `journal.ndjson` 哈希链、多写入者乐观锁 `expected_revision` 与 `idempotency_key` 重放缓存。

## 5. 验收记录表（实测后回填）

> 每次完成验收后追加一行，保留历史记录；结论被新版本取代时追加新行，不删除旧记录。

| 日期 | 里程碑 | 验收编号 | 验证级别 | 远端 Commit | 结论 | 实测摘要与远端 `cache/` 证据路径 |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-27 | 基线拟定 | — | — | — | 当时尚无实测记录 | 后续记录列在下方。 |
| 2026-11-30 | M0 开发快照 | AC-M0-01、05 | L1 / L2 | 提交前；`engine/flow_engine.py` SHA-256 前缀 `fe1e4e9f49d4` | 退回修订 | 在新的 workspace 运行 `ax_qat doctor` 后出现 `.axq/`。CLI 和 MCP 均通过三阶段正向流程；独立进程 `status --evidence` 只能看到阶段判定，遗漏 3 个已完成步骤和 4 个证据。见 `cache/m0_review_20261130/first_{cli,mcp}.log`、两个运行目录中的 `restart.json`、`doctor_readonly_before_fix.txt` 与 `rejected_flow.sha256`。 |
| 2026-11-30 | M0 开发快照 | AC-M0-02 的 retry 分支 | L2 | 提交前的第二轮复核 | 退回修订 | 配置检查通过后请求 retry，在重入前立即 advance 仍成功。修订后同一序列返回拒绝，旧状态保持，重入创建 `a02`。可执行复现与两次结果分别在 `cache/m0_review_20261130/retry_check.py`、`first_retry.log`、`second_retry.log`。 |
| 2026-11-30 | M0 | AC-M0-01～05 | L1 / L2 | `5abb019de92a` | **5 项通过** | 27 个测试通过。CLI 和 stdio MCP 各自从空目录跑完三个阶段，重启后均恢复全部步骤与证据。正式证据目录、参数与分项结果见 §5.2。 |
| 2026-11-30 | M1 候选 | AC-M1-03 | L3 | `a5904bf4be3b` | 退回修订 | 45 个测试全过。对实际 YOLO 图注入一处 DQ scale 偏差得到官方 0 error、1 warn（规则 3.4）。不处置时 MCP 返回 `undetermined`。提交逐条处置、填入 Agent 确认字符串后，`stage.check` 却返回内部 TypeError。定位到远端 `engine/flow_engine.py` L1267 把规则中的告警数量当作可迭代文字。输入、调用及原始响应在 `cache/m1_review_20261130/a5904bf4be3bdb64a9df1b5c60059cacd4a158e6/warn_claim/`。 |
| 2026-11-30 | M1 候选 | AC-M1-04 | L3 | `a5904bf4be3b` | 退回修订 | 首个运行 `run_20261130_c62ac0` 已返回 `core_delivered`。其配置列出的 172 个节点都存在，但输入处理器将实物的 FLOAT `x` 写成 U8，且使用了另一套字段名。用目标仓 `.codex/skills/axera-quantonnx-config/scripts/generate_axera_config.py` 对同一 ONNX 独立生成配置，得到 FP32、NCHW 和 22 个精度覆盖节点。原运行按历史保留。证据见上条提交的 `delivered/`、`review_pulsar2.json` 与 `config_generation.log`。 |
| 2026-11-30 | M1 | AC-M1-01～05 | L3 | `082365095493` | **5 项通过** | 47 个测试通过（169.62 秒）。独立验收 14 项检查全部成功，含完整正向链、原配置兼容、真实告警与错误、逐条告警处置、错权重、缺指标、错误配置格式与未知部署节点。逐项日志与模型数值见 §5.3–5.4。 |
| 2026-11-30 | M2 恢复流程签收 | AC-M2-01 至 05 | 01、03 为 L3，其余 L2 | `144b223edb68` | 5/5 通过 | 全新会话接手真实 YOLO26n 八轮 QAT，核对回退、证据损坏、签署及豁免。原失败判定和修订后复测证据见 §5.6–5.7。 |

### 5.1 远端环境与校验对照（2026-11-30）

实测主机为 `devhost`，项目根目录为 `~/workspace/axera-qat-mcp`。进入该目录后执行 `. cache/project-env.sh`。项目内 `cache/venv/bin/python` 为 Python 3.10.12，使用 PyTorch 2.6.0+cu124、ONNX 1.19.1、ONNX Runtime 1.21.0、Pydantic 2.14.4、MCP SDK 1.30.0 和 pytest 9.1.1。主机可见两张 RTX 4090。默认 PATH 缺少 `pulsar2`，另一个只读环境中的 `~/workspace/ultralytics_export/.venv/bin/pulsar2 version` 返回 8.0（`718b376e`）。版本探测证据在 `cache/m0_review_20261130/{environment.txt,pulsar_version.log}`。用户已确认本轮只验收到 Core 与恢复流程，目标板指定后另做板测。

协调者在 `cache/m0_review_20261130/reference/` 独立运行最小模型。原版 `QAT.axera@4195cbd6f19f` 的 `minimum/minimum_demo.py` 在额外的浮点 BatchNorm 导出时报 `ConversionError`。保留参考源码，仅在实验副本中跳过该浮点导出并加入一次校准前向后，实际生成 7 节点 QuantONNX（2 个 Q、3 个 DQ）。官方 `src/verify_qat_onnx.py -m <model> -c` 对正常图返回 0（0 error、0 warn），对只改变一处 DQ scale 的图也返回 0（0 error、1 warn），对移除中间张量声明的图返回 1（6 error）。详见同目录 `minimum_quant_only.py`、`make_verifier_controls.py`、`export.log`、`verify_quant_only.log`、`warn.log` 与 `error.log`。这些是校验器对照，业务入口的验收结果单列于 §5。

### 5.2 M0 签收（2026-11-30）

签收版本为 `5abb019de92a3cbb3fbaa4cf1b8fd8fe07f834d0`。以下路径以远端项目为根。完整记录保存在 `cache/m0_review_20261130/5abb019de92a3cbb3fbaa4cf1b8fd8fe07f834d0/`，包版本清单为上一级的 `venv.freeze`。核对前后源码仓以及两个 Git 参考仓均干净，源码提交中 `cache/` 的文件数为 0。另从该提交的 Git 归档构建 wheel，装入仅含基础依赖的新 venv；安装后的 `ax_qat doctor` 能列出缺少的 PyTorch、ONNX、ORT 和 ONNXScript，并保持 workspace 未创建。证据在 `cache/m0_review_20261130/clean_package/`。

| 用例 | 实际动作与结果 | 证据 |
| --- | --- | --- |
| AC-M0-01 · L1 | 项目 venv 安装本仓入口，`ax_qat --version` 返回 0.1.0。全量 pytest 为 27 passed（98.85 秒）。指定工具路径、自检工具缺失两种情况均符合实际；在不存在的 workspace 执行 doctor 后该目录仍不存在。 | `pytest.log`、`doctor.json`、`doctor_missing.json` |
| AC-M0-02 · L2 | 从空 workspace 依次运行配置、导出、QDQ 三段。CLI 按返回的主动作推进，最终 revision 为 11。重试后原通过判定失效，提前 advance 被拒绝，重入创建 `a02`。 | `cli/cli.ndjson`、`cli/hashes.json`、`retry/calls.ndjson` |
| AC-M0-03 · L2 | 提交非法 `S3` 位宽及错误 SHA-256。前者返回 `rule_id` 与原因；两次拒绝前后 `SFLContext.json` 的字节与当前步骤完全一致。重提正确配置成功。 | `cli/cli.ndjson`、`cli/bad.json` |
| AC-M0-04 · L2 | Codex 通过官方 Python MCP SDK 连接独立 stdio server，发现 8 个工具，13 次业务调用走完三段。以参考仓 `minimum/config.json` 为输入，CPU 导出 8 输入/输出通道、16×16 的 Conv-BN-ReLU，opset 21，种子 0、20 次校准。导出图含 7 个节点，2 个 Q、3 个 DQ；官方 `-c` 返回 0 error、0 warn。CLI 和 MCP 生成的 ONNX SHA-256 均为 `31f85e9efb258405ebac88f57018e33474c21bb69d867e1bb9218ea6aeeddfe7`。 | `mcp/mcp.ndjson`、`mcp/hashes.json`、`mcp/.axq/runs/review_mcp/stages/qdq_compliance/a01/artifacts/qdq_spec_report.json` |
| AC-M0-05 · L2 | 结束原客户端和 server 后，以新 CLI 进程执行 `status --evidence`。三段的步骤、四项产物引用及 SHA、末态与下一步均能从磁盘还原。对每个登记文件独立复算字节数与 SHA-256 均匹配。 | `cli/restart.json`、`mcp/restart.json`、两个运行目录的 `hashes.json` |

复现从项目根目录执行 `. cache/project-env.sh`。正式运行入口为 `bash cache/m0_review_20261130/verify_candidate.sh <检查名>`，检查名依次为 `pytest`、`doctor`、`cli`、`mcp`、`retry`。重复验收可用 `python cache/m0_review_20261130/review.py cli <新的证据目录>` 或将 `cli` 改为 `mcp`，保留旧记录。每次 CLI 的完整命令、退出码及输出保存在 `cli.ndjson`，MCP 每次调用的参数与响应保存在 `mcp.ndjson`。

实现与返工由可见 Orca 终端内的 dsh-tui（`axera/deepseek-flash`）完成；Codex 在 `devhost` 独立验收。修订位置为远端 `src/axera_qat_mcp/engine/flow_engine.py` 的 `FlowEngine.doctor`（L208）、`status`（L511）、`_advance`（L1265）与 `_retry`（L1377），均对应上述提交。M0 的完成状态只覆盖冒烟 profile。

### 5.3 M1 的独立对照与退回记录

- 2026-11-30 在缓存 `QAT.Ultralytics@4c9f2a9413cf` 上运行 `eval.py float --weights <yolo26n.pt> --data <coco8.yaml> --imgsz 640 --batch 2 --device 0 --rect False --pycoco False --end2end True`。4 张验证图共 17 个实例，得到 mAP50–95 0.6880、mAP50 0.9039。评估脚本为目标仓 `scripts/eval_backends/float.py::main`（L29），调用 `YOLO.val`（L58）。输入清单与输出在远端 `cache/model_inputs_20261130/{inputs.sha256,float_preflight.log}`。
- 核对另一份已有 YOLO 图时，官方 `-c` 检出 1 error、8 warn。补全中间张量声明后返回 0 error、8 warn，返回码为 0。对齐 Split 边界上同存储类型的 Q/DQ 参数后返回 0 error、0 warn。原图、只修形状与修正 Split 的结果用于校验告警路径；本轮新 checkpoint 的数值另行实测。证据在 `cache/m0_review_20261130/verifier_reference_yolo.log` 及 `cache/m1_review_20261130/{inspect_historical.py,historical_shape.check,historical_split_aligned.check,historical_parity.json}`。
- S1 第一次算子审计已退回。实跑脚本导出了 1,399 个 FX 调用节点，却提取了 13 项其他静态算子，覆盖表为空。协调者对 `ultralytics/utils/ax_quantizer.py::AXQuantizer.OPS`（L419，目标仓 `4c9f2a9413cf`）按类体解析，实际为 16 项。原始对照保存在 `cache/m1_review_20261130/initial_ops_check.log`、`initial_op_audit.json` 与 `check_quantizer_ops.py`。
- 复核 FX 的采集点又发现一处误判。上述 1,399 个节点来自插桩后的 `prepared.graph`，用它校验原版 accuracy 配置会误报 12 个卷积名缺失。协调者在实际 `AXQuantizer.annotate` 入口截取选择器看到的图，加载同一份 YOLO26n 权重后计得 601 个 `call_function` 节点；29/29 个配置选择器均存在，运行原 `annotate` 后它们全部带有量化标记。正式训练可直接使用原版 accuracy 配置。参考 `ultralytics/utils/qat_utils.py::prepare_pt2e_qat_model`（L51、L81–88；`QAT.Ultralytics@4c9f2a9413cf`）；独立原始证据在 `cache/m1_review_20261130/{at_annotation.py,at_annotation.log,annotation_entry.json}`。
- 独立 PTQ 使用同仓 `scripts/eval_backends/ptq.py` 的实验副本。将 L145 校准样本来源改为训练划分，保留 L191 的验证划分。原版 accuracy 配置、640×640、batch 2、4 张训练图校准，转换后在 4 张验证图上得到 mAP50 0.8966、mAP50–95 0.6612。脚本和原始日志在 `cache/m1_review_20261130/ptq/{ptq_disjoint.py,ptq.log}`。
- 业务入口复现了两个独立负例。S1 注入实际量化器未直接覆盖的 `aten.tanh`，未提交处置说明时被拦截。S2 把真实选择器改为不存在的 FX 名，检查返回 `fail`，尝试推进后状态文件逐字节相同。另将上游配置合法的 `module_names: null` 被误拒、S0 经验文档正文字段为空、S5 对缺少 ORT 指标的报告缺乏内容校验三项退回。证据在 `cache/m1_review_20261130/{precheck_tanh,precheck_module,early}/` 和模型实跑的 `logs/mcp_run.ndjson`。
- 从实际 QAT checkpoint 独立导出与实跑者得到相同的 slim 文件（SHA-256 `563f08e7b612e0d781b68f75832c760c0e51faa83e2cace00c3f0c860a3eeb7b`）。本轮图经形状推断仍有 8 条 Split 告警。对 6 个下游量化边界对齐参数后，修正图 SHA-256 为 `a15731f8bb3236927ec3c269a22a600e9ae4a5dcacfe80ca7df385d3834e64db`。在同一组 4 张图上，目标仓 `eval.py convert` 的 mAP50–95 为 0.6158，修正图 `eval.py onnx` 为 0.6175。两个后端的 6 个原始输出逐图逐头最低余弦为 0.998245，最大绝对差为 25.2033（P4 分类输出）。冻结的 4×3×640×640 数组与官方 dataloader 输入逐字节相同。原始记录见 `cache/m1_review_20261130/export/`、`802463f4c4684b1f5415fb9ff8d511b44c005fe9/science/`、`a5904bf4be3bdb64a9df1b5c60059cacd4a158e6/final_parity/`，后两者相对 `cache/m1_review_20261130/`。

### 5.4 M1 的正式运行与复测（2026-11-30）

远端运行 `run_20261130_4a167c`（项目名 `yolo26n_core_final`）保存在 `cache/m1_model_20261130/final/.axq/`。dsh-tui 的 `axera/deepseek-flash` 经 stdio MCP 使用上述同一轮实际 PTQ、QAT 与导出的冻结输入重新完成八阶段，S6 再次执行官方校验器，S7 改用目标仓原生生成器。清单为 `cache/m1_model_20261130/final_run.json`。协调者从空 workspace 重放同一组实物证据，独立读取 ONNX Runtime 输出、核对代码提交并对每项登记文件复算 SHA-256 和大小。

| 环节 | 实测结果 |
| --- | --- |
| S0–S2 | 4 张验证图、17 个目标。原始 FX 有 601 个调用，416 个归入直接量化模式。另有 9 类形状算子及 3 类被动算子，覆盖报告保留节点清单。目标 `AXQuantizer.OPS` 共 16 项，原版 accuracy 配置的 29 个具名选择器全部命中。正式训练沿用先前冻结的等价配置（仅省略三处显式 null，SHA-256 前缀 `9383fe1b51c7`）；上游配置原文件另从生产入口验证通过。 |
| S3–S5 | 训练划分 4 张图，验证划分 4 张图，SHA-256 交集为 0。QAT 为 1 epoch、batch 2、640×640，训练内验证 mAP50–95 为 0.63567，选中 checkpoint 的 SHA-256 为 `74528bb93fa80f0387dcf7d3db828dda88e16fdffcdff3218e7355b6fc5a8505`。同口径 mAP50–95 依次为浮点 0.6880、PTQ 0.6612、转换后 PT2E 0.6158、修正后 ORT 0.6175；对应后两者的 mAP50 为 0.8448、0.8433。 |
| S6–S7 | 最终图为 opset 21，有 1,025 节点，Q/DQ 各为 280/390，BatchNormalization 为 0。官方 `verify_qat_onnx.py -m <aligned.onnx> -c` 为 0 error、0 warn。正式 `pulsar2_config.json` 指向同 SHA 的图，`model_type=QuantONNX`、AX650、FP32/NCHW，22 个被引用节点全部存在。配置 SHA-256 为 `447a76179bb4d74f0ef98a8d22f644525da6398732a1ede03f5bea62c15cddae`。 |
| Agent 复盘 | 正式 transcript 有 44 次业务调用，包括 8 次 enter、8 次 next、8 次 submit、8 次 check、10 次 update，以及 init 和 status 各一次。最终 8 个 attempt、14 个步骤、25 条物理证据，revision 34。首轮踩到的 null 兼容、经验正文为空、错误 FX 采集时机、告警处理与编译配置格式均有退回记录。在下一期接手演练中直接从状态发现作业，详见[计划 §5.2](00_axera-qat-mcp_plan.md#52-yolo26n-实跑对接手流程的调整)。 |

修订提交为 `082365095493d16474ce753b96574a3253de25de`。远端 `src/axera_qat_mcp/ops/fx_audit.py::audit_fx_ops` L60 核对覆盖，`gate/m1_rules.py::rule_ort_parity_schema` L522、`rule_qdq_warning_disposition` L614 检查对齐与告警处置，`ops/pulsar2_schema.py::validate_pulsar2_config` L36、`ops/pulsar2_config.py::lint_pulsar2_config` L34 检查 S7。复现入口为项目根目录下的 `bash cache/m1_review_20261130/verify_m1.sh <检查名>`。各检查的标准输出、MCP 请求响应和正式产物复核保存在 `cache/m1_review_20261130/082365095493d16474ce753b96574a3253de25de/`。模型端训练、导出和评估日志在 `cache/m1_model_20261130/logs/`，完整复盘在同级 `review.md`。小样本精度仅适用于这次 COCO8 划分。

### 5.5 接口错误模块归位（2026-11-30）

按[接口详设 §1 的包布局](../design/details/02_axera-qat-mcp_interface-spec.md)将 `ServiceError` 与错误码映射迁至远端 `src/axera_qat_mcp/api/errors.py`，提交 `2770b28f54e3fd2a4f69c3e89be6064b9cf070e7`。该版本中 `ErrorSpec` 位于 L13，`error_spec` 位于 L83，`exit_code_for` 位于 L88，`ServiceError` 位于 L92。CLI、MCP、引擎和内置操作均已更新导入。协调者从该提交的归档构建 wheel，在解包后的安装布局导入新模块，确认哈希错误仍对应 `gate_failed` 和退出码 5。公开接口、MCP 协议及门禁拒绝相关的 16 个测试通过。证据在 `cache/m2_review_20261130/error_layout/{commit,wheel_check.txt,targeted.log}`。

### 5.6 恢复流程候选与设计退回（2026-11-30）

M2 首个集成提交为 `f756a693c869bbaa5774a1d8ac252924c242ba0f`。在其形成前，协调者用独立 CLI 和真实 stdio MCP 在隔离工作区复现了上游证据缺失仍能跨段、人工签错规则仍能通过、末段封顶漏查上游实物等问题。原始工作树及退回依据见[设计审查记录](../analysis/01_axera-qat-mcp_design-conformance.md)。各项 AC 以合入返工后的同一提交复验为准。

| 对象 | 已取得的中间证据 |
| --- | --- |
| L3 无历史接手与异步作业 | 原服务退出后，独立客户端读到实际训练 PID。新 Agent 调用了 `run.status`、`run.reconcile`、`job.status`、`job.sync`、`stage.check` 和 `stage.update`。8 轮真实训练选中第 1 轮，S4 通过后停在 S5 待进入。权重与选型文件的哈希全部匹配，同步仅产生一份回执。详见 `cache/m2_review_20261130/round3/handoff/independent_handoff_verified.json`。 |
| L2 漂移与回退 | 已通过 S7 的 YOLO26n 实物出现上游漂移时，修订候选拒绝封顶。交付后发现漂移也会撤回当前交付标记。另在 S6 回退至 S2，首两个阶段仍有效，再次进入 S2 开启 a02，60 项历史文件和物理引用的哈希均保持原值。详见远端 `cache/design_review_20261130/premerge_before.log`、`premerge_after.log`、`rollback_snap_mask.log`。 |
| L2 人工治理与交接归档 | 真实 S6 告警可由测试签署人逐项通过或驳回，严格放行与当前签署决定一致，MCP 直接签署被拒。导出实测给出了 3 个外部证据引用和哈希，并保护运行的权威文件。记录在远端 `cache/design_review_20261130/rule_level_pass/`、`rule_level_fail/`、`premerge_archive/`。 |
| 故障注入与真实模型复验 | 加入事务恢复的提交 `e031349` 通过 11 项针对性测试，但真实 Core 回放在 S0 就失败。新登记的输入仅在事务内暂存，同次执行的绑定操作未读到该输入。已退回修订，保留 `cache/m1_review_20261130/` 下该提交对应的 `valid/wire.ndjson`。 |
| 分层与快照复验 | 初次重放 API 分层改动时，对照保留的分层候选发现其错误码目录缺少 21 项，涉及 M2 的签署、作业和快照错误。恢复目录后，独立 MCP 协议探针又发现 `6d2ea8a` 仅在 `stage.refresh` 暴露了计划后置的公共并发参数。候选已退回；两次拒收依据分别见远端 `cache/design_review_20261130/error_catalog_crosscheck.json`、`accepted/6d2ea8a636664f0d84fe20072b3606214f8e7405/REJECTED.txt`（后者相对同一审查目录）。 |
| 验收脚本校正 | 新旧知识快照兼容用例最初读错了历史伴随文件的字段层次，另有用例保留了旧 CLI 参数与工具数。按封存文件的实际 `pack.knowledge_refs`、当前 CLI 和可发现工具重做断言。原错误与复测保留在远端 `cache/design_review_20261130/interfaces_55dc.log`、`refresh_scope_candidate.log`、`refresh_fixture_fix.log`。 |
| 历史 S4 接手 | `1b1c1ac` 可在新建运行中完成 Core，重接 M1 留下的运行时却把序列化的默认 `always_human` 当成了原 YAML 明确要求的人审。真实八轮训练成功，checkpoint 哈希、配置绑定、评估绑定和文件名全部匹配，S4 仍返回 `undetermined`。已按 AC-M2-01、03 退回，原判定与真实 MCP 交互保留在 `cache/design_review_20261130/accepted/1b1c1ac16b639a0059b44d017af2e7f7250b2b19/REJECTED.json` 和同目录 `handoff/`。 |
| 历史 S4 接手复现（`6d2ea8a`，等待修订） | 在已退回候选 `6d2ea8a` 的 `handoff/` 运行上重做 AC-M2-01、03：原会话在 S4 作业启动后关闭，新会话经 stdio MCP 接手。`run.reconcile`（`dry_run`、`verify_hashes`、`probe_jobs`）核验 13/13 证据、0 error、1 warning（作业 succeeded 未入账）；`job.status` 读到 PID 已退出且 `exit_code=0`。按实际 `next_actions` 依次执行 `job.sync`（修订 20，单份 `sync_r20.json`）与 `stage.check`，S4 仍返回 `undetermined`（`gv_qat_training_a01_0021`，修订 21）；`stage.next` 只把 `next_actions` 指回 `stage.check`，形成回路。原因与上一条同源：`profile_source=history` 从 `stages/history/axera_qat_m1@082365095493.json` 恢复规格时，序列化的默认 `confirmation_policy=always_human` 被判为显式声明，`sem.stage.s4.checkpoint_binding` 与 `syn.builtin.evidence_exists_and_hash` 均为 `undetermined`；MCP 侧 `stage.confirm` 返回 `AUTH_CONFIRM_CHANNEL_RESTRICTED`，语法级 `undetermined` 亦不可人签（`GATE_SYNTACTIC_REVERIFY_REQUIRED`）。运行停在 `qat_training`/`awaiting_confirm`，未进入 S5、未重跑 S0–S3、未签署豁免；`sealed_upstream.json` 的 S0–S3 哈希保持不变。S4 重量与选型哈希 `b7868a603e1a0afc0a1a9230ebf975d6c4a2c710b38b571fb8015f7d2efe0fdc`（17,326,175 字节），选中第 1 轮，mAP50-95 `0.63567`。修订后应从 S4 重跑 `stage.check`，`pass` 后 `stage.update advance`，使 `pending_enter_stage_id=quant_onnx_export` 并停在 S5 待进入。原始交互、摘要与判定见 `cache/design_review_20261130/accepted/6d2ea8a636664f0d84fe20072b3606214f8e7405/handoff/{takeover_wire.ndjson,takeover_summary.json}`，驱动脚本为 `cache/m1_review_20261130/takeover_driver.py`。 |
| 历史 S4 接手复现（`1b1c1ac`，等待修订） | 在同一 `1b1c1ac` 候选的 `handoff/` 运行上重做 AC-M2-01、03，全程仅用真实 stdio MCP：3 个会话、每次发现 16 个工具，业务调用为 `run.status`×2、`run.reconcile`、`job.status`、`job.sync`、`stage.check`。`run.status` 读到修订 19、`qat_training`/`awaiting_job`、作业持久化仍为 `running`；`run.reconcile`（`verify_hashes=true`、`probe_jobs=true`）复算 13/13 证据、0 error、1 warning（作业 succeeded 未入账），把作业状态从 `running` 探成 `succeeded`，修订 20，报告 `state/reconcile_r0019.json`；`job.status` 读到 PID 已退出、`exit_code=0`、`sync_required=true`。按实际 `next_actions` 依次执行 `job.sync`（修订 21，单份 `sync_r21.json`，登记 `ev_s4_best_ckpt` 与 `ev_s4_ckpt_selection`）与 `stage.check`，S4 仍返回 `undetermined`（`gv_qat_training_a01_0022`，修订 22）。四项绑定检查全部为真（`checkpoint_sha256`、`config_binding_id`、`eval_binding_id`、`selected_path_basename`），但 `sem.stage.s4.checkpoint_binding` 与 `syn.builtin.evidence_exists_and_hash` 均因 `confirmation_policy=always_human` 判 `undetermined`，`recommended_route=confirm`。本次已把根因定位到字段级：`profile_source=history` 从 `stages/history/axera_qat_m1@082365095493.json`（指纹 `3370df78ab8d`，与 run 的 `spec_sha256` 一致）恢复规格时，该归档把模型默认 `always_human` 物化进全部 32 条规则，`StageProfile.model_validate` 将其判为显式声明（`explicit=True`）；当前包 YAML（指纹 `7f1c8d45e534`，文件 SHA-256 `04ac89f4bc52f709`）S4 取值同为 `always_human` 但 `explicit=False`，故不触发人审，`gate/evaluator.py` L20 正是依 `model_fields_set` 判显式。`rule_set_version` 由 `registry/loader.py::_rule_descriptors` 计算且不纳入该字段，两种语义共用 `rsv1:829dfc19b4952f89`；S0–S3 在同一版本号下的判定既无该字段又为 `pass`，说明当期判定未取归档规格。MCP 侧 `stage.confirm` 按设计被 `AUTH_CONFIRM_CHANNEL_RESTRICTED` 拒绝，语法级 `undetermined` 亦不可人签。运行停在 `qat_training`/`awaiting_confirm`，未进入 S5、未重跑 S0–S3、未签署豁免；`sealed_upstream.json` 36 项复算一致（23 个文件逐字节一致、13 个证据引用一致）。S4 训练 8 轮选中第 1 轮，权重 SHA-256 `a26f0ecd1aa002aae65dad3a3c3c811245e38e15a35a754face8630ab019b0fd`（17,326,175 字节），选型文件 `2158cfd78cbee5b1278a7abc39327839aae3e26b34625209433b07f689eae31b`，mAP50-95 `0.63567`。原始交互与摘要见 `cache/design_review_20261130/accepted/1b1c1ac16b639a0059b44d017af2e7f7250b2b19/handoff/{takeover_wire.ndjson,takeover_summary.json}`，驱动脚本与三次请求单为 `cache/takeover_20261130/{drive.py,phase1.json,phase2.json,phase3.json}`。修订后应从 S4 重跑 `stage.check`，`pass` 后 `stage.update advance`，使 `pending_enter_stage_id=quant_onnx_export` 并停在 S5 待进入。 |

### 5.7 M2 恢复流程复测（2026-11-30）

复测版本为 `144b223edb684bee7efa01e53effcd6685c1f4e1`。本节路径相对远端 `cache/design_review_20261130/accepted/144b223edb684bee7efa01e53effcd6685c1f4e1/`。运行环境与只读模型沿用 §5.1。训练取 YOLO26n、COCO8 的四张训练图和四张验证图，执行八轮 QAT。跨进程调用均经真实 stdio MCP，签署与豁免另外验证受信 CLI。

| 用例 | 实际动作与结果 | 证据 |
| --- | --- | --- |
| AC-M2-01 · L3 | 原服务退出后，全新 `dsh-tui` 会话仅凭工作区，通过 `run.status` 找到 S4 和作业；`run.reconcile` 验证 13/13 条证据。同步后按提示检查、推进，停在 S5 待进入。S0–S3 的 36 项历史文件及产物引用逐项一致。 | `handoff/old_session_closed.json`、`handoff/takeover_wire.ndjson`、`handoff/independent_handoff_verified.json` |
| AC-M2-02 · L2 | 分别改写和删除已通过步骤的证据。对账给出具体问题，状态转为 `dirty`，推进返回 `STATE_DIRTY_REQUIRES_RECONCILE`。在真实 Core 的独立副本上，篡改 S0 同时验证了封顶前拒绝、封顶后撤回交付标记。恢复字节并重新核验后可显式封顶，S7 原判定文件的哈希未变。 | `dirty/wire.ndjson`、`missing/wire.ndjson`、`recovery_delivery_before.log`、`recovery_delivery_after.log` |
| AC-M2-03 · L3 | 原 MCP 服务 PID 2734329 已退出，独立进程仍查到训练 PID 2734494 在运行。实际训练 8 轮，选中第 1 轮，验证集 mAP50–95 为 0.63567。新会话的 `job.sync` 在 revision 20 登记权重与选型文件，只生成一份回执。再次同步返回 `JOB_ALREADY_SYNCED`，状态字节相同。最终 revision 为 22。 | `handoff/independent_live_status.json`、`handoff/training/qat/results.csv`、`handoff/wire.ndjson`、`handoff/independent_handoff_verified.json` |
| AC-M2-04 · L2 | 从 S6 执行回退到 S2，S3–S6 当前结果失效。重入 S2 创建 `a02`。独立比对的 60 项历史文件和产物引用逐项一致，导出中能区分已失效的结果。 | `rollback/wire.ndjson`、`recovery_rollback.log` |
| AC-M2-05 · L2 | MCP 调用豁免或代人确认均被拒。受信 CLI 签署后留下签署人、理由和证据。对真实 S6 告警分别签署通过与驳回，两份新判定均冻结逐条决定、规则版本与证据，严格推进只放行通过的一份。 | `waive/wire.ndjson`、`signed_pass/`、`signed_fail/`、`signed_results.json` |

原失败运行也做了就地重验。S4 保留原 `undetermined` 判定文件及其 SHA-256，复验同一份八轮训练的 checkpoint，得到新的 `pass` 并进入 S5 待进入。冻结规格的哈希为 `3370df78ab8d9ad608af841ab0ab25a96040127f7ec5d1f334f1474e5ea2b5ed`。新建的两份同名规格仅在人审声明上有差异；移走 YAML、重启服务后，隐式默认规则按证据通过，显式人审规则仍为 `undetermined`，两次运行的规格和规则版本哈希均不同。证据见 `legacy/archived_policy.json`、`policies/policy_provenance.json` 和 `source_projection.json`。

选中的 checkpoint SHA-256 为 `8e2f7186950b51f762d87f725ea2caf3297109d2eea3b539c7d0f57c84368be0`。跨会话新跑的权重和 §5.4 已签收的 ONNX 属于不同运行。新跑的 S4 训练日志有一条上游浮点调试 ONNX 导出跳过警告，作业退出码为 0；本次接手按用例停在 S5 待进入。原 Core 的最终 QuantONNX 已另行重跑官方校验，0 error、0 warning。该次接手的人工可读复盘保存在 `handoff/takeover_report.md`。接手人可直接打开 `handoff/.axq/runs/yolo_handoff/state/STATE.md`，其中标明当前通过 5/8 个阶段、S5 待进入及证据完整性。完整交付报告的验收场景已登记在[推进计划 §6](00_axera-qat-mcp_plan.md#6-待办)。

从远端项目根目录载入 `. cache/project-env.sh`。全量测试入口为 `python -m pytest -q`。本次复验在同一提交收集 214 项，分成六组使用独立临时目录运行，214 项通过、跳过 0 项。独立实物检查另有 13 个 Core 场景、9 个恢复与交付完整性场景，以及 2 个真实告警签署场景，均在同一干净提交完成。分别见 `core_results.json`、`recovery_results.json`、`signed_results.json`。全部 pytest 用例及输出见 `suite_groups.json`、`suite_results.json` 和六组 JUnit XML。实际场景的执行入口为 `cache/design_review_20261130/accept_candidate.py`（`core`、`recovery`、`signed`），新会话实跑的原服务、独立进程观测和交付核验脚本分别为 `cache/m2_review_20261130/{start_training,observe_live,verify_handoff}.py`。源码仓与两个 Git 参考仓均干净，源码仓跟踪的 `cache/` 条目为 0。见 `git_sources.json`。
