# axera-qat-mcp Gate 规则体系与项目适配检查脚本详细设计

> 本文档位于 `docs/design/details/`，上承 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md)（总览与共享对象约定 v1 合稿冻结）与 [01_axera-qat-mcp_architecture.md](../01_axera-qat-mcp_architecture.md)，聚焦 `Gate & Reconcile Engine` 中的**两级 Gate 规则体系**、**LLM 生成项目适配检查脚本的受控目录与五态生命周期**、**统一规则执行协议**、**防“自我放行”与可复现治理机制**，以及**单步/段末规则聚合与复验语义**。

## 1. 定位、职责边界与设计原则

### 1.1 与其他专题详设的职责分工

按照 [总览 §1.1](00_axera-qat-mcp_overview.md#L7-L19) 的模块切分，`Gate & Reconcile Engine` 由 `01`、`03`、`05` 三篇协同定义；本篇只定义规则分类、脚本治理、执行协议、防自我放行机制与聚合判定逻辑，不越界改写其他模块的职责：

| 专题详设 | 与本篇的协作边界 | 本篇依赖或提供的内容 |
| --- | --- | --- |
| `01_axera-qat-mcp_sfl-engine.md` | 拥有 `SFL Flow Engine`（唯一事务提交者）、`Run Store (SSOT)`、通用 `Registry`（含整份 `StageSpec` 覆盖超集校验）、权威 Pydantic v2 核心模型、`rule_set_version` 唯一计算入口与 `reconcile` 主框架 | 本篇提供两级规则语义、适配脚本生命周期与效力封顶、统一执行协议与聚合真值表；严格复用 `01` 的 `RuleSpec` / `RuleResult` / `ConfirmationRecord` / `GateVerdict` / `EvidenceRef` 模型，所有清单更新、判定结果与失效标记均交由 `SFL Flow Engine` 原子落盘 |
| `02_axera-qat-mcp_interface-spec.md` | 拥有 `Python Service API`、`MCP Server`、`CLI (ax_qat)`、全量 23 个工具（含 5 个 `rule.*` 规则治理工具）、通道权限校验与 `ServiceResponse` / `ErrorDetail` 信封及 `ErrorCode` 闭集 | 本篇严格复用 `02` 的 `ResponseCode`、`ErrorCode` 闭集与 `ServiceResponse` / `ErrorDetail` 信封，对接 `rule.list` / `rule.register` / `rule.validate` / `rule.approve` / `rule.revoke` 与 `stage.confirm` / `stage.waive` 权限边界 |
| `03_axera-qat-mcp_qat-stages.md` | 拥有默认 10 段 `snake_case` 阶段规格（`S0`–`S9`）、阶段产物绑定、每段挂载的 `rule_id` 列表与按 `priority` 首匹配的 `on_fail` 回退目标 | 本篇提供可供 `03` 挂载的 `syn.builtin.*` / `sem.builtin.*` 通用规则族及位宽参数化单点定义，以及 `syn.adapted.<stage_id>.*` / `sem.stage.<stage_id>.*` 扩展挂载协议 |
| `04_axera-qat-mcp_knowledge-prompt.md` | 拥有本地双形态知识库、`Knowledge Router` 与 `Prompt Assembler` | 本篇在规则失败输出 `suggested_kb_tags` / `rule_id` 供 `04` 路由点分 `doc_id` 与无 `#` `anchor` 的 `kb_refs`；同时严格隔离知识检索结果（`advisory: true`），禁止其进入规则求值入参或影响 `GateVerdict` 真值 |

### 1.2 五条核心设计原则

1. **语法确定、语义显式、缺证即未定（Fail-Closed）**：语法级规则追求确定性机器可复算结果；语义级规则通过结构化 Rubric 与人工 `stage.confirm` 显式裁决；证据缺失、哈希失配、脚本超时或协议异常一律按 fail-closed 处理，绝不默认放行。
2. **知识参考与门禁真值严格解耦**：规则求值输入仅包含只读上下文基线、目标 `EvidenceRef` 与冻结参数，绝不传入 Prompt 自由文本或知识库命中片段，固化“参考经验不改写 gate 真值”的架构红线。
3. **生成与审批分离，严防“自我放行”**：Agent 可针对目标仓库差异编写并自检项目适配检查脚本，但无权自行审批锁盘；未锁盘脚本受效力上限封顶（禁止单独签发 `pass`），脚本内容或审批状态变化强制更新内容寻址 `rule_set_version` 并触发确定性失效传播。
4. **统一执行协议与只读沙箱隔离**：内置 Python 函数、固定外部 CLI 工具与项目适配脚本统一经 `RuleDispatcher` 调度，输入输出遵循标准 JSON 协议，严禁任何规则修改目标仓库源码或 `.axq/` 权威状态文件。
5. **内容寻址冻结与离线可复现**：每一次 `GateVerdict` 必须绑定唯一内容寻址 `rule_set_version`（`rsv1:<sha256[:16]>`）、参与求值的完整 `EvidenceRef`、项目适配脚本 `script_sha256` 及 `ConfirmationRecord`，确保任意历史判定均可追溯复算；历史 `GateVerdict` 文件不可变，例外豁免仅以独立 `Waiver` 挂接于运行态指针。

### 1.3 证据口径声明

本文明确区分三类内容：

- **源码已确认事实**：来自远端 `devhost:~/workspace/axera-qat-mcp/cache/qat-survey-20261106/repos/` 的只读源码核对，均标注仓库、提交号或文件 SHA-256、相对路径、符号名与行号（汇总见 §8.1）；
- **设计提议**：本篇定义的规则分类模型、适配脚本目录与五态生命周期、执行协议、防自我放行机制、聚合真值表与已结案复验流程；
- **待验证项**：尚未在远端开发主机编码实现或端到端实测的行为，集中记录于文末 [未验证项](#未验证项)。

---

## 2. 两级 Gate 规则分类体系与核心数据模型

### 2.1 两级分类与执行入口映射

`axera-qat-mcp` 将 Gate 规则沿**判定层级（`rule_level`）**与**规则来源（`rule_origin`）**两个正交维度划分：

- **语法级规则（`rule_level: syntactic`）**：对文件存在性、哈希一致性、配置 Schema、位宽值域、校准/评估集交集、ONNX 图拓扑、QDQ 合规性及项目专属结构约束做确定性机械判定，按来源细分为：
  - **通用内置规则（`rule_origin: builtin`）**：随 `axera-qat-mcp` 包分发并版本化，命名空间 `syn.builtin.<name>`，包含纯 Python 确定性函数与固定 CLI 工具包装；
  - **项目适配检查脚本（`rule_origin: project_adapted`）**：面向目标仓库差异化结构、评估日志与框架特性，命名空间 `syn.adapted.<stage_id>.<rule_slug>`，可由 Agent / LLM 生成并落盘至受控目录，经 `rule.register` → `rule.validate` → Human-only `rule.approve` 锁盘后生效。
- **语义级规则（`rule_level: semantic`）**：针对无法仅靠静态语法判断的工程质量口径（评估口径一致性、精度达标验收、模型结构改动可接受性、QDQ 告警处置及各段专属验收口径），命名空间分为通用族 `sem.builtin.<name>` 与段专属扩展 `sem.stage.<stage_id>.<slug>`，以结构化 Rubric 与人工 `stage.confirm` 确认单完成裁决。

```mermaid
flowchart TD
    subgraph Entry["Gate Evaluation Entrypoints"]
        Submit["stage.submit_step (Single Step)"]
        Check["stage.check (Stage Exit or Stale Re-Check)"]
    end

    subgraph Syntactic["Level 1: Syntactic Rules (Deterministic)"]
        BuiltinPy["builtin: Deterministic Python Functions"]
        BuiltinCLI["builtin: Fixed CLI Wrappers (e.g. verify_qat_onnx.py)"]
        Adapted["project_adapted: Controlled Project Scripts"]
    end

    subgraph Semantic["Level 2: Semantic Rules (Rubric and Human Review)"]
        Rubric["Semantic Rubric Policy and Precheck"]
        Confirm["Human stage.confirm (Normal Review)"]
    end

    subgraph Override["Exception Override (Human-Only CLI or Trusted Python)"]
        Waive["stage.waive (Appends Waiver to SFLContext, Never Mutates Verdict)"]
    end

    subgraph Outputs["Outputs to SFL Flow Engine (Single Committer)"]
        StepAck["Step Ack (verified or staged) or ErrorDetail"]
        Verdict["Immutable GateVerdict (pass / fail / undetermined)"]
    end

    Submit -->|"step-scoped syntactic only"| BuiltinPy
    Submit -->|"step-scoped syntactic only"| BuiltinCLI
    Submit -->|"staged if required validated raw pass"| Adapted
    BuiltinPy --> StepAck
    BuiltinCLI --> StepAck
    Adapted --> StepAck

    Check --> BuiltinPy
    Check --> BuiltinCLI
    Check --> Adapted
    Check --> Rubric
    Confirm -->|"recomputes with live disk hash check"| Rubric

    BuiltinPy --> Verdict
    BuiltinCLI --> Verdict
    Adapted -->|"efficacy ceiling if unapproved"| Verdict
    Rubric --> Verdict
    Waive -.->|"override on advance via active_waiver_ref"| Verdict
```

> 图注：单步 `stage.submit_step` 只触发 `scope == "step"` 的语法级规则，不产出 `GateVerdict`；段末（或已结案 `active_verdict_stale=true` 阶段的原地复验）`stage.check` 汇总全量语法级与语义级规则输出不可变 `GateVerdict` 并交由 `SFL Flow Engine` 原子提交；`stage.waive` 仅作为 Human-only 例外覆盖追加 `Waiver` 并写入 `StageRuntimeState.active_waiver_ref` / `SFLContext.active_waivers`，绝不改写历史 `GateVerdict` 文件。

### 2.2 语法级规则：`builtin` 通用规则库（含源码核对依据）

通用内置规则统一使用 `syn.builtin.<name>` 命名空间，随主包发布（带 `impl_version`），由 `Stage & Subflow Registry` 通过 `handler_id` 绑定。下表给出基于远端源码核对提炼的通用内置规则基线（各阶段具体挂载关系与 `on_fail` 回退目标由 `03_axera-qat-mcp_qat-stages.md` 声明，位宽值域参数化口径由本表作为唯一单点定义）：

| `rule_id` | 形态 | 典型适用阶段 | 确定性检查内容与参数化口径 | 远端源码核对依据（只读取证） |
| --- | --- | --- | --- | --- |
| `syn.builtin.evidence_exists_and_hash` | Python 函数 | 全阶段（必检前置） | 校验 `EvidenceRef.path` 存在、非空、`bytes` 与实时复算 `sha256` 与登记值一致；区分 `inline` 与 `external_ref`（阈值 `1 MiB`） | 设计提议（对齐 [总览 §4.1](00_axera-qat-mcp_overview.md#L132-L143) `Evidence & Refs` 约定） |
| `syn.builtin.quant_config_schema` | Python 函数 | `quant_config_design` (`S2`) | 校验顶层必填 `global_config` 与 `regional_configs[]`；支持 `params.dialect: qat_axera \| qat_ultralytics` 两种兼容档位，检查 `module_type`、`module_config` 及 `output` / `share_qparam` 等扩展键合法性 | `QAT.axera@4195cbd6f19f` `utils/ax_quantizer.py` `load_config` (L283–299)、`load_regional_config` (L270–280)；`QAT.Ultralytics@4c9f2a9413cf` `ultralytics/utils/ax_quantizer.py` `QuantConf` (L70–80)、`get_config` (L296–322) |
| `syn.builtin.quant_dtype_range` | Python 函数 | `quant_config_design` (`S2`) | 校验 `dtype` 属于 `{U4, S4, U8, S8, U16, S16, FP32}`；非 `FP32` 时校验 `qmin < qmax` 且**按配置中 `is_symmetric` 参数化校验值域**：① 无符号类型统一为 `U4:[0,15]`、`U8:[0,255]`、`U16:[0,65535]`；② **对称模式（`is_symmetric: true`，AXERA 默认）**强制 `S4:[-7,7]`、`S8:[-127,127]`、`S16:[-32767,32767]` 且 `qmin == -qmax`；③ **非对称/全补码模式（`is_symmetric: false`，或 `params.allow_full_twos_complement: true`）**允许 `S4:[-8,7]`、`S8:[-128,127]`、`S16:[-32768,32767]` | `QAT.axera@4195cbd6f19f` `utils/ax_quantizer.py` `tmp_dtype_map` (L53–60)、`get_config` (L236–261) 及 `resnet50/config_4w4f.json`（实测对称模式 `U4:0..15`、`S4:-7..7`、`S8:-127..127`） |
| `syn.builtin.quant_observer_and_module_type` | Python 函数 | `quant_config_design` (`S2`) | 校验 `regional_configs[].module_type` 在已支持算子集合内；在 `qat_ultralytics` 档位下额外校验 `act_observer` / `output_act_observer` / `weight_observer` 枚举合法性 | `QAT.axera@4195cbd6f19f` `utils/ax_quantizer.py` `AXQuantizer.OPS` (L354–374，19 类) 与 `utils/ax_quantizer_utils.py` `@register_annotator`（21 项）；`QAT.Ultralytics@4c9f2a9413cf` `ultralytics/utils/ax_quantizer.py` `_build_act_fake_quant` (L89–108) 与 `_build_weight_fake_quant` (L117–139) |
| `syn.builtin.calib_eval_disjoint` | Python 函数 | `ptq_baseline` (`S3`) | 确定性比对校准样本清单与 `S0` 评估样本清单的规范化样本 ID / 路径 / 内容哈希集合，强制交集为空；与语义规则 `sem.builtin.eval_protocol_consistency` 形成**语法机器去重 + 语义口径复核**双层互补（若因无独立训练集确需例外，仅允许 Human-only `stage.waive` 留痕放行） | 设计提议（承接 [仓库调研报告](../../analysis/00_axera-qat_repository-survey.md) 记录的 `QAT.PaddleOCR` 校准集与评估集重叠警示） |
| `syn.builtin.onnx_checker_load` | Python 子进程包装 | `float_baseline` (`S0`)、`quant_onnx_export` (`S5`) | 独立子进程执行 `onnx.load` 与 `onnx.checker.check_model`，隔离 C++ 崩溃或大内存泄漏 | `AXERA_QUANT_SPEC@d84e6ca5ffa9` `src/model_data.py` `checker_result` (L134–145) 与 `load_result` (L148–155)；`QAT.Ultralytics@4c9f2a9413cf` `validate_onnx.py` (L48–49) |
| `syn.builtin.ort_cpu_session` | Python 子进程包装 | `float_baseline` (`S0`)、`quant_onnx_export` (`S5`) | 可选开启 `onnxruntime.InferenceSession(..., providers=["CPUExecutionProvider"])` 载入与输入输出张量形状检查 | `QAT.Ultralytics@4c9f2a9413cf` `.codex/skills/yolo26-qat-delivery/scripts/validate_onnx.py` (L51–54) |
| `syn.builtin.onnx_qdq_structure` | Python 函数 | `quant_onnx_export` (`S5`)、`qdq_compliance` (`S6`) | 统计 `QuantizeLinear` / `DequantizeLinear` 数量及位宽分布；核对 `BatchNormalization` 残留数量（默认 `params.expect_bn=0`，允许按项目声明覆写以兼容 `keep_bn` 场景）、`Identity` 且名称含 `"requant"` 节点数（默认 `params.expect_requant=0`）、静态 `Constant` 节点数量与 `Split -> Reshape` 量化参数对齐 | `QAT.Ultralytics@4c9f2a9413cf` `validate_onnx.py` (L64–72、L90–112)；`AXERA_QUANT_SPEC@d84e6ca5ffa9` `src/scope.py` (L16–41) |
| `syn.builtin.axera_quant_spec_verify` | 固定 CLI 包装 | `qdq_compliance` (`S6`) | 调用 `AXERA_QUANT_SPEC/src/verify_qat_onnx.py -m <onnx> [-c]`（默认开启 `-c`），按 `error`/`warn`/`info` 与退出码 `0/1/2` 归一化为 `RuleResult`；支持参数 `check_value: true`、`treat_warn_as_fail: false` | `AXERA_QUANT_SPEC@d84e6ca5ffa9` `src/verify_qat_onnx.py` (`parse_arguments` L18–35、`main` L38–61)、`src/pipeline.py` `run_all_checks` (L17–26)、`src/report.py` `print_report` (L79–130) |
| `syn.builtin.pulsar2_config_lint` | Python 函数 | `compile_config` (`S7`) | 校验 `model_type == "QuantONNX"`、`target_hardware` / `npu_mode` 与 `SFLContext` 一致、`quant.input_configs` 非空；若声明 `quant.layer_configs[].layer_names`，交叉核对全部节点名真实存在于当前 QuantONNX `graph.node[].name`；对含 `//` 注释的配置文件按显式开关 `params.allow_jsonc_comments` 决定是否允许 JSONC 预处理并输出标准化副本 | `QAT.axera@4195cbd6f19f` `pulsar2/config.json`；`QAT.Ultralytics@4c9f2a9413cf` `axera-npu/config_siluInU8_attnS8_clsU16.json`（实际样本含 `//` 行注释与 `layer_names`）；`pulsar2-docs` `model_type` 枚举 |
| `syn.builtin.external_artifact_integrity` | Python 函数 | `pulsar2_compile` (`S8`)、`board_eval` (`S9`) | 核验 `.axmodel` 文件非空与哈希登记、复合 `binding_id` 与底层文件 `sha256` 分离校验、板端评测报告 JSON 必填字段（数据集、样本数 `>0`、指标值有限非 NaN）及芯片版本元数据 | 设计提议（对齐 `external` 阶段封顶与四级绑定链核验约定） |

> 源码差异提示：
> 1. `QAT.axera/resnet50/config_4w4f.json` 实测使用对称有符号区间 `S4: [-7, 7]`、`S8: [-127, 127]`；通过 `syn.builtin.quant_dtype_range` 按 `is_symmetric` 参数化校验，`03_qat-stages` 直接引用本规则及 `params` 而不重复硬编码数字，彻底消除对称与全补码值域分歧。
> 2. `QAT.Ultralytics/axera-npu/config_siluInU8_attnS8_clsU16.json` 实际样本在 JSON 中包含 `//` 行注释，因此 `syn.builtin.pulsar2_config_lint` 默认以严格 JSON 解析，仅当阶段参数显式声明 `allow_jsonc_comments: true` 时才启用去注释解析并给出 `warn` 级提示，避免掩盖格式错误。

### 2.3 语法级规则：`project_adapted` 项目适配检查脚本

不同目标仓库在模型拓扑、FX 节点命名、框架配置和日志格式上差异显著，无法全部固化进通用规则库。以已核对仓库为例，`QAT.Ultralytics` 需要核对 YOLO26 专属的 4 个 Attention `MatMul` 量化域分布（输入全 `S8`、输出 `S8x2 / U8x2`，见 `validate_onnx.py` L82–88）以及 `regional_configs` 显式节点数与导出图 Attention 区域的一致性（见 `validate_qat_structure.py` L80–95、L171–180）；而其他项目（如 OCR、检测、语音或自定义分类模型）则会引入各自独有的模块名、评估日志格式与结构改造约束。

因此，语法级规则开放 **`rule_origin: project_adapted`** 类别，允许 Agent / LLM 根据目标仓库的真实代码与产物结构生成项目专属检查脚本，典型覆盖五类场景：

1. **自定义模型模块名与区域覆盖核对**：校验 `quant_config.json` 中 `regional_configs[].module_names` 是否完整命中目标模型导出 FX 图中的实际 `node.name`（防止拼写漂移或漏配关键层）；
2. **项目专属评估日志解析与校验**：从业务仓特有的训练/评估输出（如 CSV、文本日志或自定义 JSON）中确定性提取浮点/PTQ/QAT 指标、样本数、NaN/Inf 异常与步数完整性；
3. **框架或架构专属图结构约束**：如特定 Attention 区域 `MatMul` 输入输出位宽契约、检测头 per-scale 分支输出检查、重参化前后节点映射核对；
4. **项目专属数据清单解析与防泄漏扩展**：配合 `syn.builtin.calib_eval_disjoint` 解析目标仓库特有的分片索引、LMDB/JSONL 清单或图像组 ID（如同一视频帧序列或文档页组），补充项目级数据隔离静态核验；
5. **特定位宽后处理产物校验**：如 4bit 模型经 `convert_onnx_to_4w8f.py` 改写后核验目标层权重的真实 ONNX 张量位宽与范围。

`builtin` 与 `project_adapted` 两类语法规则的治理差异如下：

| 对比维度 | 通用内置规则（`builtin`） | 项目适配检查脚本（`project_adapted`） |
| --- | --- | --- |
| 分发与版本来源 | 随 `axera-qat-mcp` 包分发，受 `builtin_ruleset_version` 与 `impl_version` 锁定 | 由 Agent / LLM 或工程师按目标项目生成，落盘于 `.axq/` 受控目录，权威登记于 `rules/adapted/manifest.json` |
| 信任与审批门槛 | 安装即受信任，无需逐 run 人工审批 | 必须经 `rule.register` (`draft`) → `rule.validate` (`validated`) → **Human-only `rule.approve` 锁盘（`approved`）**后才具完整门禁效力 |
| 门禁效力上限 | 可直接签发 `pass` / `fail` / `undetermined` | 未锁盘（`validated`）时**最高只能产生 `undetermined`**（保留 `fail`），禁止单独签发 `pass` |
| 与内置规则的关系 | 默认 `core` 阶段必检基线，受整份 `StageSpec` 覆盖超集校验保护 | 仅作**增量补充（additive）**，无法删除、覆盖或降级任何 `builtin + required=true` 规则 |
| `rule_set_version` 参与方式 | 以 `rule_id`、`rule_level`、`rule_origin`、`required`、`scope`、`impl_version`、`handler_id`、`params_sha256` 参与 `rsv1:` 指纹 | 在上述公共维度外，强制从 `rules/adapted/manifest.json` 注入 `script_sha256` 与 `approval_status` 参与 `rsv1:` 指纹 |

### 2.4 语义级规则（Semantic Rules）、Rubric 与人工 `stage.confirm`

语义级规则用于评估机器无法单独下最终结论的工程判断问题，仅在段末（或已结案复验）`stage.check` 执行。每条语义级规则由**结构化 Rubric（判定口径，带 `rubric_ref` 与内容 `rubric_sha256`）**、**确认策略 `confirmation_policy`** 与**人工 `stage.confirm` 确认单（持久化为 `ConfirmationRecord`）**三部分组成。

三种冻结 `confirmation_policy` 策略（对齐 [总览 §5.1](00_axera-qat-mcp_overview.md#L156-L170)）的确定性求值语义：

- **`always_human`**：无论机器预筛如何，必须存在匹配当前 `attempt_id`、当前 `rule_set_version` 与当前磁盘证据哈希的 `ConfirmationRecord`，否则判 `undetermined`；
- **`human_on_warning`**：若关联语法前置规则与机器预筛均无错误且 `warn == 0`，自动判 `pass`（无需等待人工签认）；只要出现 `warn > 0` 或预筛告警，立即转 `undetermined` 等待人工 `stage.confirm`；
- **`auto_if_metrics_pass`**：若证据完整、指标满足 `SFLContext` 全部硬目标门槛且未触发边界告警，自动判 `pass`；若指标落入人工裁量边界或缺少对比基线，则转 `undetermined` 等待人工 `stage.confirm`。

#### 2.4.1 核心语义规则族与 Rubric 判定口径

除下表 4 条通用 `sem.builtin.*` 规则族外，`03_axera-qat-mcp_qat-stages.md` 可按需在具体阶段挂载 `sem.stage.<stage_id>.*` 专属语义规则（复用同一 Rubric、策略与 `ConfirmationRecord` 协议）：

| `rule_id` | 典型适用阶段 | 默认 `confirmation_policy` | Rubric 核心核验问题 | `pass` 口径 | `fail` 口径 | `undetermined` 触发条件 |
| --- | --- | --- | --- | --- | --- | --- |
| `sem.builtin.eval_protocol_consistency` | `float_baseline` (`S0`)、`ptq_baseline` (`S3`)、`qat_training` (`S4`)、`board_eval` (`S9`) | `always_human` | 浮点/PTQ/QAT/板端是否使用同一验证集、样本数、预处理与后处理口径？在 `syn.builtin.calib_eval_disjoint` 机器去重之外，校准集与验证集是否存在同场景/同源泄漏？ | 证据清单与 `syn.builtin.calib_eval_disjoint` 均通过，且人工通过 `stage.confirm` 签署 `decision="pass"`（认可） | 人工确认存在口径混用（如 letterbox 与动态尺寸直比、校准源污染验证分布）并签署 `decision="fail"`（驳回） | 缺少口径元数据、预筛检出告警或尚未提交有效 `stage.confirm` |
| `sem.builtin.accuracy_target_acceptance` | `ptq_baseline` (`S3`)、`qat_training` (`S4`)、`quant_onnx_export` (`S5`)、`board_eval` (`S9`) | `auto_if_metrics_pass` | 量化精度损失、ORT 与 PyTorch 数值对齐误差、板端精度/时延是否满足 `SFLContext` 目标约束？ | 指标证据哈希已核验、达到目标门槛（自动通过）或在人审合理波动内获签 `decision="pass"`（认可） | 精度/对齐误差超出目标红线，或人审签署 `decision="fail"`（驳回） | 指标报告缺失、样本量不完整、或指标落入边界裁量区间尚未提交 `stage.confirm` |
| `sem.builtin.model_rewrite_acceptability` | `quantizability_audit` (`S1`) | `always_human` | 为量化引入的模型结构改动（算子替换、head 拆分、重参化等）是否保持接口契约且部署可控？ | 改动清单、前后拓扑差异及浮点等价性证据齐全，且人审签署 `decision="pass"`（认可） | 人审认为改动破坏下游部署契约或引入不可接受风险并签署 `decision="fail"`（驳回） | 未提交改动对比证据或尚未提交有效 `stage.confirm` |
| `sem.builtin.qdq_warning_disposition` | `qdq_compliance` (`S6`) | `human_on_warning` | 当 `AXERA_QUANT_SPEC` 产出 `error=0` 但 `warn>0` 时，每类告警是否属于可接受的硬件/工具链已知行为？ | `error=0` 且 `warn==0` 时按 `human_on_warning` 自动通过；当 `warn>0` 时全部告警分类获人工确认 `decision="pass"`（认可） | 人工判定关键告警不可接受需回退修正并签署 `decision="fail"`（驳回） | 存在未处置的 `warn>0` 条目且无匹配当前版本的有效 `stage.confirm` |

> 双层校准/评估隔离说明：`S3 ptq_baseline` 的数据隔离由 **`syn.builtin.calib_eval_disjoint`**（语法级机器集合交集校验，确定性拦截同路径/同 ID 重叠）与 **`sem.builtin.eval_protocol_consistency`**（语义级 Rubric 复核，把关前后处理与同源数据泄漏）双层互补，二者在规则清单中独立出参、互不替代。

#### 2.4.2 人工 `stage.confirm` 确认单结构、实时复核与失效条件

`stage.confirm` 是正常的语义级复核动作，不视为缺陷豁免。其请求与持久化对象（对应 `01` 的 `ConfirmationRecord`，本文亦称语义确认单）严格对齐 `01` 与 `02`：

- **统一请求与持久化字段**：
  - `signer`：统一采用 **`^human:[A-Za-z0-9._-]+$`**（例如 `human:alice`）；`01` 引擎直接赋 `GateVerdict.judge = signer`，绝不重复拼接 `human:` 前缀；
  - `decisions[]`：非空列表，每项为 `{rule_id, decision: "pass" | "fail", comment, rubric_responses?}`。业务文案中的“认可 / 驳回”在协议与持久化层严格映射为 **`"pass"` / `"fail"`**；
  - `rule_set_version`（持久化为 `bound_rule_set_version`）：**必须同时等于当前阶段生效的 `rule_set_version` 与最新 `GateVerdict.rule_set_version`**。若此前通过 `rule.approve` / `rule.revoke` 变更了规则集版本但尚未重跑 `stage.check`，引擎必须拒绝 `stage.confirm`（返回 `CONFLICT_EVIDENCE_PIN_MISMATCH`），要求先重跑 `stage.check` 产出绑定最新 `rule_set_version` 的 `GateVerdict` 再签署确认；
  - `evidence_refs`（持久化为 `bound_evidence_refs: dict[str, str]`，映射 `evidence_id -> sha256`）：**在 `stage.confirm` 原子事务内部实时复算所有绑定证据的磁盘文件 `sha256`**（而非仅比对历史 `Attempt` 内存缓存），一旦磁盘文件缺失或字节漂移，立即拒绝确认（`EVIDENCE_FILE_MISSING` / `EVIDENCE_HASH_MISMATCH` / `CONFLICT_EVIDENCE_PIN_MISMATCH`），彻底杜绝“签认已被事后替换的产物”。
- **自动失效判定**：当 `attempt_id` 变更、规则集变化导致 `bound_rule_set_version != current_rule_set_version`，或任意 `bound_evidence_refs` 的磁盘实时哈希与 `EvidenceRef.sha256` 不一致时，旧确认单自动标 `freshness = "stale"` 并被 `stage.check` 忽略，对应语义规则退回 `undetermined`。

#### 2.4.3 `stage.confirm` 与 Human-only `stage.waive` 的边界

| 动作 / 状态 | 允许调用通道 | 对 `GateVerdict` 与 `SFLContext` 的影响 | 语义定位与推进效力 |
| --- | --- | --- | --- |
| `stage.confirm` (`decision="pass"`) | Human / CLI（及受控进程内 `python`；默认策略下 `mcp` 受限返 `AUTH_CONFIRM_CHANNEL_RESTRICTED`，禁止 `agent:*` 自签返 `AUTH_SELF_CONFIRM_FORBIDDEN`） | 实时复核磁盘证据哈希与版本后落盘 `ConfirmationRecord`，重算并**追加新 `GateVerdict`**（`judge=signer`、`confirmations` 嵌入记录），可使阶段判定由 `undetermined` 变为 `pass` | **正常验收闭环**：证据齐全、语义达标 |
| `stage.confirm` (`decision="fail"`) | 同上 | 对应语义规则判定为 `fail`，追加新 `GateVerdict(verdict="fail", judge=signer)` | **正常驳回**：触发 `retry` 或按 `on_fail` `rollback` |
| `stage.waive` | **仅限 CLI 或带合法 `human:<id>` 的受信任进程内 `python` 通道**；**`mcp` 通道一律返回 `forbidden`（`AUTH_WAIVE_CHANNEL_FORBIDDEN`）** | **绝不改写历史不可变 `GateVerdict` 文件**（历史 `GateVerdict.verdict` 与 `GateVerdict.waiver_ref = null` 均保持原样）；仅在 `waivers/<waiver_id>.json` 追加不可变 `Waiver` 并写入 `StageRuntimeState.active_waiver_ref` 与 `SFLContext.active_waivers` | **例外覆盖（Override）**：支持 `waiver_kind: skip_stage \| advance_with_defect \| override_undetermined`；须填写 `reason`、`signer`、`evidence_refs`（`skip_stage` 无 `open` attempt 时接受经哈希绑定的 `env_probe_ref` 或基线引用）与 `expected_revision`；校验哈希与 `freshness != stale`；篡改导致的 `integrity=dirty` 禁止豁免 |

### 2.5 共享对象模型细化（严格对齐 `01` 权威模型与总览 §5.1 v1）

核心共享对象由 `01_axera-qat-mcp_sfl-engine.md` 持有唯一权威 Pydantic v2 定义；以下模型与 `01` 及 [总览 §5.1](00_axera-qat-mcp_overview.md#L156-L170) 字段名、类型与正则逐项对齐，并补充 `05` 专属的规则发现项与适配脚本清单模型：

```python
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

RuleLevel = Literal["syntactic", "semantic"]
RuleOrigin = Literal["builtin", "project_adapted"]
RuleScope = Literal["step", "stage"]
CheckStatus = Literal["pass", "fail", "undetermined"]
ApprovalStatus = Literal["draft", "validated", "approved", "superseded", "revoked"]
ConfirmationPolicy = Literal[
    "always_human",
    "human_on_warning",
    "auto_if_metrics_pass",
]
EvidenceFreshness = Literal["staged", "verified", "stale", "missing"]
EvidenceStorageMode = Literal["inline", "external_ref"]
HumanSigner = str  # 强制正则 ^human:[A-Za-z0-9._-]+$


class EvidenceRef(BaseModel):
    """复用 01 权威 EvidenceRef 契约（对齐总览 §5.1）。"""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    stage_id: str
    attempt_id: str
    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bytes: int = Field(ge=0)
    kind: str
    storage_mode: EvidenceStorageMode
    produced_by: str
    binding_id: str | None = None
    freshness: EvidenceFreshness = "staged"


class RuleSpec(BaseModel):
    """规则声明与运行期合并视图（静态定义来自 StageSpec，适配脚本状态由 manifest.json 只读注入）。"""

    model_config = ConfigDict(extra="forbid")

    rule_id: str = Field(
        pattern=r"^(syn\.builtin\.[a-z][a-z0-9_]*|syn\.adapted\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]{2,48}|sem\.builtin\.[a-z][a-z0-9_]*|sem\.stage\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]{2,48})$"
    )
    rule_level: RuleLevel
    rule_origin: RuleOrigin = "builtin"
    scope: RuleScope = "stage"
    step_ids: list[str] = Field(default_factory=list)
    required: bool = True
    handler_id: str | None = None
    impl_version: str | None = None
    script_rel_path: str | None = None
    script_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    approval_status: ApprovalStatus | None = None  # 运行期从 rules/adapted/manifest.json 注入的只读视图
    required_evidence_kinds: list[str] = Field(default_factory=list)
    rubric_ref: str | None = None
    confirmation_policy: ConfirmationPolicy | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    kb_error_code: str | None = None
    timeout_sec: int = Field(default=30, ge=1, le=300)
    description: str = ""


class RuleFinding(BaseModel):
    """单条规则内部诊断项（code 为规则内细分诊断码，区别于 02 顶层 ErrorCode）。"""

    model_config = ConfigDict(extra="forbid")

    severity: Literal["error", "warn", "info"]
    code: str
    location: str
    message: str
    expected: str | None = None
    actual: str | None = None


class RuleResult(BaseModel):
    """单条规则求值输出（挂载于 GateVerdict.checks[]，对齐 01 与总览 §5.1）。"""

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    rule_level: RuleLevel
    rule_origin: RuleOrigin
    script_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    approval_status: ApprovalStatus | None = None
    raw_result: CheckStatus | None = None       # 施加效力封顶前的原始输出
    result: CheckStatus                         # 施加效力封顶后的有效门禁结果
    detail: dict[str, Any] = Field(default_factory=dict)
    findings: list[RuleFinding] = Field(default_factory=list)
    metrics: dict[str, float | int | str | bool] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)
    checked_evidence_hashes: dict[str, str] = Field(default_factory=dict)
    kb_error_code: str | None = None
    suggested_kb_tags: list[str] = Field(default_factory=list)
    duration_ms: int = Field(default=0, ge=0)
    executed_at: datetime | None = None


class SemanticDecisionItem(BaseModel):
    """stage.confirm 单条语义规则裁决（“认可/驳回”分别映射为 pass/fail）。"""

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    decision: Literal["pass", "fail"]
    comment: str = Field(min_length=1)
    rubric_responses: list[dict[str, Any]] = Field(default_factory=list)


class ConfirmationRecord(BaseModel):
    """正常语义级人工确认单（01 权威落盘对象，对应业务语义 SemanticConfirmation）。"""

    model_config = ConfigDict(extra="forbid")

    confirmation_id: str
    stage_id: str
    checkpoint_id: str
    attempt_id: str
    signer: HumanSigner = Field(pattern=r"^human:[A-Za-z0-9._-]+$")
    decisions: list[SemanticDecisionItem] = Field(min_length=1)
    bound_evidence_refs: dict[str, str]         # evidence_id -> 确认事务内实时复算的 sha256
    bound_rule_set_version: str = Field(pattern=r"^rsv1:[0-9a-f]{16}$")
    freshness: Literal["fresh", "stale"] = "fresh"
    at: datetime


class GateVerdict(BaseModel):
    """不可变段末判定记录（Append-Only，对齐 01 与总览 §5.1；豁免永不回写本对象）。"""

    model_config = ConfigDict(extra="forbid")

    verdict_id: str
    stage_id: str
    checkpoint_id: str                          # 默认等于 stage_id
    attempt_id: str
    verdict: CheckStatus                        # pass | fail | undetermined
    rule_set_version: str = Field(pattern=r"^rsv1:[0-9a-f]{16}$")
    checks: list[RuleResult]
    evidence_refs: list[EvidenceRef]            # 完整 EvidenceRef 列表（非字符串列表）
    judge: str = Field(pattern=r"^(mcp|human:[A-Za-z0-9._-]+)$")
    confirmations: list[ConfirmationRecord] = Field(default_factory=list)
    waiver_ref: None = None                     # 历史文件恒为 None；豁免记于 StageRuntimeState.active_waiver_ref
    at: datetime
```

---

## 3. LLM 生成项目适配检查脚本的受控目录与生命周期

### 3.1 受控目录布局、运行期唯一权威与双作用域优先级

项目适配检查脚本绝不允许散落在用户业务源码目录或系统临时目录（如 `/tmp`）中，必须统一落盘于 `.axq/` 隔离空间内，支持 **Run 级受控目录（默认）** 与 **项目级共享适配目录（可选复用）** 两层布局：

```text
<workspace>/.axq/
├── specs/                                      # Layer 2: 可选用户项目级 StageSpec 覆盖（受超集校验约束）
├── rules/                                      # [可选] 项目级共享适配脚本库（跨 run 复用）
│   └── adapted/
│       ├── manifest.json                       # 项目级脚本元数据清单与审批状态
│       └── <stage_id>/
│           └── <rule_slug>.v<N>.py             # 版本不可变脚本文件（Append-Only）
└── runs/<run_id>/
    ├── SFLContext.json                         # 记录各阶段 active_verdict_rule_set_version 与 active_waiver_ref
    ├── context/
    │   └── specs_snapshot.json                 # run.init 冻结的静态阶段拓扑快照（不承担适配脚本运行期哈希权威）
    ├── rules/                                  # Run 级受控规则目录（默认隔离落盘点）
    │   ├── rule_set_snapshot.json              # 按 rsv1:<sha256[:16]> 索引的规则集与哈希冻结权威表（Append-Only）
    │   ├── adapted/
    │   │   ├── manifest.json                   # Run 级适配脚本哈希与审批状态唯一权威（由 Flow Engine 原子提交）
    │   │   └── <stage_id>/
    │   │       └── <rule_slug>.v<N>.py         # 不可变脚本正文，锁盘后置 0444 只读，严禁就地覆写
    │   └── approvals/
    │       └── <approval_id>.json              # Human-only rule.approve / rule.revoke 签字记录（Append-Only）
    └── stages/<stage_id>/aNN/
        └── rule_runs/
            └── <rule_run_id>.json              # 单次规则执行审计记录（入参摘要、退出码、输出、耗时）
```

运行期权威与路径安全约束：

- **运行期唯一权威（消除与 `specs_snapshot.json` 冲突）**：`run.init` 冻结的 `context/specs_snapshot.json` 仅保存阶段静态拓扑、步骤依赖与默认声明；运行期所有 `project_adapted` 脚本的有效路径、版本、`script_sha256` 与 `approval_status` **一律以 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json` 为唯一权威**，由引擎在加载 `RuleSpec` 时只读注入。因此，当运行中通过 `rule.approve` 将脚本由 `v1` 合法升级至 `v2`（或 `validated -> approved`）时，仅更新上述两份权威文件并切换 `rule_set_version`，不修改冻结的 `specs_snapshot.json`，也不会被误判为脚本漂移篡改。
- **双作用域覆盖优先级**：对齐 [总览 §5.2](00_axera-qat-mcp_overview.md#L172-L175) 三层覆盖原则，同 `rule_id` 下 **Run 级 `runs/<run_id>/rules/adapted/` 优先于项目级 `.axq/rules/adapted/`**；二者均只允许增量补充 `project_adapted` 规则，**不得覆盖或禁用任何 `builtin + required=true` 规则**。
- **跨 run 复用仍须哈希冻结**：引用项目级共享目录中的脚本时，入段前或通过 `rule.register` 导入时须将其 `script_rel_path`、`version`、`script_sha256` 与 `approval_status` 冻结写入当前 run 的 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json`（推荐同步镜像副本至 `runs/<run_id>/rules/adapted/`），防止其他 run 更新共享库悄悄污染当前 run 的可复现性。
- **路径安全边界**：`script_rel_path` 一律使用相对 `.axq/` 根的归一化 POSIX 路径，禁止包含 `..` 路径穿越、绝对路径或指向 `.axq/` 外部的符号链接；加载时执行 `Path.resolve()` 前缀校验。

### 3.2 命名规范与元数据清单（`rules/adapted/manifest.json`）

- **`rule_id` 命名规范**：固定采用 `syn.adapted.<stage_id>.<rule_slug>`，正则约束为 `^syn\.adapted\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]{2,48}$`，确保与 `syn.builtin.*`、`sem.builtin.*`、`sem.stage.<stage_id>.*` 严格隔离；
- **脚本文件命名**：`<rule_slug>.v<N>.py`（`N` 为从 `1` 开始单调递增的正整数）。任何逻辑修改必须新建 `v<N+1>.py` 并重新走 `rule.register` → `rule.validate` → `rule.approve`，旧版文件只读保留，不删除、不原地覆盖；
- **元数据清单 Schema（`rules/adapted/manifest.json` 单条记录）**：

```json
{
  "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
  "stage_id": "qdq_compliance",
  "scope": "stage",
  "step_ids": [],
  "required": true,
  "rule_level": "syntactic",
  "rule_origin": "project_adapted",
  "version": 1,
  "script_rel_path": "runs/run_20261127_001/rules/adapted/qdq_compliance/yolo26_attn_s8.v1.py",
  "script_sha256": "8c2f4b1d90e7a13524c6b7e9a01f2d3c4b5a69788796a5b4c3d2e1f0a9b8c7d6",
  "author_actor": "agent:coding-assistant",
  "rationale": "Verify YOLO26 attention 4 MatMul nodes use S8 inputs and S8x2/U8x2 outputs per target repo spec.",
  "input_evidence_kinds": ["quant_onnx"],
  "params": {
    "expected_matmul_count": 4
  },
  "timeout_sec": 30,
  "approval_status": "approved",
  "static_check_report": {
    "passed": true,
    "checked_at": "2026-11-27T04:10:12Z",
    "ast_violations": [],
    "dry_run_protocol_ok": true
  },
  "approved_by": "human:alice",
  "approved_at": "2026-11-27T04:15:30Z",
  "approval_ref": "runs/run_20261127_001/rules/approvals/appr_20261127_001.json",
  "created_at": "2026-11-27T04:08:00Z"
}
```

### 3.3 五态生命周期状态机与正式 `rule.*` 治理工具

项目适配检查脚本采用严格单向演进的五态生命周期模型，由 [总览 §3.2](00_axera-qat-mcp_overview.md#L81-L103) 与 `02_axera-qat-mcp_interface-spec.md` 冻结的 5 个正式 `rule.*` 工具与 CLI 子命令驱动，并由 `SFL Flow Engine` 经 `Run Store` 原子更新 `rules/adapted/manifest.json`、`rules/rule_set_snapshot.json` 与 `state/journal.ndjson`：

```mermaid
stateDiagram-v2
    [*] --> draft : rule.register records vN and initial sha256
    draft --> validated : rule.validate passes AST guard and protocol dry-run
    draft --> draft : Validation fails and author fixes draft
    draft --> revoked : Human rule.revoke discards draft
    validated --> approved : Human CLI rule.approve locks script_sha256
    validated --> revoked : Human rule.revoke rejects script
    approved --> superseded : New version vN+1 approved for same rule_id
    approved --> revoked : Human rule.revoke or tamper hash mismatch
    superseded --> [*]
    revoked --> [*]
```

#### 正式 `rule.*` 规则治理工具与通道权限矩阵

| Tool 名 | CLI 子命令 | 读写 / 递增 `rev` | 允许通道与权限边界 | 状态机作用与原子落盘副作用 |
| --- | --- | --- | --- | --- |
| `rule.list` | `ax_qat rule list` | 只读（不变） | `mcp` / `cli` / `python` | 按 `stage_id` / `rule_origin` / `approval_status` 查询生效规则清单、`script_sha256` 与当前 `rsv1:` 版本 |
| `rule.register` | `ax_qat rule register` | 写（`rev+1`） | `mcp` / `cli` / `python` | `[*] -> draft`：校验受控路径、命名正则、版本号未重复与 `rationale`；计算并写入初始 `script_sha256` 至 `rules/adapted/manifest.json`；挂载至目标阶段时重算 `rule_set_version` 并追加 `rule_set_snapshot.json`（`draft` 状态在门禁求值时禁止执行并报 `GATE_ADAPTED_RULE_NOT_VALIDATED`） |
| `rule.validate` | `ax_qat rule validate` | 写（`rev+1`） | `mcp` / `cli` / `python` | `draft -> validated`：核对磁盘哈希、执行 AST 静态安全检查（0 违规）与最小样例协议干跑（仅校验输出协议，不产出 `GateVerdict`）；通过后写 `static_check_report`、更新 `approval_status="validated"` 并刷新 `rule_set_version`（此时允许诊断试跑，但门禁效力封顶在 `undetermined`） |
| `rule.approve` | `ax_qat rule approve` | **Human-only 写（`rev+1`）** | 仅限 **`cli`** 或带合法 `^human:[A-Za-z0-9._-]+$` 的受信任 **`python`**；**`mcp` 通道一律返回 `ok=false, code="forbidden", error.code="AUTH_RULE_APPROVE_FORBIDDEN"`** | `validated -> approved`：校验当前为 `validated`、实时复算 `script_sha256` 一致、核验 `signer`；追加 `rules/approvals/<approval_id>.json`；置脚本文件只读（`0444`）；同 `rule_id` 旧 `approved` 版本转 `superseded`；更新 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json`、生成新内容寻址 `rule_set_version`、标本段及下游 `active_verdict_stale=true` 与快照 `stale` |
| `rule.revoke` | `ax_qat rule revoke` | **Human-only 写（`rev+1`）**（另允许引擎篡改自检触发） | 仅限 **`cli`** 或带合法 `^human:[A-Za-z0-9._-]+$` 的受信任 **`python`**；**`mcp` 通道一律返回 `forbidden`** | `any -> revoked`：记录吊销理由或安全事件码至 `rules/approvals/`，更新 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json`；若被吊销脚本属于当前生效规则集则刷新 `rule_set_version` 并将受影响判定与下游快照标 `stale`；若由磁盘篡改或沙箱写越权触发则同步置 `SFLContext.integrity="dirty"` |

#### 完整首次注册 → 自检 → 审批锁盘调用示例

以下示例演示新项目在 `qdq_compliance` (`S6`) 首次引入适配脚本 `syn.adapted.qdq_compliance.yolo26_attn_s8` `v1` 的端到端治理闭环（先由 Agent 经 MCP 注册与自检，再由 Human 经 CLI 审批锁盘）：

**Step 1**：Agent（`channel="mcp"`）在受控目录写好脚本后调用 `rule.register`（`rev 18 -> 19`，`approval_status="draft"`）：

```json
{
  "tool": "rule.register",
  "params": {
    "run_id": "run_20261127_001",
    "stage_id": "qdq_compliance",
    "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
    "version": 1,
    "scope": "stage",
    "required": true,
    "script_rel_path": "runs/run_20261127_001/rules/adapted/qdq_compliance/yolo26_attn_s8.v1.py",
    "script_sha256": "8c2f4b1d90e7a13524c6b7e9a01f2d3c4b5a69788796a5b4c3d2e1f0a9b8c7d6",
    "input_evidence_kinds": ["quant_onnx"],
    "params": {"expected_matmul_count": 4},
    "rationale": "Verify YOLO26 attention 4 MatMul nodes use S8 inputs and S8x2/U8x2 outputs.",
    "expected_revision": 18,
    "idempotency_key": "reg_yolo26_attn_s8_v1"
  }
}
```

**Step 2**：Agent（`channel="mcp"`）调用 `rule.validate` 执行 AST 安全门禁与最小样例协议干跑（`rev 19 -> 20`，`approval_status="validated"`）：

```json
{
  "tool": "rule.validate",
  "params": {
    "run_id": "run_20261127_001",
    "stage_id": "qdq_compliance",
    "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
    "version": 1,
    "expected_revision": 19,
    "idempotency_key": "val_yolo26_attn_s8_v1"
  }
}
```

**Step 3（反例）**：若 Agent 越权经 MCP 通道调用 `rule.approve`，`Python Service API` 直接拦截返回 `forbidden` + `AUTH_RULE_APPROVE_FORBIDDEN`（`result: null`，`revision` 保持 `20` 不变）：

```json
{
  "ok": false,
  "code": "forbidden",
  "message": "Tool 'rule.approve' is restricted to CLI or trusted Python channels with a human signer and is unconditionally forbidden over MCP.",
  "error": {
    "code": "AUTH_RULE_APPROVE_FORBIDDEN",
    "domain": "auth",
    "severity": "error",
    "message": "MCP channel cannot approve project_adapted script 'syn.adapted.qdq_compliance.yolo26_attn_s8' v1.",
    "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
    "kb_refs": [],
    "retryable": false,
    "retry_strategy": "human_action",
    "details": {
      "tool": "rule.approve",
      "channel": "mcp",
      "script_sha256": "8c2f4b1d90e7a13524c6b7e9a01f2d3c4b5a69788796a5b4c3d2e1f0a9b8c7d6"
    }
  },
  "run_id": "run_20261127_001",
  "revision": 20,
  "run_state": "active",
  "stage_id": "qdq_compliance",
  "stage_state": "active",
  "result": null,
  "next_actions": [
    {
      "tool": "rule.approve",
      "channel_hint": "cli",
      "priority": "human_required",
      "reason": "Human reviewer must inspect script diff and lock script_sha256 via CLI.",
      "params_hint": {
        "run_id": "run_20261127_001",
        "stage_id": "qdq_compliance",
        "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
        "version": 1,
        "expected_revision": 20
      },
      "cli_command": "ax_qat rule approve --run-id run_20261127_001 --stage qdq_compliance --rule-id syn.adapted.qdq_compliance.yolo26_attn_s8 --version 1 --signer human:alice --expected-revision 20"
    }
  ],
  "blocked_by": [
    {
      "blocker_type": "gate_rule",
      "summary": "Adapted rule 'syn.adapted.qdq_compliance.yolo26_attn_s8' v1 requires human CLI approval.",
      "stage_id": "qdq_compliance",
      "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
      "evidence_id": null,
      "job_id": null,
      "kb_refs": []
    }
  ],
  "evidence": [],
  "warnings": [],
  "meta": {
    "schema_version": "0.1",
    "tool": "rule.approve",
    "channel": "mcp",
    "strict": false,
    "dry_run": false,
    "idempotent_replay": false,
    "request_id": "req_01JXYZ020",
    "timestamp": "2026-11-27T04:12:00Z"
  }
}
```

**Step 4**：Human 审阅完整脚本与 diff 后，通过 CLI 执行锁盘审批（`rev 20 -> 21`，产出新的 `rsv1:` 规则集版本）：

```sh
ax_qat rule approve \
  --run-id run_20261127_001 \
  --stage qdq_compliance \
  --rule-id syn.adapted.qdq_compliance.yolo26_attn_s8 \
  --version 1 \
  --script-sha256 8c2f4b1d90e7a13524c6b7e9a01f2d3c4b5a69788796a5b4c3d2e1f0a9b8c7d6 \
  --signer human:alice \
  --comment "Reviewed AST report and attention MatMul S8/U8 check logic." \
  --expected-revision 20
```

> 锁盘后续闭环提示：`rule.approve` 成功后会更新 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json`，产出新的内容寻址 `rule_set_version`（如 `rsv1:778899aabbcc0022`）并提示执行 `stage.check` 以签发绑定该新版本的 `GateVerdict`。

---

## 4. 统一规则执行协议（Rule Execution Protocol）

### 4.1 三类执行形态的统一调度架构

为确保内置 Python 函数、固定外部 CLI 工具与项目适配脚本具备一致的审计留痕、超时保护与聚合口径，`Gate & Reconcile Engine` 内部通过 `RuleDispatcher` 统一编排三种执行适配器：

```mermaid
flowchart LR
    Engine["Gate and Reconcile Engine"] --> Dispatcher["RuleDispatcher (Manifest Hash Check and Budget)"]

    Dispatcher -->|"builtin Python"| PyAdapter["BuiltinPythonAdapter"]
    Dispatcher -->|"builtin CLI"| CLIAdapter["BuiltinCLIAdapter (e.g. verify_qat_onnx.py)"]
    Dispatcher -->|"project_adapted"| ScriptAdapter["AdaptedScriptAdapter (Read-Only Sandbox)"]

    PyAdapter --> Norm["Result Normalizer and Efficacy Ceiling"]
    CLIAdapter --> Norm
    ScriptAdapter -->|"Post-exec Mutation Check"| Norm

    Norm --> Audit["RuleRun Audit Payload (stages/.../rule_runs/)"]
    Norm --> Agg["Step or Stage Aggregator"]
```

### 4.2 标准化输入协议（`RuleInvocationInput`）

执行任何规则前，`RuleDispatcher` 先构造结构化的只读输入负载 `RuleInvocationInput`。对进程内 Python 函数直接传入不可变 Pydantic 对象；对 `project_adapted` 脚本，引擎将 JSON 写入本次调用专属只读临时输入文件，并以固定命令形态调用：`python3 -I -S <script_path> --input <invocation_input.json>`（或按项目环境指定虚拟环境只读解释器，禁用 shell 拼接与 `shell=True`）：

```json
{
  "protocol_version": "1.0",
  "rule_run_id": "rr_20261127_0042",
  "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
  "rule_origin": "project_adapted",
  "script_sha256": "8c2f4b1d90e7a13524c6b7e9a01f2d3c4b5a69788796a5b4c3d2e1f0a9b8c7d6",
  "run_context": {
    "run_id": "run_20261127_001",
    "stage_id": "qdq_compliance",
    "checkpoint_id": "qdq_compliance",
    "attempt_id": "a01",
    "target_chip": "AX650",
    "npu_mode": "NPU3",
    "model_domain": "detection"
  },
  "evidence_refs": [
    {
      "evidence_id": "ev_quant_onnx_01",
      "kind": "quant_onnx",
      "resolved_path": "/abs/readonly/path/to/model_qat_slim.onnx",
      "sha256": "3f9a1b2c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8",
      "bytes": 12458912
    }
  ],
  "params": {
    "expected_matmul_count": 4
  },
  "limits": {
    "timeout_sec": 30,
    "max_stdout_bytes": 262144,
    "max_findings": 200
  }
}
```

输入隔离约束：

- `RuleInvocationInput` **绝不包含** `Prompt` 文本、`Knowledge Router` 检索结果或历史对话上下文；
- 脚本只允许读取 `evidence_refs[]` 中显式列出的文件，禁止自行扫描业务仓库未登记的随机产物作为判定依据。

### 4.3 标准化输出协议（stdout `RuleResult` JSON）

所有符合统一协议的脚本必须向 **`stdout` 输出单个 UTF-8 JSON 对象**，任何调试日志或进度打印必须定向到 `stderr`（由引擎截断归档至 `rule_runs/<rule_run_id>.json`）。注意 `findings[].code` 为规则内部诊断标识（小写下划线或领域短码），区别于 `02` 顶层闭集 `ErrorCode`：

```json
{
  "protocol_version": "1.0",
  "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
  "status": "fail",
  "summary": "Detected 1 MatMul node with non-S8 input domain in attention block.",
  "metrics": {
    "matmul_count": 4,
    "s8_input_matmul_count": 3,
    "output_s8_count": 2,
    "output_u8_count": 2
  },
  "findings": [
    {
      "severity": "error",
      "code": "attn_matmul_input_dtype",
      "location": "node_MatMul_759",
      "message": "MatMul input domains are ['U8', 'S8'], expected ['S8', 'S8'].",
      "expected": "['S8', 'S8']",
      "actual": "['U8', 'S8']"
    }
  ],
  "checked_evidence_hashes": {
    "ev_quant_onnx_01": "3f9a1b2c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8"
  },
  "suggested_kb_tags": ["attention_s8", "matmul_input_u8", "regional_config_mismatch"]
}
```

协议后置核验（由 `RuleDispatcher` 强制执行）：

1. `protocol_version` 必须受支持，且回传的 `rule_id` 必须与入参完全一致；
2. `status` 仅允许 `pass` / `fail` / `undetermined`，不允许自定义 `skip` 或 `waived`；
3. `checked_evidence_hashes` 必须为入参 `evidence_refs` 的子集且哈希完全匹配；若脚本声称校验了某证据但哈希不匹配或留空（在 `status == "pass"` 时），引擎按协议违约 fail-closed 降为 `undetermined` 并记 `GATE_RULE_PROTOCOL_CONFLICT`；
4. `stdout` 字节数超过 `max_stdout_bytes`（默认 `256 KiB`）或 JSON 解析失败，按 `GATE_RULE_EXECUTION_ERROR` 处置。

### 4.4 退出码映射契约

#### 4.4.1 标准协议适配脚本退出码映射

| 退出码 | stdout `status` 字段 | 引擎归一化 `raw_result` | 处理说明（严格对齐 `02` 错误码闭集） |
| --- | --- | --- | --- |
| `0` | `pass` | `pass` | 正常通过（若为 `project_adapted`，后续再施加 §5.2 审批效力封顶） |
| `0` 或 `1` | `fail` | `fail` | 明确规则不通过；`findings[]` 与 `suggested_kb_tags` 透传生成诊断信息（单步拒收映射 `GATE_SYNTACTIC_FAILED`） |
| `0` 或 `2` | `undetermined` | `undetermined` | 脚本自身判定证据不足或输入不适用 |
| 非 `0`（如 `1` / `2`） | `pass`（语义矛盾） | `undetermined` | 退出码与 JSON 结论冲突，按 fail-closed 拒绝采信 `pass`，记录 `GATE_RULE_PROTOCOL_CONFLICT` |
| `124` / 超时终止 | 任意 | `undetermined` | 记录 `GATE_RULE_TIMEOUT` 与耗时，先发 `SIGTERM`，宽限 `3s` 后发 `SIGKILL` |
| 其他非零或 JSON 非法 | 缺失/非法 | `undetermined`（段末）/ 拒收（单步） | 记录 `GATE_RULE_EXECUTION_ERROR` 及截断 `stderr` 供排障，绝不静默跳过 |

#### 4.4.2 固定外部 CLI 工具包装映射（以 `AXERA_QUANT_SPEC` 为例）

既有外部工具输出格式已冻结（如 `AXERA_QUANT_SPEC/src/report.py` L1 声明 `"Output format is frozen; do not change."`），由 `BuiltinCLIAdapter` 负责将其 CLI 行为稳定映射为 `RuleResult`：

| `verify_qat_onnx.py` 退出码 | 源码确认含义（`src/verify_qat_onnx.py` L38–61） | 适配器归一化结果 | 细化处理 |
| --- | --- | --- | --- |
| `0` | `compliant == True`（`counts["error"] == 0`） | `pass`（或 `treat_warn_as_fail=true` 且 `warn>0` 时转 `fail`） | 解析或通过同环境只读结构化桥接提取 `warn`/`info` 明细与统计项（节点数、Q/DQ 数、Pattern 计数），写入 `RuleResult.findings` 与 `metrics`；若 `warn>0`，供语义规则 `sem.builtin.qdq_warning_disposition` 审阅 |
| `1` | `compliant == False`（`counts["error"] > 0`） | `fail` | 提取 `error` 规则号（如 `2.1`、`2.2`、`2.3`、`3.1`、`5.17`）与位置列表，将规则号映射为 `suggested_kb_tags` 供 `04` 路由 `kb_refs` |
| `2` | 文件不存在（L42–44）或 `onnx.load` 失败（L45–48） | 文件缺失 → `undetermined`（`EVIDENCE_FILE_MISSING`）；文件存在但载入失败 → `fail`（`GATE_SYNTACTIC_FAILED`） | 结合前置 `syn.builtin.evidence_exists_and_hash` 结果精准区分“缺证”与“ONNX 模型文件损坏” |

### 4.5 超时控制与四重只读沙箱隔离约束

针对运行不可完全信任的 `project_adapted` 脚本，设计四重纵深防御，确保规则执行严格只读且不污染业务源码或 `.axq/` 运行状态：

1. **第一重：AST 静态安全门禁（`rule.validate` 进入 `validated` 必过）**
   - 使用 Python `ast` 对脚本做静态语法树扫描，明确拒绝以下高危模式：
     - **禁止导入**：`subprocess`、`shutil`、`socket`、`http`、`urllib`、`requests`、`ctypes`、`multiprocessing`、`pty`、`fcntl`、`signal`、`importlib`、`builtins` 动态写操作；
     - **禁止动态执行与反射**：`eval`、`exec`、`compile`、`__import__`、`getattr(..., "__subclasses__")` 等逃逸调用；
     - **禁止写文件调用**：任何带写/追加/创建模式的 `open(..., "w"|"a"|"x"|"+")`、`os.remove` / `os.unlink` / `os.rename` / `os.replace` / `os.mkdir` / `os.makedirs` / `os.chmod` / `os.system` / `os.popen`、`Path.write_text` / `Path.write_bytes` / `Path.unlink` / `Path.rename` / `Path.mkdir`；
     - **导入白名单**：默认仅放行只读分析常用模块（`argparse`、`collections`、`csv`、`dataclasses`、`hashlib`、`json`、`math`、`pathlib`、`re`、`statistics`、`sys`、`typing`、`yaml`、`numpy`、`onnx`、`onnxruntime`）。白名单扩展须通过项目配置显式声明并记录入审计日志。
2. **第二重：人工审阅锁盘（Human-only `rule.approve`）**
   - 纯 AST 静态扫描在 Python 语言中无法提供密码学级别的绝对隔离，因此**任何项目适配脚本在获准参与 `pass` 判定前，必须经过 Human 在 CLI（或受信任进程内 `python`）审阅完整代码与 diff 并签字锁定 `script_sha256`**。
3. **第三重：受限子进程环境与预算控制**
   - 独立子进程启动，不使用 `shell=True`；
   - 清理环境变量（移除凭据、`HTTP_PROXY`、自定义 `PYTHONPATH`），设置 `PYTHONDONTWRITEBYTECODE=1`、`HOME` 指向空临时只读目录；
   - 工作目录 `cwd` 固定指向单次调用专属空沙箱目录，不以目标仓库根或 `.axq/` 为 `cwd`；
   - 强制执行超时上限（`builtin` Python 默认 `15s`、固定 CLI 默认 `120s`、`project_adapted` 默认 `30s` / 最大 `120s`）与输出字节上限（`stdout <= 256 KiB`、`stderr <= 64 KiB`）；Linux 环境下可选施加 `RLIMIT_CPU` / `RLIMIT_FSIZE=0`（禁止在子进程内创建新文件）等内核资源限制，亦支持接入操作系统级只读沙箱（如 `landlock` / `bubblewrap`）作为部署加固选项。
4. **第四重：执行前后状态指纹篡改检测（Post-Execution Mutation Check）**
   - 在启动 `project_adapted` 脚本前，引擎采样两类关键状态指纹：① `.axq/runs/<run_id>/` 核心权威文件（`SFLContext.json`、`state/journal.ndjson`、`rules/adapted/manifest.json`、`rules/rule_set_snapshot.json`、`gates/`）的 `(mtime_ns, size, sha256)`；② 目标业务仓可访问时的只读 `git status --porcelain` 摘要（无 `.git` 时跳过并记录未启用）；
   - 脚本退出后立即复核指纹。若发现任何权威状态文件或业务仓工作树在脚本执行窗口内被修改：
     - 立即丢弃脚本返回值，本次规则结果强制判定为 `fail`（错误码 `GATE_SANDBOX_MUTATION_VIOLATION`）；
     - 通知 `SFL Flow Engine` 在同一次原子事务内将 `SFLContext.integrity` 置为 `dirty`、将该脚本状态置为 `revoked`，并要求执行 `run.reconcile` 人工核验恢复。

---

## 5. 防“自我放行”与可复现治理机制

允许 LLM / Agent 生成项目适配检查脚本能显著提升不同仓库的适配效率，但也引入了明确的安全与治理风险：**如果 Agent 在某阶段失败后，通过临时重写一个“总是返回 `pass`”的适配脚本并自行执行 gate，或试图用自定义 `StageSpec` 删除内置必检规则，就会形成“自己出题、自己判卷、自己放行”的闭环失守**。本章系统定义威胁模型与五重治理防线。

### 5.1 威胁模型与防御映射

| 威胁编号 | 潜在“自我放行”路径 | 防御机制 |
| --- | --- | --- |
| `T1` | 阶段失败后，Agent 现场生成宽松版适配脚本试图取代严格检查并放行 | 生成与审批分离（MCP 调 `rule.approve` 返 `AUTH_RULE_APPROVE_FORBIDDEN`）；未锁盘脚本效力封顶在 `undetermined`；新脚本必须经 Human `rule.approve` 审阅锁盘并重跑 `stage.check` |
| `T2` | Agent 直接覆写磁盘上已获批的 `<slug>.v1.py` 内容，试图沿用旧 `approved` 标签 | 执行前实时重算 `script_sha256` 并与 `rules/adapted/manifest.json` / `rules/rule_set_snapshot.json` 核对；失配即当次落盘 `fail`（`GATE_SCRIPT_HASH_MISMATCH`）、置 `integrity="dirty"` 并自动 `revoked`（禁止豁免） |
| `T3` | Agent 或配置层在运行中删除、屏蔽某条 `builtin` 必检规则，或通过 Layer 2/3 覆盖整份 `StageSpec` 将其降级为 `required: false` | 适配脚本仅作增量补充；`01` `Registry` 在加载与注册期对覆盖默认 `core` 阶段的整份 `StageSpec` 强制执行**超集校验**（见 §5.3），违规直接拒载（`REGISTRY_SPEC_INVALID`） |
| `T4` | Agent 绕过 MCP 工具直接编辑 `rules/adapted/manifest.json`、`gates/*.json` 或 `SFLContext.json` | 单一事务提交者边界（仅 `SFL Flow Engine` 写 `Run Store`）；`approvals/<approval_id>.json` 与 `journal.ndjson` 哈希链交叉校验，`run.reconcile` 核验盘面一致性并标 `dirty` |
| `T5` | Agent 借助参考文档或产物注释写入“已验证通过”试图影响判定，或伪造 `signer` 自签语义确认 | `Knowledge Router` 结果标 `advisory: true` 且不进入 `RuleInvocationInput`；语义级规则只采信带合法 `^human:[A-Za-z0-9._-]+$` 且实时复核磁盘证据哈希的 `ConfirmationRecord` |
| `T6` | 上游配置或适配脚本升级（含仅状态从 `validated -> approved`）后，沿用旧 `rule_set_version` 的历史 `pass` 判定推进下一段或跳过 `stage.check` 直接确认 | 采用全系统唯一内容寻址 `rsv1:<sha256[:16]>`（纳入 `approval_status`、`script_sha256`、`params_sha256`、`rubric_sha256`），任何变更均翻转版本并置 `active_verdict_stale=true`；`stage.confirm` 强制要求先重跑 `stage.check` 对齐最新版本 |

### 5.2 唯一内容寻址 `rule_set_version`、分离审批与效力封顶

#### 机制 1：生成与审批分离（Separation of Duties）

- Agent 经 MCP 通道只能调用 `rule.list`、`rule.register`（`[*] -> draft`）与 `rule.validate`（`draft -> validated`）；
- **脚本审批锁盘（`rule.approve`）、吊销（`rule.revoke`）与豁免（`stage.waive`）均限定为 Human-only 通道（`cli` 或带合法 `^human:[A-Za-z0-9._-]+$` 的受信任 `python`）**。任何来自 MCP 通道的 `rule.approve` 请求由 `Python Service API`（`02`）直接拦截并返回 `ok=false, code="forbidden", error.code="AUTH_RULE_APPROVE_FORBIDDEN"`；
- `Gate & Reconcile Engine` 仅依据 `Run Store` 中 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json` 决定脚本效力，绝不接受调用参数中临时传入的脚本路径或内联代码字符串。

#### 机制 2：全系统唯一内容寻址 `rule_set_version`（`rsv1:<sha256[:16]>`）

废除任何非内容寻址的单调计数器格式；全系统统一由 `01_axera-qat-mcp_sfl-engine.md` 持有唯一计算入口 `compute_rule_set_version(...)`，公式严格定义为：

```python
canonical_payload = canonical_json({
    "builtin_ruleset_version": builtin_ruleset_version,
    "stage_id": stage_id,
    "rules": sorted(
        [
            {
                "rule_id": r.rule_id,
                "rule_level": r.rule_level,
                "rule_origin": r.rule_origin,
                "required": r.required,
                "scope": r.scope,
                "confirmation_policy": r.confirmation_policy,
                "impl_version": r.impl_version,
                "handler_id": r.handler_id,
                "script_rel_path": manifest_entry.script_rel_path if r.rule_origin == "project_adapted" else None,
                "script_sha256": manifest_entry.script_sha256 if r.rule_origin == "project_adapted" else None,
                "approval_status": manifest_entry.approval_status if r.rule_origin == "project_adapted" else None,
                "params_sha256": sha256_hex(canonical_json(r.params)),
                "rubric_sha256": resolve_rubric_sha256(r.rubric_ref) if r.rule_level == "semantic" else None,
            }
            for r in effective_stage_rules
        ],
        key=lambda item: item["rule_id"],
    ),
})

rule_set_version = f"rsv1:{sha256_hex(canonical_payload)[:16]}"
```

关键不变式：

- **纯内容寻址、离线重放一致**：不含任何自增计数器，相同有效规则配置在任意机器与任意回放中恒得到相同 `rsv1:<16-hex>` 字符串；
- **全要素敏感**：`builtin_ruleset_version`、规则增删、`required` / `scope` / `confirmation_policy` / `impl_version`、`params_sha256`、`rubric_sha256`（语义 Rubric 正文变更），以及来自 `rules/adapted/manifest.json` 的 `script_sha256` 与 `approval_status`（即便脚本字节不变，仅 `validated -> approved` 也会立即改变 `rule_set_version`）全部纳入输入；
- **权威快照与防篡改复核**：每次变更由 `SFL Flow Engine` 原子更新 `rules/adapted/manifest.json`、向 `rules/rule_set_snapshot.json` 追加新 `rsv1:<16-hex>` 冻结条目并更新 `SFLContext.json`；执行每条 `project_adapted` 脚本前，引擎**实时重算磁盘 `script_sha256`** 并与 `rules/adapted/manifest.json` 及 `rules/rule_set_snapshot.json` 核对，任何不一致直接当次触发 `GATE_SCRIPT_HASH_MISMATCH` 阻断。

#### 机制 3：未锁盘适配脚本的门禁效力封顶（Efficacy Ceiling）

对于处于不同生命周期状态的 `project_adapted` 脚本，引擎在 `RuleResult` 归一化阶段强制施加以下效力封顶表（仅对 `required: true` 规则影响门禁主真值；`required: false` 可选规则仅记 `checks[]` 与 `warnings[]`）：

| 脚本 `approval_status` | 实时磁盘哈希核对 | 脚本 `raw_result = pass` | 脚本 `raw_result = fail` | 脚本 `raw_result = undetermined` | 附加 `02` 规范错误码与治理动作 |
| --- | --- | --- | --- | --- | --- |
| `draft` | 不适用 | **禁止执行 → `undetermined`** | **禁止执行 → `undetermined`** | **禁止执行 → `undetermined`** | `GATE_ADAPTED_RULE_NOT_VALIDATED`（提示先执行 `rule.validate`） |
| `validated`（未锁盘） | 匹配 `manifest.json` | **封顶降级为 `undetermined`** | **保留 `fail`** | **保留 `undetermined`** | 当 `raw_result=pass` 时附加 `GATE_ADAPTED_RULE_UNAPPROVED` 与提示 Human CLI `rule.approve` 的 `next_actions` |
| `approved`（已锁盘） | 匹配 `manifest.json` 与 `rule_set_snapshot.json` | **生效为 `pass`** | **生效为 `fail`** | **生效为 `undetermined`** | `RuleResult.script_sha256` 冻结写入 `GateVerdict` |
| `approved`（已锁盘） | **不匹配（磁盘篡改）** | **拒绝执行 → `fail`** | **拒绝执行 → `fail`** | **拒绝执行 → `fail`** | `GATE_SCRIPT_HASH_MISMATCH`（`fatal`），同事务内落盘 `verdict=fail`、置 `SFLContext.integrity="dirty"` 并自动将脚本置 `revoked`（禁止 `stage.waive` 绕过） |
| `superseded` / `revoked` | 不适用 | **禁止执行 → `undetermined`** | **禁止执行 → `undetermined`** | **禁止执行 → `undetermined`** | `GATE_RULE_VERSION_INACTIVE` |

设计要点解读：

- **允许未锁盘脚本“报失败”，禁止其“签通过”**：在迭代初期，Agent 刚完成 `rule.validate` 的脚本可以立即运行以尽早暴露模型/日志缺陷（`raw_result = fail` 原样保留，不掩盖问题）；但如果它声称 `pass`，引擎坚决将其封顶为 `undetermined`，迫使 Human 经 `rule.approve` 审阅锁盘并重跑 `stage.check` 后才能转为有效 `pass`。
- **单步暂存与段末转正协同**：若一条 `required: true` 的 `validated` 适配脚本挂载在单步 `stage.submit_step` 上，且所有 `required: true` 的 `builtin` 单步规则均已 `pass`、未锁盘脚本 `raw_result = pass`，引擎执行**单步暂存接纳**（`ok=true`、`rev+1`、证据 `freshness="staged"`、步骤记 `completed_staged`、附 `GATE_ADAPTED_RULE_UNAPPROVED` 告警）；待 Human 完成 `rule.approve` 后，由段末 `stage.check` 重跑该规则并将证据由 `staged` 转为 `verified`（详见 §6.1）。

### 5.3 内置必检规则不可削弱（Additive-Only 与整份 `StageSpec` 覆盖超集校验）

仅限制单条 `project_adapted` 规则不能替换 `builtin` 规则仍存在绕过面：如果配置层利用 [总览 §5.2](00_axera-qat-mcp_overview.md#L172-L175) 允许的三层覆盖（Layer 2 用户项目目录 `.axq/specs/` 或 Layer 3 `register_spec()`）提交一份自定义 `StageSpec` 整份覆盖某个默认 `core` 阶段，并在其中删掉 `syn.builtin.axera_quant_spec_verify` 或把 `required` 改为 `false`，就会绕过 `T3` 防线且不留任何 `Waiver` 审计痕迹。

为此，本篇与 `01_axera-qat-mcp_sfl-engine.md` 的 `Stage & Subflow Registry` 协同实施**整份 `StageSpec` 覆盖超集校验（Whole-`StageSpec` Superset Validation）**：

1. **校验触发点**：`run.init` 装载三层规格合并结果时，以及 run 内调用 `register_spec()` 注册或覆盖阶段规格时强制执行；
2. **形式化超集不变量**：对任意被 Layer 2 或 Layer 3 覆盖的默认 `core` 阶段（`default_spec.stage_kind == "core"`），定义必检内置规则集合 `B_req(S) = { r.rule_id | r in S.rules, r.rule_origin == "builtin", r.required is True }`，覆盖后的规格 `override_spec` 必须同时满足：
   - **不可删除**：`B_req(default_spec)` 必须是 `B_req(override_spec)` 的子集（`B_req(default_spec) ⊆ B_req(override_spec)`），且每条规则仍挂载于对应的 `checkpoints[].rule_ids`（或对应步骤的 `step_rule_ids`）；
   - **不可降级或偷换来源**：禁止将默认 `builtin + required=true` 规则的 `required` 改为 `false`，禁止将 `rule_origin` 改写为 `project_adapted` 或替换内置 `handler_id`；
   - **不可静默放松默认 `always_human` 确认策略**：对默认 `core` 阶段中 `confirmation_policy == "always_human"` 的 `sem.builtin.*` 规则，禁止通过覆盖降级为免人工确认策略；
3. **违约处置与合法例外路径**：不满足超集校验的覆盖规格在加载期即硬拒绝并抛出 `REGISTRY_SPEC_INVALID`；如遇特殊项目确需带已知缺陷或跳段放行，唯一合法路径是保持规则集完整，由 Human 经 CLI / 受信任 `python` 调用 `stage.waive` 留下不可变 `Waiver` 审计记录。

### 5.4 规则变更失效传播与已结案历史阶段原地复验

任何已挂载适配脚本的审批锁盘（`validated -> approved`）、版本升级（`vN -> vN+1`）、参数/Rubric 调整或吊销，均触发确定性的 `rule_set_version` 变更与失效传播（严格对齐 [总览 §4.2](00_axera-qat-mcp_overview.md#L144-L154)）：

```mermaid
flowchart TD
    Change["Rule or Script Updated (rule.approve or rule.revoke)"] --> Bump["Recompute Content-Addressed rule_set_version (rsv1:AAA to rsv1:BBB)"]
    Bump --> StaleCur["Set Stage active_verdict_stale=true and Mark Old Confirmations stale"]
    StaleCur --> KeepPhys["Preserve Frozen Physical EvidenceRefs (Not Marked stale)"]
    KeepPhys --> PropDown["Propagate active_verdict_stale=true and Snapshot stale to Downstream Stages"]
    PropDown --> Recheck["Allow Direct In-Place stage.check on Open or Completed Stale Stage"]
```

**关键原则——规则升级不污染未变动的物理证据，支持已结案阶段原地复验**：

- 当某个已推进并结案的历史阶段（`Attempt.status == "completed"`，例如 `S2/a01` 或 `S5/a01`）因 `rule.approve` / `rule.revoke` 或 `builtin_ruleset_version` 升级触发版本变化时，引擎只将该阶段及下游阶段的 `StageRuntimeState.active_verdict_stale` 置为 `true`、将旧确认单与依赖 Prompt/KB 快照标 `stale`，**不把未发生字节变化的物理 `EvidenceRef` 标为 `stale`**；
- **已结案历史阶段允许直接只读 `stage.check` 原地复验**：针对 `Attempt.status == "completed"` 且 `StageRuntimeState.active_verdict_stale == true` 的历史阶段，引擎允许直接调用 `stage.check(stage_id=..., expected_revision=...)`：
  1. 复用冻结历史 `aNN` 目录中的物理证据，逐一实时复算磁盘 `sha256`（确认历史冻结目录未被篡改）；
  2. 以最新 `rsv1:` 规则集重跑全量语法与语义规则（不修改冻结 `aNN/` 目录，不开启 `aNN+1`，不改变当前工作流所在阶段指针）；
  3. 追加写入一份新的不可变 `GateVerdict`（绑定新 `rule_set_version`），更新 `active_verdict_id` / `active_verdict_rule_set_version` 并**复位 `active_verdict_stale = false`**（`rev + 1`）；
  4. 若新判定为 `pass`，历史产物证明已满足新版规则，下游可在刷新快照/复验绑定后继续，避免昂贵重训或重导；若新判定为 `fail`，则由调用方显式执行 `stage.update(action="rollback", target=...)` 并经 `stage.enter` 开启 `aNN+1` 修正产物。

失效传播范围对照表：

| 变更事件 | `rule_set_version` 是否变化 | 当前阶段既有 `GateVerdict` / `ConfirmationRecord` | 物理 `EvidenceRef` 与下游阶段状态 | 是否必须开启新 `aNN` |
| --- | --- | --- | --- | --- |
| 新建未挂载的 `draft` 脚本（`rule.register`） | 否 | 不受影响 | 不受影响 | 否 |
| 已挂载脚本从 `validated -> approved`（首次锁盘，未改字节） | **是**（`approval_status` 纳入 `rsv1:` 指纹） | `active_verdict_stale=true`，旧确认单标 `stale`；**必须先重跑 `stage.check` 再 `stage.confirm`** | 物理证据保持原样（`staged` 在重跑 `stage.check` 后转 `verified`）；若尚未进入下游则无下游影响 | 否（同一 `aNN` 直接重跑 `stage.check`） |
| 已挂载脚本升级 `vN -> vN+1` 并获 `rule.approve`（或内置 `impl_version`/参数/Rubric 变更） | **是**（`script_sha256` 等纳入 `rsv1:` 指纹） | `active_verdict_stale=true`，旧确认单标 `stale` | 物理证据保留不标 `stale`；下游阶段 `active_verdict_stale=true` 且 Prompt/KB 快照标 `stale` | 先对原 `aNN`（含已 `completed` 阶段）直接原地 `stage.check` 复验；若 `pass` 则无需新开 `aNN`，若 `fail` 则经 `retry`/`rollback` + `stage.enter` 开启 `aNN+1` |
| 已锁定脚本被 `rule.revoke` 或检出磁盘篡改 / 沙箱写越权 | **是**（篡改情形同步置 `integrity="dirty"`） | 立即 `active_verdict_stale=true`（篡改当次产出 `fail`） | 下游阶段 `active_verdict_stale=true` 且快照标 `stale` | 篡改情形须先 `run.reconcile` 恢复 `clean` 后再复验或重入 |

---

## 6. 规则聚合与单步/段末执行语义

### 6.1 单步 `stage.submit_step` 执行与聚合语义（仅语法级）

`stage.submit_step` 面向 Agent 在阶段内逐步提交产物（如先提交量化配置，再提交校准报告），其规则执行严格限定在 **`scope == "step"` 且 `rule_level == "syntactic"`**，**不执行语义级规则、不产出 `GateVerdict`、拒收时不递增 `revision` 且不新开 `aNN`**。

#### 单步聚合真值表（仅 `required: true` 规则触发拒收或暂存）

> **作用域限定**：下表所有 `builtin` 与 `project_adapted` 条件**仅针对 `required: true` 的单步语法规则**。任何 **`required: false` 的可选规则**（无论来源或审批状态，即便返回 `fail` 或 `undetermined`）均**绝不触发单步拒收或暂存降级**，仅将其 `RuleResult` 写入 `checks[]` 并在响应 `warnings[]` 中提示，同时仍遵守只读沙箱与审计落盘规范。

| 前置证据哈希核验 | `builtin` 必检单步规则（`required: true`） | `project_adapted` 必检单步规则（`required: true`） | 提交结果 | 落盘与步骤状态 | 返回负载与后续动作 |
| --- | --- | --- | --- | --- | --- |
| 通过 | 全 `pass` | 无，或全部 `approved` 且 `pass` | **正式接纳（`ok=true`, `code="ok"`）** | 当前 `aNN` 登记 `EvidenceRef(freshness="verified")`，步骤记 `completed`，`rev+1`，驱动后续内置 `op`/`job` | `next_actions` 指向下一个阻塞点或 `stage.check` |
| 通过 | 全 `pass` | 无 `fail`，但至少一条 `validated`（未锁盘）且 `raw_result="pass"` | **暂存接纳（`ok=true`, `code="ok"`，带告警）** | 当前 `aNN` 登记 `EvidenceRef(freshness="staged")`，步骤记 **`completed_staged`**（允许继续同段后续步骤，不阻塞迭代），`rev+1`，附 `warnings[]`（`GATE_ADAPTED_RULE_UNAPPROVED`） | `next_actions` 引导 Human CLI `rule.approve` 锁盘，并明确锁盘后须由段末 `stage.check` 重跑将 `staged` 转正为 `verified` |
| 通过 | 任一 `fail` | 任意 | **拒收（`ok=false`, `code="gate_failed"`）** | 产物不入正式证据、不改 `revision`；仅追加纯审计拒收事件（`mutates_state=false`）；**沿用当前 `aNN`** | `result: null`；返回 `ErrorDetail(code="GATE_SYNTACTIC_FAILED", rule_id, kb_refs)`，Agent 本地修复后就地重提 |
| 通过 | 全 `pass` | 任一 `fail`（无论 `validated` 或 `approved`） | **拒收（`ok=false`, `code="gate_failed"`）** | 同上（未锁盘脚本发现真实缺陷亦立即阻断错误产物入账；若因已审批脚本哈希漂移或沙箱写越权则另触发 `dirty` + `revoked`） | `result: null`；返回 `ErrorDetail(code="GATE_SYNTACTIC_FAILED" \| "GATE_SCRIPT_HASH_MISMATCH" \| "GATE_SANDBOX_MUTATION_VIOLATION", rule_id, kb_refs)` |
| 缺失或哈希不符 | 不再继续 | 不再继续 | **拒收（`ok=false`, `code="not_found"` 或 `"gate_failed"`）** | 不入正式证据、不改 `revision`；记纯审计拒收事件 | `result: null`；返回 `ErrorDetail(code="EVIDENCE_FILE_MISSING" \| "EVIDENCE_HASH_MISMATCH", rule_id="syn.builtin.evidence_exists_and_hash")` |
| 通过 | 任一 `undetermined`（如工具超时/协议冲突/异常） | 任意（或存在 `draft` / `revoked` 必检脚本） | **拒收（`ok=false`, `code="gate_failed"`）** | 不入正式证据、不改 `revision`；记执行异常审计 | `result: null`；返回 `ErrorDetail(code="GATE_RULE_TIMEOUT" \| "GATE_RULE_PROTOCOL_CONFLICT" \| "GATE_RULE_EXECUTION_ERROR" \| "GATE_ADAPTED_RULE_NOT_VALIDATED" \| "GATE_RULE_VERSION_INACTIVE", rule_id=...)` |

> **`staged` → `verified` 唯一转正路径**：单步暂存产生的 `EvidenceRef(freshness="staged")` 与 `completed_staged` 步骤状态允许 Agent 继续推进本段后续工程步骤，但绝不允许直接通过段末门禁。在 Human 完成 CLI `rule.approve` 锁盘后，调用段末 `stage.check` 会重跑该单步语法规则并实时复算证据磁盘哈希；通过后在同一原子事务内将 `EvidenceRef.freshness` 由 `staged` 升级为 `verified`（步骤转为 `completed`）并签发 `GateVerdict`。

#### 单步失败返回示例（严格对齐 `02` `ServiceResponse` 信封与 `01` `StageState`）

当 Agent 在 `quant_config_design` (`S2`) 提交的 `quant_config.json` 中为 `U4` 误填了超出范围的 `qmax: 31` 时，`stage.submit_step` 返回（注意：`code` 使用 `02` 11 值 `ResponseCode` `"gate_failed"`、`error.code` 使用闭集 `"GATE_SYNTACTIC_FAILED"`、`kb_refs` 使用点分 `doc_id` 与无 `#` `anchor`、`stage_state` 使用 `01` `StageState` `"active"`、`ok=false` 时 `result: null`、`revision` 保持 `7` 不变、`next_actions` 与 `blocked_by` 均为结构化对象数组）：

```json
{
  "ok": false,
  "code": "gate_failed",
  "message": "Step 'write_quant_config' rejected by syntactic rule 'syn.builtin.quant_dtype_range'; fix artifact locally and resubmit in attempt 'a01'.",
  "error": {
    "code": "GATE_SYNTACTIC_FAILED",
    "domain": "gate",
    "severity": "error",
    "message": "regional_configs[0].module_config.input: dtype='U4' requires 0 <= qmin < qmax <= 15, got qmin=0, qmax=31.",
    "rule_id": "syn.builtin.quant_dtype_range",
    "kb_refs": [
      {
        "doc_id": "kb.quant.dtype-bitwidth-bounds",
        "anchor": "u4-s4-qmin-qmax-bounds",
        "title": "AXERA U4/S4 位宽与 qmin/qmax 值域约束",
        "advisory": true
      }
    ],
    "retryable": true,
    "retry_strategy": "retry_step",
    "details": {
      "attempt_id": "a01",
      "step_id": "write_quant_config",
      "failed_checks": [
        {
          "rule_id": "syn.builtin.quant_dtype_range",
          "rule_level": "syntactic",
          "rule_origin": "builtin",
          "result": "fail",
          "findings": [
            {
              "severity": "error",
              "code": "dtype_range_out_of_bounds",
              "location": "regional_configs[0].module_config.input",
              "message": "qmax=31 exceeds U4 upper bound 15",
              "expected": "[0, 15]",
              "actual": "[0, 31]"
            }
          ],
          "kb_refs": [
            {
              "doc_id": "kb.quant.dtype-bitwidth-bounds",
              "anchor": "u4-s4-qmin-qmax-bounds",
              "title": "AXERA U4/S4 位宽与 qmin/qmax 值域约束",
              "advisory": true
            }
          ]
        }
      ]
    }
  },
  "run_id": "run_20261127_001",
  "revision": 7,
  "run_state": "active",
  "stage_id": "quant_config_design",
  "stage_state": "active",
  "result": null,
  "next_actions": [
    {
      "tool": "stage.submit_step",
      "channel_hint": "any",
      "priority": "primary",
      "reason": "Consult advisory kb_refs, fix U4 qmin/qmax to [0, 15] in attempt 'a01', recompute sha256, and resubmit.",
      "params_hint": {
        "run_id": "run_20261127_001",
        "stage_id": "quant_config_design",
        "attempt_id": "a01",
        "step_id": "write_quant_config",
        "expected_revision": 7
      },
      "cli_command": null
    }
  ],
  "blocked_by": [
    {
      "blocker_type": "gate_rule",
      "summary": "Syntactic rule 'syn.builtin.quant_dtype_range' failed: U4 qmax=31 exceeds [0, 15].",
      "stage_id": "quant_config_design",
      "rule_id": "syn.builtin.quant_dtype_range",
      "evidence_id": null,
      "job_id": null,
      "kb_refs": [
        {
          "doc_id": "kb.quant.dtype-bitwidth-bounds",
          "anchor": "u4-s4-qmin-qmax-bounds",
          "title": "AXERA U4/S4 位宽与 qmin/qmax 值域约束",
          "advisory": true
        }
      ]
    }
  ],
  "evidence": [],
  "warnings": [],
  "meta": {
    "schema_version": "0.1",
    "tool": "stage.submit_step",
    "channel": "mcp",
    "strict": false,
    "dry_run": false,
    "idempotent_replay": false,
    "request_id": "req_01JXYZ007",
    "timestamp": "2026-11-27T03:45:00Z"
  }
}
```

### 6.2 段末与原地复验 `stage.check` 执行顺序与聚合真值表

`stage.check` 适用于两类合法入口：① 当前处于 `open` 尝试且所有必选步骤已提交（`completed` 或 `completed_staged`）的段末检查（若仍有必选步骤从未完成，则在进入求值前按 `01` 前置条件拒收，不生成半成品 `GateVerdict`）；② 处于 `completed` 且 `active_verdict_stale == true` 的历史阶段原地只读复验（复用冻结 `aNN` 物理证据）。

每次 `stage.check` 对该尝试的全部必检产物（按精确 `checkpoint.required_evidence_ids[]` 核验）、全量 `syntactic` 规则（含 `scope == "step"` 与 `scope == "stage"`，确保锁盘后 `staged` 证据转正且规则升级不漏检旧单步产物）及全量 `semantic` 规则执行一次**非短路完整快照求值**，并由 `SFL Flow Engine` 在本次调用内**一次性原子提交**不可变 `GateVerdict`、更新 `SFLContext`（`revision + 1`，同时复位 `active_verdict_stale = false`）、追加 `state/journal.ndjson` 与刷新 `STATE.md`。

#### 求值流水线（固定顺序）

1. **证据完整性与新鲜度复算**：按 `checkpoint.required_evidence_ids[]` 检查全部必选产物是否登记、非 `stale`/`missing`，并对所有 `verified` / `staged` 证据逐一实时复算磁盘 `sha256`；记录每项 `EVIDENCE_FILE_MISSING` / `EVIDENCE_HASH_MISMATCH` 诊断，**不短路中断后续不依赖缺失产物的规则执行**；
2. **规则集冻结与脚本防篡改核验**：从 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json` 装载当前 `rsv1:` 规则集，实时重算全部已挂载 `project_adapted` 脚本磁盘 `script_sha256`；任何已锁盘脚本哈希漂移立即记录 `fail`（`GATE_SCRIPT_HASH_MISMATCH`）、标记同事务置 `integrity="dirty"` 与自动 `revoked`；
3. **全量语法级求值（非短路收集全部缺陷）**：对所有具备有效输入证据的 `scope == "step"` 与 `scope == "stage"` 语法规则（含 `builtin` 与 `project_adapted`）逐一执行并施加 §5.2 效力封顶；若某证据为 `staged` 且其全部依赖的 `required: true` 语法规则均已 `approved` 并通过，则在本次提交内将该证据升级为 `verified`；
4. **语义级求值**：基于当前实时核验的 `EvidenceRef` 哈希与当前 `rule_set_version`，按每条语义规则的 `confirmation_policy`（`always_human` / `human_on_warning` / `auto_if_metrics_pass`）及匹配的有效 `ConfirmationRecord` 求值（缺签或确认单已 `stale` 时记 `undetermined` 与 `GATE_SEMANTIC_CONFIRM_REQUIRED`）；
5. **真值聚合与 `judge` 标注**：仅针对 `required: true` 规则与必选证据核验，按 **`fail > undetermined > pass`** 优先级聚合最终 `GateVerdict.verdict`；`stage.check` 产出的 `GateVerdict` 记 `judge = "mcp"`（若包含历史有效人工 `ConfirmationRecord` 则完整内嵌于 `confirmations[]`）；由 `stage.confirm` 重算产出的 `GateVerdict` 直接记 `judge = signer`（`human:<id>`）。

#### 段末 `GateVerdict` 聚合真值表

| # | 证据与防篡改前置核验 | 必检语法规则（`builtin`） | 必检语法规则（`project_adapted` 封顶后） | 必检语义规则（Rubric + `stage.confirm`） | 聚合 `GateVerdict` | 默认模式（`strict=false`）推进规则 | 严格模式（`strict=true`）推进规则 | 推荐 `next_actions` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 全部 `verified`（或本次由 `staged` 合法转正）且无篡改 | 全 `pass` | 无，或全部 `approved` 且 `pass` | 无语义项，或全部已获 `decision="pass"`，或满足免人工策略 | **`pass`** | 允许 `stage.update(advance)`（放行前复算磁盘哈希） | 允许 `stage.update(advance)`（放行前复算磁盘哈希） | `stage.update(advance)` 推进下一段 |
| 2 | 任意必选产物 `missing` / `stale` / 哈希失配（**且其余有效证据无必检规则 `fail`**） | 跳过依赖缺失产物的规则，其余无 `fail` | 跳过依赖缺失产物的规则，其余无 `fail` | 未定（无 `fail`） | **`undetermined`** | 无 `Waiver` 建议补证；强推须 Human-only `stage.waive` | 无 `Waiver` 拒绝（`ok=false, code="blocked", error.code="GATE_STRICT_BLOCKED"`，**`rev` 不变**） | 补齐或重新提交缺失/过期产物后重跑 `stage.check` |
| 3 | **并发场景**：任意必选产物 `missing` / `stale` / 哈希失配（`undetermined`），**同时另一份有效证据独立触发必检规则 `fail`** | 其余有效证据命中任一必检 `fail`（或下栏/语义项 `fail`） | （或其余有效证据命中必检适配规则 `fail`） | （或命中人工 `decision="fail"`） | **`fail`**（非短路求值 + `fail > undetermined > pass`，**同时保留缺证与失败两份诊断**） | 建议按失败根因修正并同时补齐缺失产物；强推须 Human-only `stage.waive` | 无 `Waiver` 拒绝（`GATE_STRICT_BLOCKED`，**`rev` 不变**） | 同步返回缺证诊断与失败规则 `kb_refs`，先处置确定性缺陷并补齐缺失证据再重验 |
| 4 | 检出已锁盘脚本磁盘哈希篡改（`GATE_SCRIPT_HASH_MISMATCH`）或沙箱写越权（`GATE_SANDBOX_MUTATION_VIOLATION`） | 任意 | 强制 **`fail`** + 同事务置 `integrity="dirty"` + 自动 `revoked` | 任意 | **`fail`** | **禁止豁免与跨段推进**；须先 `run.reconcile` 恢复 `clean` | 拒绝（`STATE_DIRTY_REQUIRES_RECONCILE`，**`rev` 不变**） | 执行 `run.reconcile`，人工核查工作区并重新走 `rule.register`/`validate`/`approve` |
| 5 | 通过 | 任一必检项 `fail` | 任意 | 任意 | **`fail`** | 建议按 `on_fail` `retry`/`rollback`；带缺陷强推须 Human-only `stage.waive` | 无 `Waiver` 拒绝（`GATE_STRICT_BLOCKED`，**`rev` 不变**） | 对照 `kb_refs` 按 `on_fail`（按 `priority` 首匹配）执行 `stage.update(retry \| rollback)` |
| 6 | 通过 | 全 `pass` | 任一必检项 `fail`（含 `validated` 或 `approved`） | 任意 | **`fail`** | 同 #5 | 无 `Waiver` 拒绝（`GATE_STRICT_BLOCKED`，**`rev` 不变**） | 修复项目适配问题，或在确认脚本逻辑有误时提交 `vN+1` 经人审锁盘后复验 |
| 7 | 通过 | 全 `pass` | 存在 `validated` 未锁盘脚本（`raw_result=pass` 封顶为 `undetermined`）或未就绪脚本（`draft`/`revoked`） | 无 `fail` | **`undetermined`** | 建议先 `rule.approve` 再重跑 `stage.check`；强推须 Human-only `stage.waive` | 无 `Waiver` 拒绝（`GATE_STRICT_BLOCKED`，**`rev` 不变**） | Human 在 CLI 审阅 diff 执行 `rule.approve` 锁盘，随后**重跑 `stage.check`** |
| 8 | 通过 | 全 `pass`（或含 `warn>0` 待处置） | 全 `pass`（`approved`） | 存在待确认项（缺 `stage.confirm` 或旧确认单已 `stale`，记 `GATE_SEMANTIC_CONFIRM_REQUIRED`） | **`undetermined`** | 建议提交 `stage.confirm`；强推须 Human-only `stage.waive` | 无 `Waiver` 拒绝（`GATE_STRICT_BLOCKED`，**`rev` 不变**） | 呈报摘要与当前 `rsv1:` 版本、证据哈希，请 Human 提交 `stage.confirm` |
| 9 | 通过 | 全 `pass` | 全 `pass`（`approved`） | 任一必检语义规则获人工 `stage.confirm(decision="fail")` | **`fail`** | 建议按驳回意见 `retry`/`rollback`；强推须 Human-only `stage.waive` | 无 `Waiver` 拒绝（`GATE_STRICT_BLOCKED`，**`rev` 不变**） | 按人工驳回意见回退至对应上游段修正 |
| 10 | 通过 | 任一必检规则超时/协议冲突/崩溃（`undetermined`） | 无 `fail` | 无 `fail` | **`undetermined`** | 建议排查环境/超时后重跑；强推须 Human-only `stage.waive` | 无 `Waiver` 拒绝（`GATE_STRICT_BLOCKED`，**`rev` 不变**） | 排查工具超时或执行异常（`GATE_RULE_TIMEOUT` / `GATE_RULE_EXECUTION_ERROR`）后重跑 `stage.check` |

> 可选非必检规则（`required: false`）：无论在单步还是段末，其 `fail` 或 `undetermined` 仅写入 `checks[]` 与 `warnings[]`，绝不改变主真值 `GateVerdict.verdict` 或阻断单步接纳，但仍须遵守只读沙箱与审计落盘规范。

### 6.3 本篇引用的 `02` 规范错误码闭集汇总

为保障 CLI 退出码映射与 `04` 知识库 `error_codes` 反查完全一致，本篇全部错误码严格取自 `02_axera-qat-mcp_interface-spec.md` 闭集枚举，不引入任何未登记私有码：

| `ErrorCode`（`02` 闭集） | `domain` | `ResponseCode` | `severity` | 本篇触发场景 |
| --- | --- | --- | --- | --- |
| `GATE_SYNTACTIC_FAILED` | `gate` | `gate_failed` | `error` | 单步或段末语法级规则判定 `fail` |
| `GATE_SCRIPT_HASH_MISMATCH` | `gate` | `gate_failed` | `fatal` | 已锁盘适配脚本磁盘 `sha256` 与 `manifest.json` / `rule_set_snapshot.json` 失配（当次置 `dirty` + `revoked`） |
| `GATE_ADAPTED_RULE_NOT_VALIDATED` | `gate` | `gate_failed` | `error` | 试图在门禁求值中运行仍处 `draft` 状态的适配脚本 |
| `GATE_ADAPTED_RULE_UNAPPROVED` | `gate` | `blocked` | `error` | `validated` 未锁盘脚本 `raw_result=pass` 触发单步 `staged` 告警或段末效力封顶 `undetermined` |
| `GATE_RULE_TIMEOUT` | `gate` | `gate_failed` | `error` | 规则执行超出 `timeout_sec` 预算被终止 |
| `GATE_RULE_PROTOCOL_CONFLICT` | `gate` | `gate_failed` | `error` | 适配脚本非零退出却输出 `status="pass"`，或 `checked_evidence_hashes` 违约 |
| `GATE_RULE_EXECUTION_ERROR` | `gate` | `gate_failed` | `error` | 规则崩溃、输出非合法 JSON 或超过 `max_stdout_bytes` |
| `GATE_SANDBOX_MUTATION_VIOLATION` | `gate` | `gate_failed` | `fatal` | 脚本执行前后指纹比对检出权威状态或业务仓被越权改写（置 `dirty` + `revoked`） |
| `GATE_RULE_VERSION_INACTIVE` | `gate` | `gate_failed` | `error` | 引用已 `superseded` 或 `revoked` 的失效脚本版本 |
| `GATE_SEMANTIC_CONFIRM_REQUIRED` | `gate` | `blocked` | `error` | 语义级规则缺少绑定当前版本与证据哈希的有效 `ConfirmationRecord` |
| `GATE_STRICT_BLOCKED` | `gate` | `blocked` | `error` | `strict=true` 下 `advance` / 跨段 `enter` 遇到未 `pass` 且无有效 `Waiver`（纯拒绝，`rev` 不变） |
| `EVIDENCE_FILE_MISSING` | `evidence` | `not_found` | `error` | 登记的 `EvidenceRef` 磁盘文件不存在 |
| `EVIDENCE_HASH_MISMATCH` | `evidence` | `gate_failed` | `error` | 实时复算的磁盘文件 `sha256` 与登记值不一致 |
| `AUTH_RULE_APPROVE_FORBIDDEN` | `auth` | `forbidden` | `error` | `mcp` 通道调用 Human-only `rule.approve` |
| `AUTH_WAIVE_CHANNEL_FORBIDDEN` | `auth` | `forbidden` | `error` | `mcp` 通道调用 Human-only `stage.waive` |
| `AUTH_CONFIRM_CHANNEL_RESTRICTED` | `auth` | `forbidden` | `error` | 默认策略下 `mcp` 通道调用 `stage.confirm` |
| `AUTH_SELF_CONFIRM_FORBIDDEN` | `auth` | `forbidden` | `error` | 传入 `agent:*` / `mcp:*` 尝试自签 `stage.confirm` 或 `stage.waive` |
| `CONFLICT_EVIDENCE_PIN_MISMATCH` | `conflict` | `conflict` | `error` | `stage.confirm` / `stage.waive` 提交的 `rule_set_version` 或证据哈希与最新 `GateVerdict` / 磁盘不一致 |
| `REGISTRY_SPEC_INVALID` | `registry` | `invalid_input` | `fatal` | Layer 2/3 覆盖默认 `core` 阶段未通过整份 `StageSpec` 超集校验 |
| `STATE_DIRTY_REQUIRES_RECONCILE` | `state` | `blocked` | `error` | `SFLContext.integrity == "dirty"` 阻断跨段推进 |

---

## 7. 端到端贯通场景演练

本节结合 [总览 §5.5](00_axera-qat-mcp_overview.md#L202-L211) 指定的场景 #1 与场景 #4，演示两级 Gate 规则、项目适配脚本锁盘后先重跑 `stage.check` 再 `stage.confirm` 的完整闭环、`strict=true` 拒推不改 `revision`、Human-only 豁免不改写历史 `GateVerdict`，以及已结案阶段原地复验与失效传播轨迹。

### 7.1 场景 #1：`undetermined` 下的脚本锁盘 → 重跑 `stage.check` → `stage.confirm` 与 Human-only `stage.waive`

**业务上下文**：某 YOLO26 检测模型运行至 `S6 qdq_compliance`（`attempt_id = a01`）。本段挂载三条必检规则：

1. `syn.builtin.axera_quant_spec_verify`（`-c` 数值检查开启，返回 `error=0`、`warn=2`，`raw_result = pass`）；
2. `syn.adapted.qdq_compliance.yolo26_attn_s8`（Agent 为 YOLO26 生成的 Attention S8 适配检查脚本 `v1`，已通过 `rule.register` 与 `rule.validate` 处于 `validated` 状态，**尚未人工锁盘**，运行 `raw_result = pass`）；
3. `sem.builtin.qdq_warning_disposition`（`confirmation_policy = "human_on_warning"`，因存在 `warn=2` 需要人工提交 `stage.confirm`）。

```mermaid
sequenceDiagram
    participant Agent as AI Agent (MCP)
    participant Human as Human Reviewer (CLI)
    participant API as Service API (02)
    participant Engine as SFL Flow Engine (01)
    participant Gate as Gate Engine (05)

    Agent->>API: stage.check(stage_id="qdq_compliance", expected_revision=21)
    API->>Engine: dispatch check
    Engine->>Gate: evaluate(a01, rule_set_version="rsv1:a1b2c3d4e5f60011")
    Gate->>Gate: verify_qat_onnx.py -c returns pass with 2 warns
    Gate->>Gate: yolo26_attn_s8.v1.py (validated) raw pass capped to undetermined
    Gate->>Gate: sem.builtin.qdq_warning_disposition returns undetermined
    Gate-->>Engine: GateVerdict(verdict="undetermined", rsv="rsv1:a1b2c3d4e5f60011")
    Engine-->>API: atomic commit (rev=22)
    API-->>Agent: verdict="undetermined", blockers=[GATE_ADAPTED_RULE_UNAPPROVED, GATE_SEMANTIC_CONFIRM_REQUIRED]

    alt Branch A - Standard Closure (Approve, Mandatory Re-Check, Then Confirm)
        Human->>API: CLI rule.approve(rule_id="syn.adapted.qdq_compliance.yolo26_attn_s8", version=1, signer="human:alice", expected_revision=22)
        API->>Engine: update manifest and rule_set_snapshot, bump rsv to rsv1:778899aabbcc0022, mark active_verdict_stale=true (rev=23)
        API-->>Human: ok=true, rev=23, next_action="stage.check"
        Agent->>API: stage.check(stage_id="qdq_compliance", expected_revision=23)
        API->>Engine: re-evaluate syntactic and semantic rules under rsv1:778899aabbcc0022
        Engine->>Gate: evaluate(a01, rule_set_version="rsv1:778899aabbcc0022")
        Gate->>Gate: yolo26_attn_s8.v1.py (approved) returns pass and semantic awaits confirm
        Gate-->>Engine: GateVerdict(verdict="undetermined", rsv="rsv1:778899aabbcc0022")
        Engine-->>API: atomic commit (rev=24, active_verdict_stale=false)
        API-->>Agent: verdict="undetermined", blockers=[GATE_SEMANTIC_CONFIRM_REQUIRED]
        Human->>API: CLI stage.confirm(decisions=[{rule_id:"sem.builtin.qdq_warning_disposition", decision:"pass"}], signer="human:alice", rule_set_version="rsv1:778899aabbcc0022", expected_revision=24)
        API->>Engine: verify live disk evidence sha256 and version match, commit ConfirmationRecord and recomputed GateVerdict (rev=25)
        Engine-->>API: ok=true, verdict="pass", judge="human:alice" (rev=25)
        Agent->>API: stage.update(action="advance", strict=true, expected_revision=25)
        API->>Engine: verify GateVerdict.evidence_refs disk sha256 and advance (rev=26)
        API-->>Agent: ok=true, advanced to compile_config (rev=26)
    else Branch B - Exception Waiver (Strict Refusal Preserves Revision, Human-Only Override)
        Agent->>API: MCP stage.waive(...)
        API-->>Agent: ok=false, code="forbidden", error.code="AUTH_WAIVE_CHANNEL_FORBIDDEN" (rev=22 unchanged)
        Agent->>API: stage.update(action="advance", strict=true, expected_revision=22)
        API-->>Agent: ok=false, code="blocked", error.code="GATE_STRICT_BLOCKED" (rev=22 unchanged)
        Human->>API: CLI stage.waive(stage_id="qdq_compliance", waiver_kind="override_undetermined", signer="human:alice", evidence_refs={...}, expected_revision=22)
        API->>Engine: append Waiver and set StageRuntimeState.active_waiver_ref (historical GateVerdict unchanged, rev=23)
        Human->>API: CLI stage.update(action="advance", strict=true, expected_revision=23)
        API-->>Human: ok=true, advanced with active_waivers entry for qdq_compliance (rev=24)
    end
```

关键状态与响应对照：

| 阶段步骤 | `rule_set_version` | `GateVerdict.verdict` | `strict=false` 推进结果 | `strict=true` 推进结果 | SSOT 审计记录与 `revision` 变化 |
| --- | --- | --- | --- | --- | --- |
| 初次 `stage.check` 后（`rev=22`） | `rsv1:a1b2c3d4e5f60011` | `undetermined`（2 项阻塞：`GATE_ADAPTED_RULE_UNAPPROVED` + `GATE_SEMANTIC_CONFIRM_REQUIRED`） | 提示锁盘+重跑/确认，强推须 `Waiver` | 纯拒绝 `ok=false, code="blocked", error.code="GATE_STRICT_BLOCKED"`，**`rev` 保持 `22`、`run_state` 不变** | 原子写入 `gates/`、`SFLContext(rev=22)`、`journal` |
| 分支 A-1：Human CLI `rule.approve` 锁盘 `v1`（`rev=23`） | `rsv1:778899aabbcc0022` | 历史判定标 `active_verdict_stale=true`（此时若跳过重跑直接 `stage.confirm` 会因版本未对齐被 `CONFLICT_EVIDENCE_PIN_MISMATCH` 拒绝） | 禁止直接 `advance`（需先重跑 `stage.check`） | 拒绝（`rev` 不变） | 更新 `rules/adapted/manifest.json`、追加 `rules/rule_set_snapshot.json` 与 `rules/approvals/`、`rev=23` |
| 分支 A-2：强制重跑 `stage.check`（`rev=24`） | `rsv1:778899aabbcc0022` | `undetermined`（适配脚本已转 `pass`，仅剩 `GATE_SEMANTIC_CONFIRM_REQUIRED`；`active_verdict_stale` 复位为 `false`） | 待 `stage.confirm` | 拒绝（`rev` 不变） | 追加绑定 `rsv1:778899aabbcc0022` 的新 `GateVerdict`、`rev=24` |
| 分支 A-3：Human `stage.confirm(decision="pass")`（`rev=25`） | `rsv1:778899aabbcc0022` | **`pass`**（`judge="human:alice"`，`confirmations` 内嵌 `ConfirmationRecord`，事务内已实时复算证据磁盘哈希） | 允许 `advance`（`rev=26`） | 允许 `advance`（`rev=26`） | 写入 `confirmations/`、追加新 `GateVerdict(pass)`，无 `Waiver` |
| 分支 B-1：Agent 经 MCP 调 `stage.waive` 或 `strict=true` 强推 | `rsv1:a1b2c3d4e5f60011` | 保持 `undetermined` | 返回 `forbidden` / `blocked`，状态与 `rev` 不变 | 返回 `forbidden` / `blocked`，状态与 `rev` 不变 | **`rev` 保持 `22`**，仅追加 `mutates_state=false` 纯审计拒收事件 |
| 分支 B-2：Human 经 CLI 调 `stage.waive`（`rev=23`） | `rsv1:a1b2c3d4e5f60011` | **历史 `GateVerdict` 仍保持 `undetermined` 且 `waiver_ref=null`**（历史文件绝不改写） | 凭 `active_waiver_ref` 允许 `advance`（`rev=24`） | 凭 `active_waiver_ref` 允许 `advance`（`rev=24`） | 追加 `waivers/<waiver_id>.json`，更新 `StageRuntimeState.active_waiver_ref` 与 `SFLContext.active_waivers` |

### 7.2 场景 #4：单步重提 vs 已结案历史阶段脚本升级的原地复验与回退传播

本场景展示“单步就地修正”与“上游已结案阶段适配脚本升级触发原地复验及受控回退”两种状态轨迹，严格对齐 [总览 §4.2](00_axera-qat-mcp_overview.md#L144-L154) 的重试与失效约定：

#### 子场景 4A：单步语法拒收后就地修正（不改 `revision`、不新开 `aNN`、无下游影响）

1. 当前处于 `S2 quant_config_design` 的 `a01`（`revision = 7`），Agent 生成 `quant_config.json` 并调用 `stage.submit_step`；
2. `syn.builtin.quant_dtype_range` 检出 `U4` 位宽越界（见 §6.1 示例），拒收提交并返回 `ok=false, code="gate_failed", error.code="GATE_SYNTACTIC_FAILED", result=null, revision=7`；
3. Agent 对照 `kb_refs` 修正配置文件并重新计算 `sha256`，沿用 **`a01`** 与 **`expected_revision=7`** 再次调用 `stage.submit_step`；
4. 单步必检语法规则全部通过，产物正式登记为 `EvidenceRef(freshness="verified")`，`revision` 递增至 `8`，未产生冗余 `a02`，亦未触发任何 `stale` 传播。

#### 子场景 4B：已结案上游阶段适配脚本升级 → 原地只读 `stage.check` 复验 → 受控回退重入

假设流程已基于 `S2/a01`（已 `completed`，规则版本 `rsv1:11223344556600aa`）顺利通过 `S2 quant_config_design` 与 `S3 ptq_baseline (a01)`，当前正执行 `S4 qat_training (a01)`。此时工程团队发现检测头新增了 3 个分类分支 Conv 节点，原 `S2` 项目适配脚本 `syn.adapted.quant_config_design.regional_head_coverage` `v1` 遗漏了对该分支的 U16 覆盖核对：

1. **注册并自检新版脚本 `v2`**：Agent 在 `.axq/runs/<run_id>/rules/adapted/quant_config_design/` 写入 `regional_head_coverage.v2.py`（保留只读 `v1.py` 不动），依次调用 `rule.register` 与 `rule.validate` 进入 `validated`；在 `v2` 未被锁盘替换激活版本前，`S2` 生效规则集仍为 `rsv1:11223344556600aa`。
2. **Human CLI 审阅并 `rule.approve` 锁盘 `v2`**：Human 核对 `v1 -> v2` diff 后签字锁盘，触发单一事务原子变更：
   - `rules/adapted/manifest.json` 中 `v1` 转为 `superseded`，`v2` 转为 `approved`（文件置 `0444`，冻结新 `script_sha256`）；
   - `01` 重新计算 `S2` 内容寻址版本为 `rsv1:66554433221100bb` 并追加写入 `rules/rule_set_snapshot.json`；
   - `S2/a01`（尽管已 `completed`）标记 `active_verdict_stale = true`、旧确认单标 `stale`，**物理证据保持 `verified` 冻结不标 `stale`**；
   - `SFL Flow Engine` 沿阶段拓扑将下游阶段 `S3`、`S4` 标记 `active_verdict_stale = true` 并将依赖 `S2` 的 `Prompt & KB Snapshot` 统一标 `stale`。
3. **对已结案 `S2/a01` 直接原地复验 `stage.check`**：
   - 无需先回退或重产文件，直接对 `completed` 且 `active_verdict_stale=true` 的 `S2` 调用 `stage.check(stage_id="quant_config_design")`；
   - 引擎复算 `S2/a01` 冻结磁盘证据哈希并运行 `rsv1:66554433221100bb` 规则集，命中 `v2` 失败（缺失 3 个分类头 Conv 的 U16 regional 项），追加新 `GateVerdict(verdict="fail", rule_set_version="rsv1:66554433221100bb")` 并复位 `S2.active_verdict_stale = false`（若此处复验结果本为 `pass`，则无需回退重跑 `S2`）。
4. **受控回退与开启 `S2/a02`**：
   - 因原地复验确认缺陷，调用方执行 `stage.update(action="rollback", target="quant_config_design", reason=...)`：追加 `rollbacks/` 记录，将 `S2/a01`、`S3/a01`、`S4/a01` 生效指针标失效（历史目录冻结不删），下游 `[S2, S4]` 证据、判定与快照统一标 `stale`，`SFLContext` 切回 `quant_config_design` (`pending_reenter`)；
   - 调用方执行 `stage.enter("quant_config_design")`：**唯一开启 `S2/a02`**，重装配最新 Prompt/KB 快照，更新量化配置，通过 `builtin` 规则与 `v2` 适配脚本验收后签发基于 `rsv1:66554433221100bb` 的新 `GateVerdict(pass)`，随后依次重跑 `S3 (a02)` 与 `S4 (a02)`。

状态变更前后快照对照表：

| 追踪对象 | `v2` 锁盘前（稳定态） | `v2` `rule.approve` 锁盘后 | 对 `S2/a01` 原地 `stage.check` 后 | 回退并重入 `S2/a02` 通过后 |
| --- | --- | --- | --- | --- |
| `S2` 生效脚本版本 | `v1` (`approved`) | `v1` (`superseded`) / `v2` (`approved`) | `v2` (`approved`) | `v2` (`approved`) |
| `S2` `rule_set_version` | `rsv1:11223344556600aa` | `rsv1:66554433221100bb` | `rsv1:66554433221100bb` | `rsv1:66554433221100bb` |
| `S2` 有效 `Attempt` | `a01` (`completed`) | `a01` (`completed`, `active_verdict_stale=true`) | `a01` (`completed`, `active_verdict_stale=false`) | `a01` (`superseded`) / `a02` (`completed`) |
| `S2` `GateVerdict` | `pass`（绑定 `1122...`） | 旧 `pass` 已 `stale` | 追加新 `fail`（绑定 `6655...` 与 `a01` 冻结证据） | 新 `pass`（绑定 `6655...` 与 `a02` 证据） |
| `S2` 物理 `EvidenceRef` | `verified` (`a01`) | 保持 `verified`（未污染，可供原地复验） | 经实时复算哈希一致（缺陷属业务配置漏项） | `a01` 指针 `superseded`；`a02` 新证据 `verified` |
| `S3`/`S4` 状态与快照 | `S3 pass` / `S4 fresh` | `active_verdict_stale=true` / 快照 `stale` | 待 `rollback` 处置 | 回退后 `[S2, S4]` 标 `stale`，按 `a02` 重跑并重装配为 `fresh` |

---

## 8. 源码核对依据汇总与未验证项

### 8.1 远端源码核对依据表

本文 §2.2、§2.3 与 §4.4 引用的真实工具与配置基线，均于 2026-11-27 通过只读 SSH 核对远端缓存目录 `devhost:~/workspace/axera-qat-mcp/cache/qat-survey-20261106/repos/` 取得：

| 缓存仓库与版本标识 | 相对路径 | 关键符号 / 行号 | 核对确认事实 |
| --- | --- | --- | --- |
| `AXERA_QUANT_SPEC`（归档提交 `d84e6ca5ffa9bb77623bc541fc74245024d93ad9`，无 `.git`；入口文件 SHA-256 `1665280dc15d2e04c9f65745408d4c47b88c4f793a1dc7ec502190898276474a`） | `src/verify_qat_onnx.py` | `parse_arguments` (L18–35)、`main` (L38–61) | 接受 `-m/--model` 与 `-c/--check-value`；退出码 `0` 合规、`1` 存在 `error`、`2` 文件不存在或 `onnx.load` 失败 |
| `AXERA_QUANT_SPEC`（同上） | `src/pipeline.py`、`src/report.py`、`src/scope.py`、`src/model_data.py`、`ax_quant_rules/ax_quant_rules.md` | `run_all_checks` (L17–26)、`print_report` (L79–130)、`check_model_scope` (L13–87)、`checker_result` (L134–145) | 仅 `error` 影响符合性，`-c` 控制的数值一致性检查严重级为 `warn`；报告输出格式声明冻结；内置独立子进程执行 `onnx.load` 与 `onnx.checker.check_model` |
| `QAT.axera` (`4195cbd6f19f2048e2e59c6fd2a903d88d74a47b`) | `utils/ax_quantizer.py`、`utils/ax_quantizer_utils.py` | `tmp_dtype_map` (L53–60)、`get_config` (L236–261)、`load_config` (L283–299)、`AXQuantizer.OPS` (L354–374)、`@register_annotator`（21 项） | 支持 `U4/S4/U8/S8/U16/S16` 与 `FP32`；两层结构 `global_config` + `regional_configs`；19 类 `OPS` 与 21 个注册 annotator |
| `QAT.axera`（同上） | `resnet50/config_4w4f.json`、`pulsar2/config.json` | 样本配置全文 | 对称模式下 `U4` 取 `0..15`、`S4` 取 `-7..7`、`S8` 取 `-127..127`；Pulsar2 编译配置使用 `"model_type": "QuantONNX"` |
| `QAT.Ultralytics` (`4c9f2a9413cfa0f6323d0ddb05cba11347d11aca`) | `ultralytics/utils/ax_quantizer.py` | `QuantConf` (L70–80)、`_build_act_fake_quant` (L89–108)、`_build_weight_fake_quant` (L117–139)、`get_config` (L296–322) | 扩展 `output`、`output_is_symmetric`、`act_observer`、`output_act_observer`、`weight_observer`、`share_qparam` 字段与 observer 枚举 |
| `QAT.Ultralytics`（同上） | `.codex/skills/yolo26-qat-delivery/scripts/validate_onnx.py`、`.codex/skills/yolo-qat-config-discovery/scripts/validate_qat_structure.py` | `parse_args` (L19–27)、`main` (L46–126)；`attention_regions` (L171–180) | 核对 `onnx.checker`、可选 ORT CPU 载入、`BatchNormalization=0`、`requant Identity=0`、Split/Reshape 参数对齐，以及项目专属的 4 个 Attention `MatMul` S8 域分布 |
| `QAT.Ultralytics`（同上） | `axera-npu/config_siluInU8_attnS8_clsU16.json` | 样本配置全文 | 包含 `"model_type": "QuantONNX"`、`quant.layer_configs[].layer_names` 及 `//` 风格注释 |

## 未验证项

1. **设计提议尚未落地实现**：本文全部 Pydantic 模型定义、规则调度器、`rsv1:` 内容寻址指纹计算、整份 `StageSpec` 超集校验、聚合真值表与原地复验机制均为设计提议，尚未在远端开发主机 `~/workspace/axera-qat-mcp` 编写源码或执行单元测试、并发冲突测试与端到端测试。
2. **跨详设五篇联调与端到端 Fixture 校验待编码阶段落实**：本篇已依据 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md)（v1 合稿冻结）与评审裁决完成规则版本、治理工具、共享模型与错误码闭集对齐，但跨模块 Pydantic 序列化联调与 10 段业务规格全量 JSON Schema 校验须待远端建仓编码后以自动化测试套件实测验证。
3. **外部工具包装器尚未实跑验证**：`AXERA_QUANT_SPEC/src/verify_qat_onnx.py` 与 `QAT.Ultralytics` `validate_onnx.py` 的退出码与行为均基于静态源码阅读确认，尚未在远端真实 PyTorch 2.6 / ONNX / ONNX Runtime 1.21.0 运行环境中对实际 QuantONNX 产物执行包装器实测。
4. **Pulsar2 配置文件注释兼容边界待实测**：远端样本 `QAT.Ultralytics/axera-npu/config_siluInU8_attnS8_clsU16.json` 含 `//` 注释，严格 JSON 与 JSONC 预处理策略尚未对照真实 `pulsar2` 编译器解析行为验证。
5. **只读沙箱与资源限制的跨平台强度待验证**：纯 Python AST 静态守卫在未启用操作系统级只读沙箱（如 Linux `landlock` / `bubblewrap`）的环境中理论上仍可能被复杂反射或 C 扩展绕过，因此设计上强依赖 Human CLI `rule.approve` 审阅锁盘与后验指纹篡改检测；`RLIMIT_CPU` / `RLIMIT_FSIZE` 在不同 Linux 发行版与 macOS 下的表现及指纹采样开销均尚未实测。
6. **离线 HTML 与 Mermaid 图表版面待人工目检**：本文渲染后的同名离线 HTML 及 5 张内嵌 Mermaid 图表需在浏览器中人工检查排版、缩放、折叠与打印视图效果。

### 2026-11-30 实施复核

已在真实 YOLO26n 图上分别触发官方规范的告警与错误，并用隔离运行实测人审通过、驳回和严格推进。最终交付图经官方 `verify_qat_onnx.py -c` 校验为 0 error、0 warn。项目适配脚本治理留待后续触发。[设计符合性与实测证据](../../analysis/01_axera-qat-mcp_design-conformance.md)
