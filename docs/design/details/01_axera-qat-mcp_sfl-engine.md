# SFL 流程引擎、通用框架与 Run Store 详细设计

> 本文档位于 `docs/design/details/`，上承 [00_axera-qat-mcp_requirements.md](../00_axera-qat-mcp_requirements.md)、[01_axera-qat-mcp_architecture.md](../01_axera-qat-mcp_architecture.md) 与 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md)（共享对象约定 v1 合稿冻结与三视图基线），定义 `axera-qat-mcp` 的核心编排引擎、通用注册与校验框架以及 SSOT 单一事实来源持久化底座。
>
> **证据口径声明**：本文中标注为“上位基线”的约束（组件分工、`<resource>.<action>` 全量 23 工具命名、共享对象 v1 冻结字段名、最小状态枚举与四条边界原则）继承自上位设计文档；全部 Pydantic v2 精确模型、Python 包布局、状态迁移表、调度循环、单事务落盘协议、`stale` 传播与 `reconcile` 算法均为**本专题设计提议**，尚待在远端开发主机 `devhost` 实现与实测验证（详列于文末“未验证项”）。

## 1. 设计范围、包布局与组件协作

### 1.1 职责边界与跨详设接缝约定

本专题对应总览 C4 Level 3 架构中的青色核心组件及琥珀色通用框架底座，负责以下五个子系统的详细设计，并通过显式 Python Protocol 与 Pydantic v2 模型向其余四份专题详设提供稳定契约：

| 子系统 | 本专题负责范围 | 对外提供的契约（消费方） | 明确不越界编写 |
| --- | --- | --- | --- |
| `SFL Flow Engine` | 唯一状态机、阶段五步闭环、合法流转裁决（含 `finalize_core` 与 `external_intake`）、`--strict` 请求级纯拒绝拦截、`stage.refresh` 原地快照刷新、`stage.confirm` / `stage.waive` / `rule.*` 语义处理、单一事务提交编排、自引导 `next_actions` 计算 | 向 `02_axera-qat-mcp_interface-spec.md` 暴露进程内引擎动作接口与 `EngineActionResult` 业务负载 | MCP JSON-RPC / CLI 参数解析、`ServiceResponse` 协议信封、错误码全表与退出码映射 |
| `Built-in Step & Job Manager` | 内置确定性步骤（`op`）同步执行器、两阶段防重复脱离会话异步长作业（`job`）意图登记/启动/只读探测/版本化终态入账/确认取消、写动作驱动至下一阻塞点循环 | 向 `03_axera-qat-mcp_qat-stages.md` 提供 `StepHandlerProtocol` 与 `JobAdapterProtocol` | AXERA QAT 具体训练/导出/编译脚本命令与业务参数组装 |
| `Run Store (SSOT)` | `.axq/` 精细目录布局、单事务原子提交、run 级文件锁、乐观并发 `expected_revision`、`idempotency_key` 幂等重放、`journal.ndjson` 尾部定序哈希链与重放、`STATE.md` 派生折叠 | 向 `01` 引擎提供唯一写入提交入口；向 `02`/`04` 提供只读快照查询协议 | 业务阶段产物语义解释、知识库语料文件内部结构 |
| 通用 `Stage & Subflow Registry` 框架 | 混合注册机制、三层覆盖加载器、Pydantic v2 Schema、Additive-Only 超集校验、`inputs`/`outputs` 到 `depends_on` DAG 自动推导、`spec_version` 冻结、`register_spec()` 与 `handler_id` 绑定 API | 向 `03_axera-qat-mcp_qat-stages.md` 承接默认 10 段 YAML/JSON 规格与步骤处理器注册；向外部开发者提供自定义扩展入口 | 默认 10 段 AXERA QAT 业务规格内容、源码取证产物列表与阶段回退配置明细 |
| 通用 `Gate & Reconcile` 执行与核验框架 | 单步语法校验与未锁盘暂存接纳、段末全量 `step`+`stage` 语法规则与 `confirmation_policy` 语义三值聚合、唯一内容寻址 `rule_set_version` 计算、`rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json` 治理核验、已结案阶段原地复验、六维 `run.reconcile` 与 `clean/dirty` 闭环、下游 `stale` 传播算法 | 向 `05_axera-qat-mcp_gate-rules.md` 提供 `RuleHandlerProtocol` 与 `AdaptedScriptRunnerProtocol` 执行契约；向 `03_axera-qat-mcp_qat-stages.md` 提供 `on_fail` 与 `rule_id` 挂载消费 | 具体语法检查规则实现、LLM 生成项目适配检查脚本的工作流与 AST 自检规则细节、语义 rubric 文本及 Prompt/知识图谱检索算法（归 `04`/`05`） |

核心运行红线（全引擎强制不变量）：

1. **单一事务提交者（Single Transaction Committer）**：`SFL Flow Engine` 是唯一允许调用 `RunStore.commit()` 的组件；`Registry`、`Step & Job Manager`、`Gate & Reconcile`、`Prompt Assembler` 仅返回不可变计算结果、待落盘文件载荷或探测事件，由引擎组装 `CommitBundle` 一次性原子提交。
2. **只读接口绝不调度**：`env.doctor`、`run.status`、`run.export`、`stage.next`、`job.status`、`rule.list`、`kb.search` 仅持有只读访问视图，绝不执行内置 `op`、不启动 `job`、不修改 `revision`。
3. **`stage.enter` 为 `Attempt (aNN)` 唯一开启点**：任何流转动作（`stage.update(retry)`、`stage.update(rollback)`）与原地刷新动作（`stage.refresh`）绝不创建 `aNN` 目录；历史结案目录永不修改。
4. **知识与真值解耦**：`Prompt Assembler` / `Knowledge Router`（`04`）产出的 `SnapshotRef` 与 `knowledge_refs` 始终标记 `advisory: true`，绝不作为 `GateVerdict` 的判定输入。
5. **常规拒绝不变量**：任何返回 `ok=false` 的常规拒绝调用（包括 `strict=true` 门禁拦截、单步语法拒收、权限拒绝、并发/幂等冲突）均不修改 `SFLContext.run_state` 与权威状态、不递增 `revision`（可从日志尾部追加 `mutates_state=False` 的纯审计事件维持哈希链连续）；仅在放行或验收实时哈希复算检出磁盘篡改时触发防篡改自卫升级（置 `integrity=dirty`）。

### 1.2 Python 包目录布局建议

整个 `axera-qat-mcp` 采用单 Python 包部署，严格遵循四层单向依赖（Interface → Orchestration → Core Capabilities → Persistence），各专题详设在源码树中的落位清晰隔离（注：远端源码仓尚未建仓，以下为建议目录布局，建仓后以实际仓库为准）：

```text
src/axera_qat_mcp/
├── __init__.py
├── models/                         # [01] 共享 Pydantic v2 核心模型（唯一类型源）
│   ├── __init__.py
│   ├── enums.py                    # 全部状态与分类枚举（严格对齐总览 §4.1 / §5.1）
│   ├── spec.py                     # StageSpec / StepSpec / TaskGroupSpec / ArtifactSpec / CheckpointSpec / RuleSpec / OnFailRoute
│   ├── context.py                  # SFLContext / StageRuntimeState / InputBaseline / PinnedStageSpec
│   ├── execution.py                # Attempt / StepExecutionRecord / EvidenceRef / TaskPack / TaskPackStepItem
│   ├── gate.py                     # RuleFinding / RuleResult / SemanticDecision / ConfirmationRecord / GateVerdict / Waiver / Rollback / AdaptedRuleManifestEntry / RuleSetSnapshot / RuleApprovalRecord
│   ├── snapshot.py                 # SnapshotRef / KnowledgeRefAdvisory
│   ├── job.py                      # JobIntent / AsyncJobHandle / JobSyncReceipt / JobProbeResult
│   ├── journal.py                  # JournalEvent / CommitBundle / IdempotencyRecord
│   ├── reconcile.py                # ReconcileFinding / ReconcileReport
│   └── outcomes.py                 # EngineActionResult / NextActionHint / BlockReason（交 02 封装）
├── registry/                       # [01] 通用混合注册与三层覆盖加载框架
│   ├── __init__.py
│   ├── protocols.py                # StepHandlerProtocol / JobAdapterProtocol / RuleHandlerProtocol
│   ├── loader.py                   # 三层 YAML/JSON 规格加载器与指纹计算
│   ├── validator.py                # inputs/outputs DAG 自动推导、Additive-Only 超集校验、task_group 断点、handler 绑定与 on_fail 静态校验
│   └── registry.py                 # StageRegistry（register_spec / resolve / freeze_snapshot）
├── store/                          # [01] Run Store (SSOT) 持久化底座
│   ├── __init__.py
│   ├── protocols.py                # RunStoreReadProtocol / RunStoreProtocol
│   ├── layout.py                   # .axq/ 路径解析与越界路径防护（禁止逃逸 run 目录）
│   ├── lock.py                     # POSIX flock 独占锁与超时控制
│   ├── atomic.py                   # 临时文件 + fsync + os.replace 原子落盘工具
│   ├── journal.py                  # journal.ndjson 尾部定序追加、SHA-256 哈希链校验与重放折叠
│   ├── state_md.py                 # STATE.md 单向派生折叠渲染器
│   ├── idempotency.py              # idempotency_key 摘要索引与重放查找
│   └── fs_store.py                 # LocalFileRunStore 单事务提交实现
├── runner/                         # [01] 内置确定性 op 与两阶段脱离会话异步 job 管理
│   ├── __init__.py
│   ├── step_runner.py              # 内置 op 同步执行器与证据哈希收集
│   ├── job_manager.py              # 两阶段意图登记、作业启动、只读探活、版本化终态同步与确认取消
│   └── job_shim.py                 # 独立进程组子包装器（heartbeat.json / exit.json）
├── gate/                           # [01] 通用 Gate 求值、规则版本治理与 Reconcile 核验框架
│   ├── __init__.py
│   ├── protocols.py                # RuleHandlerProtocol / AdaptedScriptRunnerProtocol
│   ├── rule_version.py             # 唯一内容寻址 rule_set_version 计算、manifest/rule_set_snapshot 权威读写与实时防篡改核验
│   ├── evaluator.py                # 单步语法校验（含未锁盘暂存）、段末全量 step+stage 语法与 confirmation_policy 三值聚合、已结案阶段原地复验
│   ├── invalidation.py             # 四类重试与规则/基线变更的精细 stale 失效传播算法
│   └── reconciler.py               # 六维 run.reconcile 磁盘一致性核验器
├── engine/                         # [01] SFL Flow Engine 编排核心与唯一事务提交者
│   ├── __init__.py
│   ├── protocols.py                # PromptAssemblerProtocol（由 04 实现注入，含唯一 6 维 compute_deps_fingerprint）
│   ├── state_machine.py            # 合法状态迁移表、--strict 纯拒绝拦截、三维状态联动与 dirty 修复重入
│   ├── scheduler.py                # Drive-to-Next-Block 调度循环（含 external_intake 跳过与两阶段 job 启动）
│   ├── guidance.py                 # 自引导 next_actions 与 blocked_by 推导器
│   └── flow_engine.py              # SFLFlowEngine（init/enter/next/refresh/submit/check/confirm/waive/update/job/rule/reconcile）
├── api/                            # [02] Python Service API、通道权限校验与 ServiceResponse 信封
├── mcp/                            # [02] MCP Server 轻量适配层
├── cli/                            # [02] ax_qat CLI 轻量适配层
├── stages/                         # [03] AXERA QAT 默认 10 段 YAML 规格、步骤与回退映射
├── knowledge/                      # [04] 本地 Markdown + YAML/JSON 知识路由与 Prompt Assembler
└── rules/                          # [05] 内置语法规则库、项目适配脚本受控协议与语义 rubric
```

包间静态导入约束（可通过 CI 静态依赖检查强制执行）：

| 子包 | 允许导入的内部子包 | 明确禁止导入 |
| --- | --- | --- |
| `models` | 无（仅标准库与 `pydantic`） | `registry`、`store`、`runner`、`gate`、`engine`、`api`、`stages`、`knowledge`、`rules` |
| `registry` | `models` | `store`、`engine`、`api`、`mcp`、`cli` |
| `store` | `models` | `registry`、`runner`、`gate`、`engine`、`api`、`knowledge`、`rules` |
| `runner` | `models`、`registry`、`store.layout`（只读路径辅助） | `store.fs_store`（禁止直接提交事务）、`engine`、`api` |
| `gate` | `models`、`registry`、`store.protocols`（只读视图）、`store.journal`（只读校验） | `store.fs_store`（禁止直接写盘）、`engine`、`api`、`knowledge`（禁止读知识库参与判定） |
| `engine` | `models`、`registry`、`store`、`runner`、`gate`（并通过 Protocol 调用 `04`/`05`） | `api`、`mcp`、`cli`（引擎不感知传输协议） |
| `api` / `mcp` / `cli`（`02`） | `models`、`engine`、`registry`、`stages`、`knowledge`、`rules`（装配入口） | 禁止绕过 `engine` 直接调用 `store.commit()` |

### 1.3 单一事务提交者与内部组件交互图

下图展示 `01` 内部组件与外部协议接口之间的单向控制流与唯一写入路径：

```mermaid
flowchart TD
    subgraph Adapters["02 Interface and Service Layer"]
        PyAPI["Python Service API (Facade + Channel Guard)"]
    end

    subgraph EngineBox["01 SFL Flow Engine (Sole Transaction Committer)"]
        Flow["SFLFlowEngine (Action Coordinator)"]
        SM["StateMachine (5-Step Loop + Strict Guard + Rule Governance)"]
        Sched["DriveToNextBlock Scheduler"]
        Guide["NextActions Guidance Resolver"]
    end

    subgraph Frameworks["01 Generic Frameworks (Pure Compute / Read-Only)"]
        Reg["StageRegistry (3-Layer Hybrid + Additive-Only + DAG)"]
        Runner["StepAndJobManager (op runner + 2-phase detached job)"]
        Gate["GateAndReconcileFramework (Eval + RuleVersion + Stale + Reconcile)"]
    end

    subgraph ExternalPlugs["03 / 04 / 05 Plugged Providers"]
        Specs03["03 Default 10-Stage Specs and Handlers"]
        Prompt04["04 PromptAssembler and KnowledgeRouter (advisory)"]
        Rules05["05 Builtin Rules and Adapted Scripts"]
    end

    subgraph Persistence["01 Run Store (SSOT)"]
        Store["LocalFileRunStore (flock + tail-seq journal + atomic commit)"]
        Disk["Workspace .axq/ (SFLContext + journal + rules/manifest + aNN + gates + jobs + STATE.md)"]
    end

    PyAPI -->|"in-process action + channel (mcp/cli/python)"| Flow
    Flow --> SM
    Flow --> Sched
    Flow --> Guide
    Flow -->|"resolve pinned StageSpec"| Reg
    Sched -->|"run op / 2-phase intent + launch / sync job"| Runner
    Flow -->|"eval rules / rule governance / reconcile / stale"| Gate
    Flow -->|"assemble TaskPack + compute_deps_fingerprint (advisory)"| Prompt04
    Reg -.->|"loads layers"| Specs03
    Gate -.->|"executes via RuleHandler / AdaptedScriptRunner"| Rules05
    Flow -->|"ONLY caller: commit(CommitBundle)"| Store
    Runner -.->|"detached job writes heartbeat/exit only"| Disk
    Gate -.->|"read-only hash, manifest, baseline probe"| Disk
    Store -->|"atomic write + fsync + journal tail append"| Disk
```

## 2. 核心数据模型（Pydantic v2 精确定义）

全部核心数据对象统一使用 **Pydantic v2**（`pydantic >= 2.6`，`ConfigDict(extra="forbid")` 防止未声明字段静默混入）定义，作为序列化落盘、`02` 导出 MCP JSON Schema 以及 `03`/`04`/`05` 填充消费的唯一类型来源。所有时间字段统一使用 UTC ISO-8601 `datetime`（序列化带 `Z` 后缀），所有 SHA-256 字段统一为 64 位小写十六进制字符串，所有人工签署人统一匹配 `^human:[A-Za-z0-9._-]+$`。

### 2.1 状态枚举基线（对齐总览 §4.1 与 §5.1）

| 枚举类 | 对齐对象 | 枚举值 | 权威归属与说明 |
| --- | --- | --- | --- |
| `RunState` | `SFLContext.run_state` | `init \| active \| blocked \| completed` | 总览 §4.1 冻结枚举 |
| `IntegrityState` | `SFLContext.integrity` | `clean \| dirty` | 总览 §4.1 冻结枚举 |
| `DeliveryState` | `SFLContext.delivery` | `in_progress \| core_delivered \| e2e_verified` | 总览 §4.1 冻结枚举 |
| `AttemptStatus` | `Attempt.status` | `open \| completed \| failed \| superseded` | 总览 §4.1 冻结枚举 |
| `StepStatus` | `StepExecutionRecord.status` / `TaskPackStepItem.status` | `pending \| running \| completed \| completed_staged \| skipped_external \| failed \| stale` | 支持单步未锁盘暂存接纳（`completed_staged`）与外部入账跳过（`skipped_external`） |
| `EvidenceFreshness` | `EvidenceRef.freshness` | `staged \| verified \| stale \| missing` | 总览 §4.1 冻结枚举 |
| `VerdictValue` | `GateVerdict.verdict` / `RuleResult.result` | `pass \| fail \| undetermined` | 总览 §4.1 冻结枚举 |
| `ApprovalStatus` | `AdaptedRuleManifestEntry.approval_status` / `RuleResult.approval_status` | `draft \| validated \| approved \| superseded \| revoked` | 与 `05` 适配脚本五态生命周期完全一致 |
| `JobStatus` | `AsyncJobHandle.status` / `JobSyncReceipt.status` | `created \| running \| cancelling \| succeeded \| failed \| cancelled \| unknown` | 总览 §4.1 冻结枚举（含确认退出前过渡态 `cancelling`） |
| `SnapshotFreshness` | `SnapshotRef.freshness` | `fresh \| stale` | 总览 §5.1 冻结枚举 |
| `ActorChannel` | `JournalEvent.channel` / 服务调用通道 | `mcp \| cli \| python` | 全系统统一三值（对齐总览 §3.2 与 `02`） |
| `RouteAction` | `OnFailRoute.recommended_action` / `stage.update(action)` | `advance \| retry \| rollback \| finalize_core` | 新增 `finalize_core` 支持 core 完结封顶 |
| `StageState` | `StageRuntimeState.stage_state` | `not_started \| pending_reenter \| active \| awaiting_job \| awaiting_check \| awaiting_confirm \| passed \| waived \| failed \| stale \| external_pending` | 本专题补全的完整阶段运行态，供 `02` 在 `ServiceResponse.stage_state` 透传 |

```python
from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Sha256Hex = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
SnakeCaseId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")]
AttemptId = Annotated[str, Field(pattern=r"^a\d{2,}$")]
HumanSigner = Annotated[str, Field(pattern=r"^human:[A-Za-z0-9._-]+$")]


class StrictModel(BaseModel):
    """Base model for all SSOT persisted and contract objects."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True, str_strip_whitespace=True)


class RunState(StrEnum):
    INIT = "init"
    ACTIVE = "active"
    BLOCKED = "blocked"
    COMPLETED = "completed"


class IntegrityState(StrEnum):
    CLEAN = "clean"
    DIRTY = "dirty"


class DeliveryState(StrEnum):
    IN_PROGRESS = "in_progress"
    CORE_DELIVERED = "core_delivered"
    E2E_VERIFIED = "e2e_verified"


class StageKind(StrEnum):
    CORE = "core"
    EXTERNAL = "external"
    CUSTOM = "custom"


class StageState(StrEnum):
    NOT_STARTED = "not_started"
    PENDING_REENTER = "pending_reenter"
    ACTIVE = "active"
    AWAITING_JOB = "awaiting_job"
    AWAITING_CHECK = "awaiting_check"
    AWAITING_CONFIRM = "awaiting_confirm"
    PASSED = "passed"
    WAIVED = "waived"
    FAILED = "failed"
    STALE = "stale"
    EXTERNAL_PENDING = "external_pending"


class AttemptStatus(StrEnum):
    OPEN = "open"
    COMPLETED = "completed"
    FAILED = "failed"
    SUPERSEDED = "superseded"


class ExecMode(StrEnum):
    OP = "op"
    JOB = "job"
    AGENT = "agent"


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    COMPLETED_STAGED = "completed_staged"
    SKIPPED_EXTERNAL = "skipped_external"
    FAILED = "failed"
    STALE = "stale"


class EvidenceStorageMode(StrEnum):
    INLINE = "inline"
    EXTERNAL_REF = "external_ref"


class EvidenceFreshness(StrEnum):
    STAGED = "staged"
    VERIFIED = "verified"
    STALE = "stale"
    MISSING = "missing"


class RuleLevel(StrEnum):
    SYNTACTIC = "syntactic"
    SEMANTIC = "semantic"


class RuleOrigin(StrEnum):
    BUILTIN = "builtin"
    PROJECT_ADAPTED = "project_adapted"


class RuleScope(StrEnum):
    STEP = "step"
    STAGE = "stage"


class ApprovalStatus(StrEnum):
    DRAFT = "draft"
    VALIDATED = "validated"
    APPROVED = "approved"
    SUPERSEDED = "superseded"
    REVOKED = "revoked"


class VerdictValue(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNDETERMINED = "undetermined"


class SnapshotKind(StrEnum):
    PROMPT = "prompt"
    KNOWLEDGE_ROUTE = "knowledge_route"


class SnapshotFreshness(StrEnum):
    FRESH = "fresh"
    STALE = "stale"


class JobStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    CANCELLING = "cancelling"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class WaiverKind(StrEnum):
    SKIP_STAGE = "skip_stage"
    ADVANCE_WITH_DEFECT = "advance_with_defect"
    OVERRIDE_UNDETERMINED = "override_undetermined"


class RouteAction(StrEnum):
    ADVANCE = "advance"
    RETRY = "retry"
    ROLLBACK = "rollback"
    FINALIZE_CORE = "finalize_core"


class ActorChannel(StrEnum):
    MCP = "mcp"
    CLI = "cli"
    PYTHON = "python"
```

### 2.2 阶段与步骤规格模型（`StageSpec` / `StepSpec` / `RuleSpec`）

严格保留总览 §5.1 全部冻结字段名，并在模型校验器中固化默认单出口 checkpoint（`checkpoint_id = stage_id`、按精确 `required_evidence_ids` 校验）、`exec_mode` 与 `handler_id` 约束、`StepSpec.inputs/outputs`、`OnFailRoute` 优先级互斥路由，以及 `RuleSpec` 的 `confirmation_policy` / `impl_version` / `params` / `timeout_sec` / `step_ids` 字段：

```python
class ArtifactSpec(StrictModel):
    """Expected artifact declaration in a stage or step (keyed by exact evidence_id)."""
    evidence_id: str = Field(min_length=4, max_length=128)
    kind: SnakeCaseId
    path_pattern: str = Field(description="Relative path template inside aNN/artifacts/ or external ref")
    storage_mode: EvidenceStorageMode = EvidenceStorageMode.INLINE
    required: bool = True
    produced_by: SnakeCaseId | None = Field(
        default=None,
        description="Optional step_id that produces this artifact",
    )
    consumed_by_stages: list[SnakeCaseId] = Field(
        default_factory=list,
        description="Explicit downstream consumer stages; empty means no automatic cross-stage assumption beyond lineage",
    )
    binding_fields: list[str] = Field(default_factory=list)
    mints_binding: str | None = None


class StepSpec(StrictModel):
    """Single step in StageSpec.subflows[]."""
    step_id: SnakeCaseId
    title: str
    exec_mode: ExecMode
    handler_id: str | None = Field(
        default=None,
        description="Required when exec_mode is op or job; bound in Step/Job Registry",
    )
    task_group_id: SnakeCaseId | None = Field(
        default=None,
        description="Required when exec_mode is agent; must reference StageSpec.task_groups[]",
    )
    inputs: list[str] = Field(
        default_factory=list,
        description="Consumed evidence_ids; auto-derived into depends_on DAG edges by RegistryValidator",
    )
    outputs: list[str] = Field(
        default_factory=list,
        description="Produced evidence_ids; paired with inputs to derive intra-stage DAG edges",
    )
    depends_on: list[SnakeCaseId] = Field(default_factory=list)
    expected_artifacts: list[SnakeCaseId] = Field(default_factory=list)
    step_rule_ids: list[str] = Field(
        default_factory=list,
        description="Syntactic rule_ids evaluated on step submission or op/job completion",
    )
    acceptance_criteria: list[str] = Field(default_factory=list)
    skip_on_external_intake: bool = Field(
        default=False,
        description="If True and Attempt.execution_mode='external_intake', step is marked skipped_external",
    )
    retryable: bool = True
    timeout_sec: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _validate_mode_bindings(self) -> "StepSpec":
        if self.exec_mode in (ExecMode.OP, ExecMode.JOB) and not self.handler_id:
            raise ValueError(f"step '{self.step_id}' with exec_mode={self.exec_mode} requires handler_id")
        if self.exec_mode == ExecMode.AGENT and not self.task_group_id:
            raise ValueError(f"step '{self.step_id}' with exec_mode=agent requires task_group_id")
        if self.exec_mode in (ExecMode.OP, ExecMode.JOB) and self.task_group_id is not None:
            raise ValueError(f"mechanical step '{self.step_id}' must not belong to an agent task_group")
        return self


class TaskGroupSpec(StrictModel):
    """Context delivery unit grouping 1-3 adjacent agent steps sharing one config/eval baseline."""
    task_group_id: SnakeCaseId
    title: str
    goal: str
    step_ids: list[SnakeCaseId] = Field(min_length=1)
    shared_constraints: list[str] = Field(default_factory=list)


class CheckpointSpec(StrictModel):
    """Stage exit gate checkpoint; validates exact required_evidence_ids first, then kind & sha256."""
    checkpoint_id: SnakeCaseId
    rule_ids: list[str] = Field(default_factory=list)
    required_evidence_ids: list[str] = Field(
        default_factory=list,
        description="Exact required evidence_ids; prevents optional artifacts of the same kind from masking missing deliverables",
    )
    description: str = ""


class RuleSpec(StrictModel):
    """Rule mount declaration inside StageSpec.rules[].

    Naming convention (Overview §5.1):
    syn.builtin.* | syn.adapted.<stage_id>.* | sem.builtin.* | sem.stage.<stage_id>.*
    Runtime hash & approval_status for project_adapted scripts live authoritatively in
    rules/adapted/manifest.json and rules/rule_set_snapshot.json (NOT frozen in StageSpec).
    """
    rule_id: str = Field(min_length=2, max_length=128)
    rule_level: RuleLevel
    rule_origin: RuleOrigin = RuleOrigin.BUILTIN
    scope: RuleScope = RuleScope.STAGE
    step_ids: list[str] = Field(
        default_factory=list,
        description="Bound step_ids when scope=step; empty for stage-scoped rules",
    )
    handler_id: str | None = Field(
        default=None,
        description="Python rule handler for builtin syntactic rules",
    )
    impl_version: str | None = Field(
        default=None,
        description="Semantic version or digest of builtin rule implementation (included in rule_set_version)",
    )
    script_rel_path: str | None = Field(
        default=None,
        description="Optional initial hint for project_adapted script; runtime authority is rules/adapted/manifest.json",
    )
    script_sha256: Sha256Hex | None = Field(
        default=None,
        description="Optional hint only; NOT required in StageSpec; runtime authority is rules/adapted/manifest.json",
    )
    required: bool = True
    confirmation_policy: Literal[
        "always_human",
        "human_on_warning",
        "auto_if_metrics_pass",
    ] = "always_human"
    params: dict[str, Any] = Field(default_factory=dict)
    timeout_sec: int = Field(default=120, ge=1)
    required_evidence_ids: list[str] = Field(default_factory=list)
    rubric_ref: str | None = Field(default=None, description="Semantic rubric anchor defined by 05")
    kb_error_code: str | None = Field(default=None, description="Optional hint mapped by 02/04 to kb_refs")
    description: str = ""

    @model_validator(mode="after")
    def _validate_rule_origin(self) -> "RuleSpec":
        if self.rule_level == RuleLevel.SYNTACTIC and self.rule_origin == RuleOrigin.BUILTIN and not self.handler_id:
            raise ValueError(f"builtin syntactic rule '{self.rule_id}' requires handler_id")
        if self.scope == RuleScope.STEP and self.rule_level != RuleLevel.SYNTACTIC:
            raise ValueError(f"step-scoped rule '{self.rule_id}' must be syntactic")
        return self


class OnFailRoute(StrictModel):
    """Failure-to-rollback target mapping declared by stage specs (03); first match by priority wins."""
    rule_id: str = Field(description="Specific rule_id or '*' wildcard fallback")
    priority: int = Field(
        default=100,
        ge=1,
        description="Ascending match priority (lower number checked first; first match is exclusive)",
    )
    symptom_match: str | None = Field(
        default=None,
        description="Optional diagnostic symptom tag/code matched against RuleResult findings/detail",
    )
    recommended_action: RouteAction = RouteAction.RETRY
    target_stage_id: SnakeCaseId | None = Field(
        default=None,
        description="Earliest stage able to regenerate the faulty evidence; required when action=rollback",
    )
    reason_template: str = ""

    @model_validator(mode="after")
    def _validate_target(self) -> "OnFailRoute":
        if self.recommended_action == RouteAction.ROLLBACK and not self.target_stage_id:
            raise ValueError(f"on_fail route for '{self.rule_id}' with rollback requires target_stage_id")
        return self


class StageSpec(StrictModel):
    """Declarative stage specification loaded by Hybrid StageRegistry (01/03)."""
    stage_id: SnakeCaseId
    alias: str | None = Field(default=None, description="Domain shorthand such as S0..S9")
    stage_kind: StageKind = StageKind.CORE
    spec_version: str = Field(min_length=1, description="Semantic version or content digest tag")
    title: str = ""
    description: str = ""
    external_intake_supported: bool = Field(
        default=False,
        description="Whether stage.enter accepts execution_mode='external_intake' to bypass local job steps",
    )
    required_doc_ids: list[str] = Field(
        default_factory=list,
        description="Hard-required KB doc_ids consumed by 04 Knowledge Router",
    )
    subflows: list[StepSpec] = Field(default_factory=list)
    task_groups: list[TaskGroupSpec] = Field(default_factory=list)
    checkpoints: list[CheckpointSpec] = Field(default_factory=list)
    artifacts: list[ArtifactSpec] = Field(default_factory=list)
    rules: list[RuleSpec] = Field(default_factory=list)
    on_fail: list[OnFailRoute] = Field(default_factory=list)
    prompt_template_ref: str = Field(
        description="Template identifier resolved by 04 PromptAssembler (e.g. tmpl.<stage_id>.v1)",
    )
    requires_external_tools: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ensure_default_checkpoint(self) -> "StageSpec":
        if not self.checkpoints:
            all_rule_ids = [r.rule_id for r in self.rules]
            req_ev_ids = [a.evidence_id for a in self.artifacts if a.required]
            self.checkpoints = [
                CheckpointSpec(
                    checkpoint_id=self.stage_id,
                    rule_ids=all_rule_ids,
                    required_evidence_ids=req_ev_ids,
                    description="Default single exit checkpoint",
                )
            ]
        return self
```

### 2.3 运行期上下文与尝试模型（`SFLContext` / `Attempt`）

`SFLContext` 是单次 run 的 SSOT 主入口（落盘为 `SFLContext.json`）。为保证 `aNN/` 历史目录一旦结案即冻结只读，每次尝试的逻辑生命周期投影由 `SFLContext.stages[stage_id]` 与 `journal.ndjson` 共同维护，`superseded` 通过追加事件与生效指针更新表达，不改写历史冻结文件。

```python
class InputBaseline(StrictModel):
    """Normalized run input baseline (persisted to context/baseline.json and summarized in SFLContext)."""
    target_repo_path: str
    target_repo_git_head: str | None = None
    target_repo_dirty_at_init: bool = False
    model_name: str
    model_domain: str = ""
    target_chip: str
    eval_protocol_summary: str
    accuracy_target: dict[str, Any] = Field(default_factory=dict)
    baseline_files_sha256: dict[str, Sha256Hex] = Field(default_factory=dict)
    extra_constraints: dict[str, Any] = Field(default_factory=dict)


class PinnedStageSpec(StrictModel):
    """Frozen static stage specification fingerprint captured at run.init or register_spec."""
    stage_id: SnakeCaseId
    alias: str | None = None
    stage_kind: StageKind
    spec_version: str
    spec_sha256: Sha256Hex
    source_layer: Literal["package_default", "user_override", "run_registered"]


class EvidenceRef(StrictModel):
    """Verifiable evidence reference bound by SHA-256 (aligned with Overview §5.1)."""
    evidence_id: str = Field(min_length=4, max_length=128)
    stage_id: SnakeCaseId
    attempt_id: AttemptId
    path: str = Field(description="Run-relative path for inline; normalized path for external_ref")
    sha256: Sha256Hex
    bytes: int = Field(ge=0)
    kind: SnakeCaseId
    storage_mode: EvidenceStorageMode
    produced_by: str = Field(description="step_id, job:<job_id>, or actor identifier")
    binding_id: str | None = Field(
        default=None,
        description="Optional composite lineage binding ID minted/verified across stages (03)",
    )
    freshness: EvidenceFreshness = EvidenceFreshness.STAGED
    superseded_by: str | None = None
    recorded_at: datetime


class SnapshotRef(StrictModel):
    """Immutable Prompt or Knowledge Route snapshot reference (aligned with Overview §5.1)."""
    snapshot_id: str = Field(min_length=4, max_length=128)
    kind: SnapshotKind
    stage_id: SnakeCaseId
    attempt_id: AttemptId
    task_group_id: str = Field(
        min_length=1,
        description="Target task_group_id for prompt snapshots, or '*' for stage-level knowledge_route snapshots",
    )
    path: str = Field(description="Run-relative path under prompts/ or knowledge/")
    sha256: Sha256Hex
    deps_fingerprint: Sha256Hex
    corpus_version: str
    freshness: SnapshotFreshness = SnapshotFreshness.FRESH
    created_at: datetime


class StepExecutionRecord(StrictModel):
    """Runtime execution state of one StepSpec within an Attempt."""
    step_id: SnakeCaseId
    exec_mode: ExecMode
    status: StepStatus = StepStatus.PENDING
    submission_count: int = Field(default=0, ge=0)
    rejected_count: int = Field(default=0, ge=0)
    active_evidence_ids: list[str] = Field(default_factory=list)
    active_job_id: str | None = None
    latest_job_receipt_ref: str | None = Field(
        default=None,
        description="Run-relative path to latest committed immutable jobs/<job_id>/sync_r<rev>.json",
    )
    last_error_rule_ids: list[str] = Field(default_factory=list)
    completed_at: datetime | None = None
    stale_reason: str | None = None


class Attempt(StrictModel):
    """Append-only stage execution attempt (aNN). Sole opener: stage.enter."""
    attempt_id: AttemptId
    attempt_no: int = Field(ge=1)
    stage_id: SnakeCaseId
    status: AttemptStatus = AttemptStatus.OPEN
    execution_mode: Literal["local", "external_intake"] = "local"
    spec_version: str
    spec_sha256: Sha256Hex
    rule_set_version: str
    opened_by_event_id: str
    opened_at: datetime
    closed_at: datetime | None = None
    superseded_by: AttemptId | None = None
    input_evidence_refs: list[str] = Field(default_factory=list)
    step_records: dict[SnakeCaseId, StepExecutionRecord] = Field(default_factory=dict)
    evidence_refs: dict[str, EvidenceRef] = Field(default_factory=dict)
    snapshot_refs: list[SnapshotRef] = Field(default_factory=list)
    job_ids: list[str] = Field(default_factory=list)
    latest_verdict_id: str | None = None
    stale: bool = False
    stale_reasons: list[str] = Field(default_factory=list)


class StageRuntimeState(StrictModel):
    """Per-stage live summary inside SFLContext."""
    stage_id: SnakeCaseId
    stage_kind: StageKind
    stage_state: StageState = StageState.NOT_STARTED
    attempt_counter: int = Field(default=0, ge=0)
    active_attempt_id: AttemptId | None = None
    last_attempt_id: AttemptId | None = None
    attempt_statuses: dict[AttemptId, AttemptStatus] = Field(
        default_factory=dict,
        description="Projected logical status of all aNN attempts; frozen aNN/ files are never mutated",
    )
    current_rule_set_version: str | None = Field(
        default=None,
        description="Latest effective rule_set_version reflected in rules/rule_set_snapshot.json",
    )
    active_verdict_id: str | None = None
    active_verdict: VerdictValue | None = None
    active_verdict_rule_set_version: str | None = None
    active_verdict_stale: bool = False
    active_waiver_ref: str | None = None
    stale_reasons: list[str] = Field(default_factory=list)
    updated_at: datetime | None = None


class ReconcileSummary(StrictModel):
    """Compact summary of the last run.reconcile execution embedded in SFLContext."""
    last_reconciled_at: datetime
    last_reconciled_revision: int
    integrity: IntegrityState
    error_count: int = 0
    warning_count: int = 0
    report_path: str | None = None


class JobIntent(StrictModel):
    """Pre-spawn job launch intent persisted under jobs/<job_id>/intent.json before Popen."""
    job_id: str
    run_id: str
    stage_id: SnakeCaseId
    attempt_id: AttemptId
    step_id: SnakeCaseId
    handler_id: str
    intent_revision: int = Field(ge=0)
    spec_path: str
    created_at: datetime
    pid: int | None = None
    pgid: int | None = None
    process_create_time: float | None = None


class SFLContext(StrictModel):
    """Authoritative runtime context (SSOT), persisted atomically as SFLContext.json."""
    schema_version: Literal["sfl-context/v1"] = "sfl-context/v1"
    run_id: str = Field(min_length=4, max_length=128)
    revision: int = Field(default=0, ge=0)
    last_journal_seq: int = Field(
        default=0,
        ge=0,
        description="Journal seq of the last mutates_state=True commit; append always reads tail of journal.ndjson",
    )
    last_event_hash: Sha256Hex | None = None
    run_state: RunState = RunState.INIT
    integrity: IntegrityState = IntegrityState.CLEAN
    delivery: DeliveryState = DeliveryState.IN_PROGRESS
    baseline_ref: str = "context/baseline.json"
    specs_snapshot_ref: str = "context/specs_snapshot.json"
    adapted_manifest_ref: str = "rules/adapted/manifest.json"
    rule_set_snapshot_ref: str = "rules/rule_set_snapshot.json"
    baseline_summary: InputBaseline
    stage_order: list[SnakeCaseId] = Field(min_length=1)
    stage_specs_pinned: dict[SnakeCaseId, PinnedStageSpec]
    current_stage_id: SnakeCaseId | None = None
    stages: dict[SnakeCaseId, StageRuntimeState]
    pending_job_intents: dict[str, JobIntent] = Field(
        default_factory=dict,
        description="Map of '<stage_id>:<attempt_id>:<step_id>' -> JobIntent for 2-phase anti-duplicate launch",
    )
    active_jobs: dict[str, SnakeCaseId] = Field(
        default_factory=dict,
        description="Map of job_id -> stage_id for unsynced, running, or cancelling jobs",
    )
    active_job_receipts: dict[str, str] = Field(
        default_factory=dict,
        description="Map of job_id -> latest committed immutable sync_r<rev>.json path",
    )
    active_waivers: dict[str, str] = Field(
        default_factory=dict,
        description="Map of waiver_id -> stage_id for currently effective waivers",
    )
    blocked_by: list[str] = Field(default_factory=list)
    reconcile_summary: ReconcileSummary | None = None
    created_at: datetime
    updated_at: datetime
```

### 2.4 判定、确认、豁免、回退、规则治理与任务包模型

`RuleResult`、`GateVerdict`、`TaskPack` 严格对齐总览 §5.1 全部冻结字段名与类型，消除跨详设 `extra="forbid"` 冲突；`GateVerdict.waiver_ref` 恒保持 `None`（豁免只挂接在 `StageRuntimeState.active_waiver_ref` 与 `SFLContext.active_waivers`，永不改写历史判定文件）：

```python
class RuleFinding(StrictModel):
    """Structured diagnostic finding returned by a builtin or project_adapted rule."""
    severity: Literal["error", "warn", "info"]
    code: str
    location: str = ""
    message: str
    expected: str | None = None
    actual: str | None = None


class RuleResult(StrictModel):
    """Single rule evaluation output inside GateVerdict.checks[] (Overview §5.1)."""
    rule_id: str
    rule_level: RuleLevel
    rule_origin: RuleOrigin
    script_sha256: Sha256Hex | None = None
    approval_status: ApprovalStatus | None = None
    raw_result: VerdictValue | None = Field(
        default=None,
        description="Original rule output before applying approval efficacy ceiling",
    )
    result: VerdictValue = Field(description="Effective gate result after efficacy ceiling")
    detail: dict[str, Any] = Field(default_factory=dict)
    findings: list[RuleFinding] = Field(default_factory=list)
    metrics: dict[str, float | int | str | bool] = Field(default_factory=dict)
    checked_evidence_hashes: dict[str, Sha256Hex] = Field(default_factory=dict)
    suggested_kb_tags: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    kb_error_code: str | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    executed_at: datetime


class SemanticDecision(StrictModel):
    """Per-rule human semantic decision inside stage.confirm."""
    rule_id: str
    decision: Literal["pass", "fail"]
    comment: str = ""
    rubric_responses: list[dict[str, Any]] = Field(default_factory=list)


class ConfirmationRecord(StrictModel):
    """Normal human semantic review confirmation submitted via stage.confirm."""
    confirmation_id: str
    stage_id: SnakeCaseId
    checkpoint_id: SnakeCaseId
    attempt_id: AttemptId
    signer: HumanSigner
    decisions: list[SemanticDecision] = Field(min_length=1)
    evidence_refs: dict[str, Sha256Hex] = Field(
        description="Map of evidence_id -> live-verified disk sha256 at confirmation time",
    )
    rule_set_version: str
    at: datetime


class GateVerdict(StrictModel):
    """Append-only gate verdict persisted under gates/<stage_id>/<verdict_id>.json (Overview §5.1)."""
    verdict_id: str
    stage_id: SnakeCaseId
    checkpoint_id: SnakeCaseId
    attempt_id: AttemptId
    verdict: VerdictValue
    rule_set_version: str
    checks: list[RuleResult]
    evidence_refs: list[EvidenceRef]
    judge: str = Field(
        pattern=r"^(mcp|human:[A-Za-z0-9._-]+)$",
        description="mcp for stage.check; equals signer (human:<id>) directly for stage.confirm without re-prefixing",
    )
    confirmations: list[ConfirmationRecord] = Field(default_factory=list)
    waiver_ref: str | None = Field(
        default=None,
        description="Always None; historical GateVerdict is immutable and never mutated by stage.waive",
    )
    at: datetime

    @field_validator("waiver_ref")
    @classmethod
    def _ensure_waiver_ref_none(cls, value: str | None) -> None:
        if value is not None:
            raise ValueError("GateVerdict.waiver_ref must remain None; waivers live in StageRuntimeState.active_waiver_ref")
        return None


class Waiver(StrictModel):
    """Immutable human-only exception override persisted under waivers/<waiver_id>.json."""
    waiver_id: str
    run_id: str
    stage_id: SnakeCaseId
    attempt_id: AttemptId | None = Field(
        default=None,
        description="Bound attempt_id for defect/undetermined override; may be None for skip_stage",
    )
    waiver_kind: WaiverKind
    target_stage_id: SnakeCaseId | None = Field(
        default=None,
        description="Target destination stage when waiver_kind=skip_stage",
    )
    verdict_id_overridden: str | None = None
    reason: str = Field(min_length=5)
    signer: HumanSigner
    channel: Literal["cli", "python"]
    evidence_refs: dict[str, Sha256Hex] = Field(default_factory=dict)
    rule_set_version: str | None = None
    expires_on_reenter: bool = True
    at: datetime


class Rollback(StrictModel):
    """Immutable cross-stage rollback audit record persisted under rollbacks/<rollback_id>.json."""
    rollback_id: str
    run_id: str
    from_stage_id: SnakeCaseId
    from_attempt_id: AttemptId | None = None
    to_stage_id: SnakeCaseId
    trigger_verdict_id: str | None = None
    trigger_rule_ids: list[str] = Field(default_factory=list)
    reason: str = Field(min_length=1)
    affected_stages: list[SnakeCaseId]
    invalidated_evidence_ids: list[str] = Field(default_factory=list)
    invalidated_snapshot_ids: list[str] = Field(default_factory=list)
    initiated_by: str
    at: datetime


class AdaptedRuleManifestEntry(StrictModel):
    """Authoritative runtime entry in rules/adapted/manifest.json for one project_adapted script version."""
    rule_id: str = Field(pattern=r"^syn\.adapted\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]{2,48}$")
    stage_id: SnakeCaseId
    scope: RuleScope = RuleScope.STAGE
    step_ids: list[str] = Field(default_factory=list)
    version: int = Field(ge=1)
    script_path: str = Field(description="Normalized path relative to .axq/ root")
    script_sha256: Sha256Hex
    approval_status: ApprovalStatus = ApprovalStatus.DRAFT
    author_actor: str
    rationale: str = Field(min_length=1)
    static_check_report: dict[str, Any] | None = None
    approved_by: HumanSigner | None = None
    approved_at: datetime | None = None
    approval_ref: str | None = None
    revoked_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class RuleApprovalRecord(StrictModel):
    """Append-only human approval or revocation record persisted under rules/approvals/<approval_id>.json."""
    approval_id: str
    run_id: str
    rule_id: str
    stage_id: SnakeCaseId
    version: int = Field(ge=1)
    action: Literal["approve", "revoke"]
    script_path: str
    script_sha256: Sha256Hex
    signer: HumanSigner | Literal["system:tamper_guard"]
    channel: Literal["cli", "python", "system"]
    reason: str = ""
    at: datetime


class RuleSetSnapshot(StrictModel):
    """Authoritative per-stage rule_set_version snapshot persisted under rules/rule_set_snapshot.json."""
    schema_version: Literal["rule-set-snapshot/v1"] = "rule-set-snapshot/v1"
    run_id: str
    builtin_ruleset_version: str
    stage_versions: dict[SnakeCaseId, str] = Field(default_factory=dict)
    stage_rule_digests: dict[SnakeCaseId, list[dict[str, Any]]] = Field(default_factory=dict)
    updated_at: datetime
    revision: int = Field(ge=0)


class KnowledgeRefAdvisory(StrictModel):
    """Advisory KB anchor format shared with 02/04; never influences gate truth."""
    doc_id: str
    anchor: str = Field(description="kebab-case slug without leading '#'")
    title: str
    advisory: Literal[True] = True
    uri: str | None = None
    evidence_level: str | None = None
    match_channel: str | None = None
    corpus_version: str | None = None
    excerpt: str | None = None


class TaskPackStepItem(StrictModel):
    step_id: SnakeCaseId
    title: str
    status: StepStatus
    acceptance_criteria: list[str] = Field(default_factory=list)
    expected_artifacts: list[SnakeCaseId] = Field(default_factory=list)
    guidance: str | None = None


class TaskPack(StrictModel):
    """Shared contract aligned with Overview §5.1: 01 provides coordinates & step status, 04 populates content."""
    run_id: str
    stage_id: SnakeCaseId
    attempt_id: AttemptId
    task_group_id: SnakeCaseId
    goal: str
    shared_constraints: list[str] = Field(default_factory=list)
    steps: list[TaskPackStepItem]
    prompt_snapshot_ref: SnapshotRef
    knowledge_snapshot_ref: SnapshotRef
    rendered_prompt: str
    upstream_evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    knowledge_refs: list[KnowledgeRefAdvisory] = Field(default_factory=list)
    knowledge_match_status: Literal["matched", "partial_match", "no_match"]
    section4_integrity_sha256: Sha256Hex
```

### 2.5 异步作业、审计账本与内部提交/核验模型

```python
class AsyncJobHandle(StrictModel):
    """Immutable launch handle persisted once under jobs/<job_id>/handle.json (never overwritten in place)."""
    job_id: str
    run_id: str
    stage_id: SnakeCaseId
    attempt_id: AttemptId
    step_id: SnakeCaseId
    handler_id: str
    status: JobStatus = JobStatus.CREATED
    runner_kind: Literal["subprocess_detached", "external_adapter"] = "subprocess_detached"
    command_summary: list[str] = Field(default_factory=list)
    workdir: str
    host: str
    pid: int | None = None
    pgid: int | None = None
    process_create_time: float | None = Field(
        default=None,
        description="OS process creation epoch used with pid to prevent PID reuse misidentification",
    )
    meta_dir: str = Field(description="Run-relative path jobs/<job_id>/")
    stdout_ref: str
    stderr_ref: str
    expected_evidence_ids: list[str] = Field(default_factory=list)
    started_at: datetime | None = None


class JobSyncReceipt(StrictModel):
    """Immutable versioned job state transition/sync receipt persisted under jobs/<job_id>/sync_r<rev>.json."""
    job_id: str
    run_id: str
    stage_id: SnakeCaseId
    attempt_id: AttemptId
    step_id: SnakeCaseId
    committed_revision: int = Field(ge=1)
    status: JobStatus
    synced: bool = False
    exit_code: int | None = None
    heartbeat_at: datetime | None = None
    finished_at: datetime | None = None
    signal_sent: str | None = None
    unknown_resolution: Literal["reprobe", "mark_failed"] | None = None
    produced_evidence_refs: list[str] = Field(default_factory=list)
    error_summary: str | None = None
    recorded_at: datetime


class JournalEvent(StrictModel):
    """Single append-only audit line in state/journal.ndjson (seq & prev_event_hash always read from file tail)."""
    seq: int = Field(ge=1)
    event_id: str
    run_id: str
    revision: int = Field(ge=0)
    mutates_state: bool = True
    event_type: str
    actor: str
    channel: ActorChannel
    stage_id: SnakeCaseId | None = None
    attempt_id: AttemptId | None = None
    idempotency_key: str | None = None
    request_digest: Sha256Hex | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    state_patch_summary: dict[str, Any] = Field(default_factory=dict)
    prev_event_hash: Sha256Hex | None = None
    event_hash: Sha256Hex
    at: datetime


class IdempotencyRecord(StrictModel):
    """O(1) replay cache persisted under state/idempotency/<key_hash>.json (rebuildable from journal)."""
    idempotency_key: str
    request_digest: Sha256Hex
    committed_revision: int
    event_id: str
    cached_outcome: "EngineActionResult"
    recorded_at: datetime


class CommitBundle(StrictModel):
    """In-memory write transaction assembled exclusively by SFLFlowEngine for RunStore.commit()."""
    run_id: str
    next_context: SFLContext
    event: JournalEvent
    attempt_to_write: Attempt | None = None
    step_submission_payloads: list[tuple[str, dict[str, Any]]] = Field(
        default_factory=list,
        description="List of (run-relative path, JSON payload) under aNN/steps/",
    )
    inline_artifact_blobs: list[tuple[str, bytes]] = Field(
        default_factory=list,
        description="List of (run-relative path, raw bytes) under aNN/artifacts/",
    )
    verdict_to_write: GateVerdict | None = None
    confirmation_to_write: ConfirmationRecord | None = None
    waiver_to_write: Waiver | None = None
    rollback_to_write: Rollback | None = None
    job_intents_to_write: list[JobIntent] = Field(default_factory=list)
    job_handles_to_write: list[AsyncJobHandle] = Field(default_factory=list)
    job_sync_receipts_to_write: list[JobSyncReceipt] = Field(default_factory=list)
    adapted_manifest_to_write: list[AdaptedRuleManifestEntry] | None = None
    rule_set_snapshot_to_write: RuleSetSnapshot | None = None
    rule_approval_to_write: RuleApprovalRecord | None = None
    snapshot_blobs: list[tuple[SnapshotRef, str]] = Field(
        default_factory=list,
        description="Immutable prompt/knowledge snapshot content written before SSOT swap",
    )
    reconcile_report_to_write: "ReconcileReport | None" = None
    update_root_index: bool = False


class ReconcileFinding(StrictModel):
    finding_code: str
    severity: Literal["error", "warning", "info"]
    category: Literal["journal", "spec_rule", "evidence", "baseline", "job", "snapshot_view"]
    stage_id: SnakeCaseId | None = None
    attempt_id: AttemptId | None = None
    object_id: str | None = None
    message: str
    recommended_action: str | None = None


class ReconcileReport(StrictModel):
    run_id: str
    checked_at: datetime
    checked_revision: int
    resulting_integrity: IntegrityState
    mode: Literal["apply", "check_only"]
    state_mutated: bool = False
    findings: list[ReconcileFinding] = Field(default_factory=list)
    rebuilt_state_md: bool = False
    repaired_from_journal: bool = False


class NextActionHint(StrictModel):
    action: str = Field(description="<resource>.<action> name aligned with Overview §3.2")
    params_hint: dict[str, Any] = Field(default_factory=dict)
    reason: str
    priority: Literal["primary", "alternative", "human_required"] = "primary"


class EngineActionResult(StrictModel):
    """Internal return payload from 01 Engine to 02 Python Service API (wrapped into ServiceResponse)."""
    ok: bool
    domain_code: str
    message: str
    run_id: str
    revision: int
    run_state: RunState
    integrity: IntegrityState
    delivery: DeliveryState
    stage_id: SnakeCaseId | None = None
    stage_state: StageState | None = None
    attempt_id: AttemptId | None = None
    replayed: bool = False
    result: dict[str, Any] = Field(default_factory=dict)
    next_actions: list[NextActionHint] = Field(default_factory=list)
    blocked_by: list[str] = Field(default_factory=list)
    evidence: list[EvidenceRef] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    failed_rule_ids: list[str] = Field(default_factory=list)
    kb_error_codes: list[str] = Field(default_factory=list)
```

> **与 `02_axera-qat-mcp_interface-spec.md` 的边界衔接**：`EngineActionResult` 仅承载引擎业务领域结果、阻断项与规则提示；由 `02` 的 `Python Service API` 将 `domain_code`、`failed_rule_ids`、`kb_error_codes` 映射为统一的 `ServiceResponse` 与 `ErrorDetail`（并调用 `04` 补全 `kb_refs`），从而使 `01` 与 MCP/CLI 传输协议及错误码全表解耦。

## 3. 通用 Stage & Subflow Registry 框架

### 3.1 混合注册机制与三层覆盖加载器

`StageRegistry` 采用**声明式规格 + 命令式处理器绑定**的混合架构：静态拓扑、任务组、预期产物、规则挂载声明与回退目标由 YAML/JSON 声明；内置确定性步骤（`op`/`job`）与内置语法检查规则通过 `handler_id` 在 Python 注册表中解析。

三层覆盖优先级（由低到高，同 `stage_id` 高层覆盖低层）：

| 层级 | 来源标识（`source_layer`） | 默认读取位置 / 入口 | 覆盖与扩展语义 |
| --- | --- | --- | --- |
| Layer 1 | `package_default` | 包内置目录 `axera_qat_mcp/stages/specs/`（由 `03` 维护默认 10 段及 `pipeline.yaml` 顺序） | 提供默认基线流程；不可被运行期修改 |
| Layer 2 | `user_override` | `<workspace>/.axq/specs/` 或配置参数 `override_spec_dirs`（按列表顺序后者覆盖前者） | 允许目标仓库覆盖某段 `StageSpec`（如增挂 `project_adapted` 规则或调整 `task_groups`，但受 Additive-Only 超集约束），或通过 `pipeline_override.yaml` 插入 `custom` 阶段 |
| Layer 3 | `run_registered` | 进程内显式调用 `registry.register_spec(spec, insert_after=...)` 或 `run.init(..., custom_specs=[...])` | 最高优先级，供 Python 调用方或开发者动态注册自定义 `Stage` / `Subflow`；随 `run.init` 冻结进该 run 的 `context/specs_snapshot.json` |

覆盖与运行期权威边界约束：

- **整段原子替换 + Additive-Only 保护**：同 `stage_id` 在更高层级出现时，默认整段替换该 `StageSpec` 并强制重新通过全部静态校验（含针对默认 `core` 阶段的 Additive-Only 超集校验），避免深层字典部分合并产生“旧步骤残留 + 新任务组引用悬空”或静默删减必检内置规则的隐患。
- **自定义阶段插入**：新增 `stage_kind = "custom"` 阶段须显式提供插入锚点（`insert_after: stage_id` 或 `insert_before: stage_id` 或 `position_index`），并在合并后产出唯一的有序列表 `stage_order`。
- **静态规格与运行期适配脚本权威分离**：
  - `context/specs_snapshot.json` 在 `run.init` 时冻结各阶段的**静态拓扑与规则挂载声明**（每段规范化 JSON 的 SHA-256 写入 `SFLContext.stage_specs_pinned[stage_id]`），保障进行中的 run 不受包静默升级干扰；
  - **运行期 `project_adapted` 脚本的路径、`script_sha256` 与 `approval_status` 的唯一权威为 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json`**，绝不以 `run.init` 冻结的 `specs_snapshot.json` 作为适配脚本哈希基准；因此正常执行 `rule.register` / `rule.validate` / `rule.approve` / `rule.revoke` 不会与 `specs_snapshot.json` 发生冲突或被误判为篡改。

### 3.2 加载期静态校验清单

`RegistryValidator` 在规格加载与 `register_spec()` 时执行以下 **9 项确定性检查**，任一失败即抛出结构化 `SpecValidationError` 并中止加载或 `run.init`：

1. **Pydantic v2 Schema 校验**：所有字段名、正则（`snake_case`）、枚举、非空约束均合法，拒绝未知字段（`extra="forbid"`）。
2. **`stage_id` 与 `alias` 唯一性**：同一流水线内 `stage_id` 不得重复；非空 `alias`（如 `S0`–`S9`）也不得冲突。
3. **`subflows` 产物依赖自动推导与 DAG 无环校验**：
   - 遍历本段全部 `StepSpec.outputs` 建立 `evidence_id -> producer_step_id` 索引（同段内同一 `evidence_id` 禁止多个步骤重复宣称生产）；
   - 对每个 `StepSpec.inputs` 中命中本段生产者的 `evidence_id`，**自动将 `producer_step_id` 推导补全进该步骤的有效 `depends_on` 集合**（与显式声明的 `depends_on` 取并集去重，并校验显式引用的 `step_id` 均存在）；
   - 对补全后的完整步骤图执行 Kahn 拓扑排序检验严格无环（DAG），且任意前置依赖在 `subflows` 声明序中必须位于消费者之前（保障 S5 重交 `export_manifest` 等场景下导出、检查与对齐步骤的依赖边完整闭合）。
4. **`task_groups` 划分合法性（四维分离保障）**：
   - 每个 `exec_mode == "agent"` 的步骤必须且只能归属一个 `TaskGroupSpec`；
   - 同一个 `TaskGroupSpec.step_ids` 在 `subflows` 序列中必须是**连续相邻的 `agent` 步骤**，严禁跨越 `exec_mode in {"op", "job"}` 的机械步骤断点（保障“机械步骤天然作为任务组断开点”架构约束）。
5. **`handler_id` 可解析性**：所有 `exec_mode == "op"` 步骤的 `handler_id` 已注册于 `StepHandlerRegistry`；所有 `exec_mode == "job"` 步骤的 `handler_id` 已注册于 `JobAdapterRegistry`；所有 `rule_level == "syntactic"` 且 `rule_origin == "builtin"` 的规则 `handler_id` 已注册于 `RuleHandlerRegistry`；`project_adapted` 规则不要求在静态 `StageSpec` 中预填 `script_rel_path` 或 `script_sha256`（运行期按 `rules/adapted/manifest.json` 解析）。
6. **`checkpoints`、`artifacts` 与 `rules` 引用一致性**：
   - `StageSpec.artifacts[]` 中 `evidence_id` 在段内唯一；`checkpoints[].required_evidence_ids` 引用的每一项必须存在于 `StageSpec.artifacts[]` 中（精确 ID 约束，杜绝可选产物顶替同名 `kind` 必选件）；
   - `checkpoints[].rule_ids` 与 `subflows[].step_rule_ids` 引用的 `rule_id` 必须在 `StageSpec.rules[]` 中存在；`step_rule_ids` 与 `RuleSpec.step_ids` 双向一致且仅限 `scope == "step"` + `rule_level == "syntactic"`。
7. **`on_fail` 回退目标与 `priority` 互斥校验**：每条 `recommended_action == "rollback"` 的 `target_stage_id` 必须在 `stage_order` 中存在，且其索引 `idx(target_stage_id) <= idx(current_stage_id)`（禁止“向前”回退）；运行时对失败规则按 `(priority 升序, 声明序)` 首匹配互斥，确保同 `rule_id` 多症状路由无二义。
8. **Additive-Only 超集保护校验（防整段覆盖削弱内置必检）**：当 Layer 2（`user_override`）或 Layer 3（`run_registered`）覆盖 Layer 1 包内默认 `stage_kind == "core"` 阶段时，校验新 `StageSpec` 中 `{r.rule_id for r in new_spec.rules if r.rule_origin == RuleOrigin.BUILTIN and r.required}` **必须是 Layer 1 包内默认规格对应集合的超集**（严禁删除默认必检内置规则、严禁将其 `required` 降级为 `False`、严禁以同名 `project_adapted` 规则替换 `builtin` 必检规则）。
9. **`external_intake_supported` 一致性校验**：当 `StageSpec.external_intake_supported == True` 时，本段必须至少声明一个 `skip_on_external_intake == True` 的本地机械步骤（通常为 `job`）以及至少一个用于外部产物回传登记的 `agent` 步骤，且被跳过步骤的下游依赖可由该登记步骤产出的产物闭环承接。

### 3.3 `register_spec()` 与 `handler_id` 绑定 API

```python
from typing import Protocol, runtime_checkable


@runtime_checkable
class StepHandlerProtocol(Protocol):
    """Deterministic built-in op handler registered by handler_id."""
    handler_id: str

    def run(
        self,
        *,
        ctx: SFLContext,
        stage_spec: StageSpec,
        step_spec: StepSpec,
        attempt: Attempt,
        attempt_artifacts_dir: str,
    ) -> "OpExecutionOutput":
        """Execute deterministic work and return artifact descriptors (no direct store commit)."""
        ...


@runtime_checkable
class JobAdapterProtocol(Protocol):
    """Detached async job builder registered by handler_id."""
    handler_id: str

    def build_command(
        self,
        *,
        ctx: SFLContext,
        stage_spec: StageSpec,
        step_spec: StepSpec,
        attempt: Attempt,
        job_meta_dir: str,
    ) -> "JobLaunchPlan":
        """Build command, env, workdir, and expected evidence_id paths for detached execution."""
        ...


@runtime_checkable
class RuleHandlerProtocol(Protocol):
    """Built-in syntactic rule evaluator registered by handler_id (implemented in 05)."""
    handler_id: str

    def evaluate(
        self,
        *,
        ctx: SFLContext,
        rule_spec: RuleSpec,
        attempt: Attempt,
        evidence_map: dict[str, EvidenceRef],
        workspace_root: str,
    ) -> RuleResult:
        """Pure deterministic evaluation returning RuleResult without writing SSOT."""
        ...


@runtime_checkable
class PromptAssemblerProtocol(Protocol):
    """Advisory prompt & knowledge route snapshot producer implemented by 04 (never alters gate truth)."""

    def compute_deps_fingerprint(
        self,
        *,
        ctx: SFLContext,
        stage_spec: StageSpec,
        task_group_id: str,
        rule_set_snapshot: RuleSetSnapshot,
        upstream_evidence_refs: list[EvidenceRef],
    ) -> Sha256Hex:
        """Single 6-dimension canonical deps_fingerprint owned by 04 (includes template_sha256 & baseline_files_sha256; excludes bare git HEAD and user_notes)."""
        ...

    def build_stage_snapshots(
        self,
        *,
        ctx: SFLContext,
        stage_spec: StageSpec,
        attempt_id: AttemptId,
        rule_set_snapshot: RuleSetSnapshot,
        upstream_evidence_refs: list[EvidenceRef],
    ) -> list[tuple[SnapshotRef, str]]:
        """Generate immutable prompt and knowledge-route snapshot payloads (returned to Engine to commit)."""
        ...

    def assemble_task_pack(
        self,
        *,
        ctx: SFLContext,
        stage_spec: StageSpec,
        attempt: Attempt,
        task_group_id: SnakeCaseId,
    ) -> TaskPack:
        """Read-only TaskPack assembly from fresh frozen snapshots and current step status."""
        ...


class StageRegistry:
    """Hybrid declarative + imperative registry framework."""

    def load_layers(
        self,
        *,
        package_spec_dir: str,
        override_spec_dirs: list[str] | None = None,
    ) -> None: ...

    def register_spec(
        self,
        spec: StageSpec,
        *,
        insert_after: SnakeCaseId | None = None,
        insert_before: SnakeCaseId | None = None,
        allow_override: bool = True,
    ) -> PinnedStageSpec: ...

    def derive_step_dependencies(self, spec: StageSpec) -> StageSpec: ...
    def validate_additive_only(self, default_spec: StageSpec, override_spec: StageSpec) -> None: ...

    def register_step_handler(self, handler: StepHandlerProtocol) -> None: ...
    def register_job_adapter(self, adapter: JobAdapterProtocol) -> None: ...
    def register_rule_handler(self, handler: RuleHandlerProtocol) -> None: ...

    def validate_all(self) -> None: ...
    def get_stage(self, stage_id: SnakeCaseId) -> StageSpec: ...
    def get_stage_order(self) -> list[SnakeCaseId]: ...
    def resolve_step_handler(self, handler_id: str) -> StepHandlerProtocol: ...
    def resolve_job_adapter(self, handler_id: str) -> JobAdapterProtocol: ...
    def resolve_rule_handler(self, handler_id: str) -> RuleHandlerProtocol: ...
    def freeze_snapshot(self) -> tuple[dict[SnakeCaseId, StageSpec], dict[SnakeCaseId, PinnedStageSpec]]: ...
```

## 4. SFL Flow Engine：阶段五步闭环与合法状态迁移

### 4.1 阶段五步闭环与 `Attempt (aNN)` 唯一开启原则

单个阶段固定沿 **`enter` → `execute` → `check` → `verdict` → `route`** 五步闭环演进，同时支持同尝试内原地刷新过期快照（`stage.refresh`）、已结案阶段在规则升级后的原地只读复验（`stage.check`）、`external_intake` 跳过本地作业步以及 `completed + core_delivered` 下激活未执行外部段：

```mermaid
flowchart LR
    subgraph FiveStep["Stage 5-Step Loop (Controlled by SFL Flow Engine)"]
        E["1. enter (stage.enter: local or external_intake)"]
        X["2. execute (stage.next / stage.refresh / submit_step / job.sync)"]
        C["3. check (stage.check / stage.confirm / rule.*)"]
        V["4. verdict (Atomic Commit GateVerdict)"]
        R["5. route (stage.update: advance / retry / rollback / finalize_core or CLI stage.waive)"]
        E -->|"sole opener: aNN + snapshots + leading op"| X
        X -->|"all required subflows done"| C
        C -->|"same-call atomic commit"| V
        V -->|"pass or valid waiver"| R
        V -->|"undetermined: add evidence, rule.approve or confirm"| C
        V -->|"fail: priority on_fail retry or rollback"| R
        R -->|"retry / rollback sets pending_reenter (no aNN)"| E
        R -->|"advance moves cursor to next stage"| NextStage["Next Stage (not_started or external_pending)"]
        R -->|"finalize_core caps core_delivered"| CoreDone["Completed (core_delivered; external enterable later)"]
    end

    subgraph AttemptLife["Attempt (aNN) Logical Lifecycle (Append-Only Disk)"]
        AOpen["open (created ONLY by stage.enter)"]
        AComp["completed (closed on advance; read-only in-place re-check allowed if verdict stale)"]
        AFail["failed (closed on retry/rollback after fail)"]
        ASup["superseded (projected via journal + pointer)"]
        AOpen -->|"stage.update(advance)"| AComp
        AOpen -->|"stage.update(retry or rollback)"| AFail
        AComp -->|"later rollback or re-enter aNN+1"| ASup
        AFail -->|"next stage.enter opens aNN+1"| ASup
    end
```

`stage.enter(stage_id, execution_mode="local", strict=False, expected_revision=..., idempotency_key=...)` 的完整前置与执行步骤：

1. **完整性、修复重入与并发闸门**：
   - 校验当前无阻塞态 `active_jobs` 与未核定 `pending_job_intents`；校验目标阶段无 `AttemptStatus.OPEN` 的未结案尝试（若已打开则拒绝重复 `enter`，提示调用 `stage.next`、`stage.refresh` 或 `stage.check`）。
   - **`dirty` 死锁防线**：若 `integrity == clean`，正常放行；若 `integrity == dirty`，**硬拒绝一切跨段推进/入段**，但**允许对处于 `StageState.PENDING_REENTER` 的受影响阶段执行定向修复重入 `stage.enter`**（打开 `aNN+1` 用于重新生成受损或缺失证据）。修复重入期间 **`SFLContext.integrity` 保持 `dirty`**（关闭旧 `aNN` 绝不自动洗白 `dirty`），待合法重写证据 + `stage.check` + `run.reconcile(mode="apply")` 确认零 `error` 后才恢复 `clean`。
2. **顺序、上游 Gate 与实时证据哈希核验**：
   - 若 `stage_id == stage_order[0]` 且 `run_state == init`，允许直接进入并将 `run_state` 置 `active`；
   - **`completed + core_delivered` 补跑外部段**：若 `run_state == completed` 且 `delivery == core_delivered`，且目标阶段 `stage_kind == "external"`、处于 `not_started | external_pending | pending_reenter | stale` 且全部上游 `core` 段干净有效，允许直接 `stage.enter` 将 `run_state` 从 `completed` 重新激活为 `active`；
   - 若为跨段顺序进入 `stage_order[k]`（`k > 0`），除核验前序阶段 `stage_order[k-1]` 已处于 `passed`（且 `active_verdict_stale == False`）或存在有效未过期 `Waiver` 外，**必须对前序阶段生效 `GateVerdict.evidence_refs` 实时复算磁盘 SHA-256**；若发现任一磁盘文件缺失或哈希失配，立即触发防篡改升级——置 `SFLContext.integrity = dirty`、标受影响证据与判定失效、落盘 `integrity.tamper_detected`（`rev+1`）并阻断返回 `STATE_DIRTY_REQUIRES_RECONCILE`；
   - 若上游未通过且无有效 `Waiver`，无论 `strict=False` 还是 `strict=True` 均返回 `ok=false`（`STATE_UPSTREAM_NOT_PASSED` 或 `GATE_STRICT_BLOCKED`），**不修改 `run_state`、不递增 `revision`**（`strict=True` 时可从日志尾部追加纯审计事件 `gate.strict_blocked(mutates_state=False)`）；
   - 若为跳段进入 `stage_order[m]`（`m > current_idx + 1`），必须存在覆盖中间跳过段的 Human-only `Waiver(waiver_kind="skip_stage", target_stage_id=stage_id)`。
3. **`execution_mode` 初始化（`local` vs `external_intake`）**：
   - 若 `execution_mode == "external_intake"`：校验 `stage_spec.external_intake_supported == True`（否则拒并返回 `STATE_INVALID_TRANSITION`）；将本段中所有 `skip_on_external_intake == True` 的本地步骤（如 `S8` 本地编译 `job`）直接初始化为 `StepStatus.SKIPPED_EXTERNAL`，免除本机外部工具链缺失拦截，从而在调度循环中直接解锁后续外部产物 `agent` 登记步骤并接入同一套 `stage.check` 校验链；
   - 若 `execution_mode == "local"` 且该 `external` 段所需本地工具链（`requires_external_tools`）不可用，拒绝入段返回 `ok=false`（`STATE_EXTERNAL_STAGE_UNAVAILABLE`，不改 `rev`），并在 `next_actions` 中提示改用 `execution_mode="external_intake"`（若支持）、Human `stage.waive(skip_stage)` 或 `stage.update(finalize_core)`。
4. **唯一开启新 `aNN` 与快照预取**：递增 `attempt_counter`（`a01`, `a02`, ...），将同阶段旧尝试的逻辑状态在 `StageRuntimeState.attempt_statuses` 投影为 `superseded`（不修改旧 `aNN/` 冻结文件）；使绑定旧 `aNN` 的 `expires_on_reenter=True` 豁免失效；依据 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json` 绑定当前 `rule_set_version`；调用 `04` 的 `PromptAssemblerProtocol.build_stage_snapshots()`（内部采用唯一 6 维 `compute_deps_fingerprint()`）生成不可变 `prompt` 与 `knowledge_route` 快照。
5. **驱动前导机械步骤**：调用 `drive_to_next_block()` 自动连跑位于 `subflows` 开头的一段连续 `op` 或两阶段启动首个未跳过 `job`，停在首个阻塞点后一次性组装 `CommitBundle` 原子提交（`revision + 1`）。

### 4.2 完整合法状态迁移表（全量 23 工具对齐总览 §3.2）

| 动作（`<resource>.<action>`） | 读写属性 | 合法前置条件 | 状态与指针变更 | `revision` | 新开 `aNN` | 典型非法迁移拒绝条件（常规拒绝均不改状态与 `rev`） |
| --- | --- | --- | --- | --- | --- | --- |
| `run.init` | 写 | 目标 `run_id` 工作区不存在（或为空目录）；`Registry.validate_all()`（含 DAG 推导与 Additive-Only 超集校验）通过 | 创建 `.axq/runs/<run_id>/`、`SFLContext(run_state=init, integrity=clean, delivery=in_progress, revision=1)`、冻结 `specs_snapshot.json` 与 `baseline.json`，初始化 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json` | `0 -> 1` | 否 | 已有非空 run 目录；基线缺必填约束；规格或 Additive-Only 校验失败 |
| `run.status` / `run.export` / `env.doctor` / `rule.list` / `kb.search` | **严格只读** | `run_id` 存在（`env.doctor`/`kb.search` 可无 run） | 无任何状态变更 | **绝不变** | 否 | run 目录不存在或 `SFLContext.json` 损坏 |
| `run.resume` | 受控写/核验 | `run_id` 存在；非 `dry_run` 时**必填 `expected_revision`** | 执行 `run.reconcile(mode="apply")`；更新 `.axq/index.json` 当前 run 指针并返回续跑建议 | **仅当实际产生状态变更时 `+1`** | 否 | `SFLContext.json` 与 `journal.ndjson` 均不可恢复损坏；`expected_revision` 失配 |
| `run.reconcile` | 受控写（`apply`）/ 只读（`check_only`） | `run_id` 存在；`mode="apply"`（非 `dry_run`）**必填 `expected_revision`** | 执行六维核验（含未提交 `pending_job_intents` 接管）；`apply` 模式下仅在有实际偏差修正/状态翻转时回写 `integrity`、`freshness`、`JobStatus` 并落盘 `run.reconciled`；自动无损重建 `STATE.md` | **仅 `apply` 且实际产生状态变更时 `+1`**；零变更或 `check_only` 不变 | 否 | 锁超时；目录不可读；非 `dry_run` 缺 `expected_revision` 或冲突 |
| `stage.enter` | 写（驱动） | `run_state in {init, active, blocked}`，或 `run_state == completed` 且 `delivery == core_delivered` 激活未执行 `external` 段；`integrity == clean`（或 `dirty` 下仅允许处于 `pending_reenter` 的受影响阶段修复重入）；目标阶段无 `open` 尝试；无未核定 `pending_job_intents`；上游门禁/豁免及磁盘证据实时哈希核验通过 | 唯一创建并打开 `aNN(open, execution_mode)`；旧尝试投影标 `superseded`；若 `external_intake` 则本地 `job` 步标 `skipped_external`；调用 `04` 冻结新快照；驱动前导 `op`/`job` 至阻塞点；`run_state -> active`（修复重入期间保持 `dirty`） | `+1` | **是（唯一开启点）** | `dirty` 试图跨段推进；当前段已有 `open` 尝试；上游证据实时哈希失配（触发防篡改置 `dirty`）；`strict=True` 拦截（`ok=false`，不改状态与 `rev`）；`external_intake` 不支持或本地工具缺失 |
| `stage.next` | **严格只读** | `run_id` 存在且 `stage_id` 合法 | 无任何状态变更；若停在 `agent` 任务组且快照 `fresh`，返回 `TaskPack`；若处于 `awaiting_job` / `awaiting_check` / `awaiting_confirm` / `completed`，**返回 `ok=true` 与结构化状态提示及 `next_actions`**；若当前任务组快照为 `stale`（实时 6 维指纹失配或已标 `stale`），拒返过期包并返回 `STATE_SNAPSHOT_STALE` 引导 `stage.refresh` | **绝不变** | 否 | `run_id` / `stage_id` 无效；当前任务组快照 `stale`（`STATE_SNAPSHOT_STALE`，不返回过期 `TaskPack`） |
| `stage.refresh` | 写 | 目标阶段存在 `open` 尝试；无阻塞运行中 `job`；携带 `expected_revision` | 调用 `04` `PromptAssemblerProtocol.build_stage_snapshots()`（唯一 6 维 `compute_deps_fingerprint()`）在当前 `open` attempt 原地生成新 `fresh` 快照，旧快照标 `stale`；**不新开 `aNN`、不影响已完成步骤与已有证据** | `+1`（有新快照写入时；均已 `fresh` 时幂等不变） | **否（沿用 `aNN`）** | 无 `open` 尝试；`expected_revision` 冲突 |
| `stage.submit_step`（全通过） | 写（驱动） | 存在 `open` 尝试；`step_id` 为当前可执行的 `agent` 步骤（若已接纳须显式传 `replace_accepted=True`）；文件存在且 `sha256` 匹配；全部必检 `builtin` + `approved` 单步规则 `pass` | 写入证据（`verified`），步骤标 `completed`；若 `replace_accepted=True` 标旧证据 `superseded` 并执行段内及条件跨段 `stale` 传播；驱动后续 `op`/`job` 至下一阻塞点（进入新任务组时同事务装配新快照） | `+1` | 否（沿用 `aNN`） | 已接纳步骤未传 `replace_accepted=True`（返回 `STATE_REPLACE_ACCEPTED_REQUIRED`）；磁盘文件缺失或 `sha256` 失配；前置 `depends_on` 未满足 |
| `stage.submit_step`（未锁盘必检脚本暂存接纳） | 写（驱动） | 同上；全部 `builtin` 与 `approved` 单步必检规则 `pass`，无任何必检 `fail`，但存在必检 `validated`（未锁盘）适配脚本返回 `raw_result=pass` | 对未锁盘脚本施加效力封顶（`result=undetermined`），**暂存接纳（`ok=true`）**：证据记 `freshness=staged`，步骤记 **`completed_staged`**（允许继续后续步骤与 `drive_to_next_block()`），附 `warnings` 引导 Human 执行 `rule.approve` | `+1` | 否（沿用 `aNN`） | 同上（已审批脚本哈希篡改除外：篡改直接阻断并置 `dirty` + 吊销） |
| `stage.submit_step`（语法拒收） | 纯审计追加 | 同上，但任一必检单步语法规则返回 `fail`（含 `validated` 脚本 `raw_result=fail`），或 `draft`/`revoked` 阻断 | 不写入正式证据、不推进步骤、不传播 `stale`；持锁从 `journal.ndjson` 尾部读取 `seq` 与前驱哈希追加 `step.rejected(mutates_state=False)` 并返回 `failed_rule_ids` 与 `kb_error_codes` | **不变** | 否（沿用 `aNN`） | —（结构化拒收，不修改 `SFLContext` 与 `revision`） |
| `job.status` | **严格只读** | `job_id` 存在 | 无任何状态变更；只读探测最新 `sync_r<rev>.json`、`exit.json`、`heartbeat.json` 与 OS `(pid, process_create_time)`，返回 `live_status` 与 `needs_sync` | **绝不变** | 否 | `job_id` 不存在 |
| `job.sync` | 写（驱动） | `job_id` 存在且尚未终态入账；携带 `expected_revision` | 若 `live_status in {running, cancelling}`，**拒并返回 `ok=false` + `JOB_STILL_RUNNING`（`rev` 不变）**；若 `unknown`，按 `unknown_resolution: reprobe \| mark_failed` 处置；终态写入不可变版本化回执 **`jobs/<job_id>/sync_r<next_rev>.json`**（不覆盖 `handle.json`）；若 `succeeded` 复算产物哈希并跑单步语法检查（支持 `completed`/`completed_staged`），随后继续 `drive_to_next_block()` | `+1`（终态入账时）；遇 `running`/`cancelling` 或未决 `unknown` 不变 | 否（沿用 `aNN`） | 作业仍在 `running`/`cancelling`（`JOB_STILL_RUNNING`）；`unknown` 未提供有效 `unknown_resolution`（`JOB_STATUS_UNKNOWN`）；已入账且未带原幂等键（`JOB_ALREADY_SYNCED`） |
| `job.cancel` | 写 | `job_id` 存在且处于 `created \| running \| cancelling \| unknown`（未终态入账）；携带 `expected_revision` | 向进程组 `-pgid` 发 `SIGTERM` 并等待 5s 窗口（`force=True` 可升级 `SIGKILL`）：**仅当确认进程组已退出**才写 `sync_r<next_rev>.json(status=cancelled, synced=True)` 并释放 `awaiting_job`；若 `force=False` 超时后进程仍存活，写 `sync_r<next_rev>.json(status=cancelling, synced=False)`，**阶段保持阻塞 `awaiting_job` 且禁止 `retry`/重启** | `+1` | 否 | 作业已终态（`JOB_ALREADY_TERMINAL`） |
| `stage.check` | 写 | ① 当前段存在 `open` 尝试且**全部必选步骤已完成**（`completed \| completed_staged \| skipped_external`）；**或** ② 历史段处于 `completed` 且 `active_verdict_stale == True` 且 `integrity == clean`（原地只读复验）；无活跃运行/取消中 `job` | 核验 `required_evidence_ids` 精确存在性、`kind` 与实时磁盘哈希；覆盖**全部 `step` + `stage` 语法规则**（按 `(rule_id, evidence_sha256, rule_effective_hash)` 缓存，版本变化必重跑）+ 按 `confirmation_policy` 求值语义规则；已审批脚本磁盘哈希漂移**当次事务直接落盘 `fail` + `integrity=dirty` + 自动 `revoked` + `GATE_SCRIPT_HASH_MISMATCH`**；按非短路 `fail > undetermined > pass` 落盘新 `GateVerdict` 并**复位 `active_verdict_stale = False`**、清 `stale_reasons`（若原为 `staged` 且已锁盘通过则升 `verified`/`completed`） | `+1` | 否（历史结案目录保持只读冻结） | 必选步骤未完成直接拒（`STATE_REQUIRED_STEPS_INCOMPLETE`，**不产 verdict、`rev` 不变**）；尚有运行/取消中 `job`；历史段未 `stale` 或 `integrity == dirty` |
| `stage.confirm` | 写 | 存在 `open` 尝试及最新 `GateVerdict`；`signer` 匹配 `^human:[A-Za-z0-9._-]+$`；`rule_set_version` **同时等于当前生效版本与 `latest_verdict.rule_set_version`**；事务内**实时复算所依赖证据的磁盘 SHA-256** 均一致 | 落盘 `ConfirmationRecord`；按新确认集合重算并追加新 `GateVerdict(judge=signer)`（严禁再拼 `"human:"` 前缀），复位 `active_verdict_stale = False`；全过则 `stage_state -> passed` | `+1` | 否 | 审批升级后未重跑 `stage.check`（引导先重跑 `stage.check`）；实时磁盘哈希失配；尝试确认纯语法规则；`signer` 格式非法 |
| `stage.waive` | 写（Human-only） | `channel != "mcp"`（允许 `cli` 与带合法 `human:<id>` 的 `python`）；`integrity == clean`；`reason` 非空；绑定 `evidence_refs` 实时哈希一致且 **`freshness != stale`**（`skip_stage` 无 `open` 尝试时校验 `env_probe_ref` 或 `context/baseline.json` 哈希） | 追加不可变 `Waiver` 并挂接 `StageRuntimeState.active_waiver_ref` 与 `SFLContext.active_waivers`；**历史 `GateVerdict` 文件永不改写（`GateVerdict.waiver_ref` 保持 `None`）** | `+1` | 否 | `channel == "mcp"` 一律 `forbidden`；`signer` 格式非法；`integrity == dirty`（篡改禁止豁免）；证据缺失/哈希不符或 `stale` |
| `stage.update(advance)` | 写 | `integrity == clean`；满足 `GateVerdict`/`Waiver` 与 `--strict` 矩阵（**stale 快照不阻断已通过 `stage.check` 的 `advance`**）；放行前**实时复算本段 `GateVerdict.evidence_refs` 磁盘哈希**全部一致 | 结案当前 `aNN -> completed`；更新 `stage_state`（`passed`/`waived`）；移动 `current_stage_id` 至下一段（若下一段为未就绪 `external` 段则初始化为 `external_pending`；若已至末段则置 `run_state = completed` 并重算 `delivery`） | `+1` | **否**（下一段待 `stage.enter`） | `integrity == dirty`；`strict=True` 或缺豁免拦截（**返回 `ok=false`，不改 `run_state` 与 `rev`**）；放行前实时复算磁盘哈希失配（触发防篡改升级置 `dirty` 并阻断） |
| `stage.update(finalize_core)` | 写 | `integrity == clean`；全部 `stage_kind == "core"` 阶段已达 `passed` 或有效 `waived` 且 `active_verdict_stale == False`；无活跃 `job` | 将全部未执行（`not_started`）的 `external` 阶段标记为 **`StageState.EXTERNAL_PENDING`**；置 `run_state = completed`、`delivery = core_delivered`；追加 `run.core_finalized`（后续仍允许直接对 `external` 段调用 `stage.enter` 激活推进至 `e2e_verified`） | `+1` | 否 | 存在未完成的 `core` 阶段；`integrity == dirty`；存在活跃未入账 `job` |
| `stage.update(retry)` | 写 | 当前阶段存在尝试记录且无 `running`/`cancelling` 作业（`dirty` 下允许对受影响段执行） | 结案当前 `aNN -> failed`（若原为 `open`），标记旧尝试逻辑失效，阶段置 `pending_reenter`（`active_attempt_id = None`），触发整段级下游 `stale` 传播 | `+1` | **否**（下次 `stage.enter` 开启 `aNN+1`） | 存在 `running` 或 `cancelling` 作业（`CONFLICT_ACTIVE_JOB_RUNNING`） |
| `stage.update(rollback)` | 写 | `target_stage_id` 合法且 `idx(target) <= idx(current)`；无 `running`/`cancelling` 作业 | 落盘 `Rollback` 记录；结案当前 `open` 尝试；`[target, current]` 及之后已执行段证据/判定/快照统标 `stale`；`current_stage_id -> target` 且 `target` 置 `pending_reenter` | `+1` | **否**（回到 `target` 后由 `stage.enter` 开启 `aNN+1`） | `target_stage_id` 不存在或晚于当前阶段；存在 `running`/`cancelling` 作业 |
| `rule.register` | 写 | 脚本位于受控路径且无路径穿越；`rule_id` 符合 `syn.adapted.<stage_id>.*`；未覆盖既有版本号；不违反 Additive-Only；携带 `expected_revision` | 计算磁盘 `script_sha256`；写入 `rules/adapted/manifest.json`（`approval_status=draft`）；追加 `rule.registered` | `+1` | 否 | 路径越界；版本号已存在；试图覆写 `builtin` 必检规则 |
| `rule.validate` | 写 | 目标 `(rule_id, version)` 处于 `draft`；磁盘 `sha256` 与 `manifest.json` 一致；通过 `05` AST 静态安全检查与样例干跑自检；携带 `expected_revision` | 更新 `manifest.json` 为 `approval_status=validated` 并记录 `static_check_report`；重算并更新 `rules/rule_set_snapshot.json` 与阶段 `current_rule_set_version`；追加 `rule.validated` | `+1` | 否 | 脚本状态非 `draft`；磁盘哈希变更；AST 安全违规或干跑协议不合规 |
| `rule.approve` | 写（Human-only） | `channel != "mcp"`（允许 `cli` 与带合法 `human:<id>` 的 `python`）；目标 `(rule_id, version)` 处于 `validated`；实时磁盘 `sha256` 与 `manifest.json` 及入参钉选一致；携带 `expected_revision` | 追加 `rules/approvals/<approval_id>.json`；置脚本只读（`0444`）；更新 `manifest.json` 为 `approved`（旧 `approved` 版本标 `superseded`）；重算 `rule_set_version` 写入 `rules/rule_set_snapshot.json`；触发 `rule_set_changed` 传播（**仅标 verdict 与快照 `stale`，不标未变物理证据**）；追加 `rule.approved` | `+1` | 否 | `channel == "mcp"` 一律 `forbidden`；`signer` 非法；非 `validated` 状态；实时哈希漂移 |
| `rule.revoke` | 写（Human-only） | `channel != "mcp"`（允许 `cli` 与带合法 `human:<id>` 的 `python`）；目标处于 `draft \| validated \| approved`；`reason` 非空；携带 `expected_revision` | 追加吊销记录 `rules/approvals/<approval_id>.json`；更新 `manifest.json` 为 `revoked`；重算 `rule_set_version` 写入 `rules/rule_set_snapshot.json`；若涉及生效规则集则触发 `rule_set_changed` 传播；追加 `rule.revoked` | `+1` | 否 | `channel == "mcp"` 一律 `forbidden`；`signer` 非法；目标已为终态或理由为空 |

### 4.3 三维运行状态联动规则（`run_state` × `integrity` × `delivery`）

`SFLContext` 的三个顶层状态维度正交维护，避免把“流程跑完”和“板端验收通过”或“磁盘一致性受损”混为一谈：

1. **`delivery` 交付范围封顶判定**：
   - `in_progress`：存在任一 `stage_kind == "core"` 阶段尚未处于 `passed` 或有效 `waived`（且 `active_verdict_stale == False`）。
   - `core_delivered`：全部 `core` 阶段已达到 `passed` 或有效 `waived`，但满足以下任一条件：① 至少一个 `external` 阶段处于 `not_started` / `external_pending` / 未通过；② 存在 `skip_stage` 豁免跳过了 `external` 阶段；③ 存在 `advance_with_defect` 豁免尚未通过重跑消除。**当所有 `core` 段完成且经 `stage.update(finalize_core)` 封顶或未执行 `external` 段时，`run_state` 可进入 `completed`，但 `delivery` 严格封顶为 `core_delivered`，严禁标记 `e2e_verified`；后续环境就绪时仍可直接对未执行的 `external` 段调用 `stage.enter` 重新激活推进至 `e2e_verified`。**
   - `e2e_verified`：全部 `core` 与全部已注册 `external` 阶段均以真实 `GateVerdict(verdict="pass")` 完成（无 `active_verdict_stale`、无未消除的缺陷/跳段豁免），且 `integrity == clean`。
2. **`integrity` 完整性拦截与 `dirty` 死锁修复规则**：
   - `clean`：所有状态与磁盘核验一致，允许全集操作。
   - `dirty`：由 `run.reconcile` 检出 `error`、或 `stage.check` 检出已审批脚本篡改、或 `stage.update(advance)` / 跨段 `stage.enter` 放行前实时复算上游证据哈希失配时写入。处于 `dirty` 时：
     - **硬拒绝**：`stage.update(advance)`、跨段 `stage.enter`、`stage.waive`、`stage.update(finalize_core)`；
     - **允许修复闭环**：只读查询、`run.reconcile`、`stage.update(retry)` / `stage.update(rollback)`、**以及对处于 `StageState.PENDING_REENTER` 的受影响阶段执行定向修复重入 `stage.enter`**（打开 `aNN+1` 重新生产缺失或受损证据）；
     - **防洗白不变量**：修复重入期间关闭旧 `aNN` **绝不自动将 `integrity` 翻回 `clean`**，整个修复重入、单步提交与重验期间 `integrity` 保持 `dirty`；仅当受影响阶段通过合法重写证据 + `stage.check` 产出新有效判定 + `run.reconcile(mode="apply")` 确认全部 `severity == "error"` 项清零（含篡改脚本已处置或重新审批）后，`integrity` 才恢复 `clean`。
3. **`run_state` 生命周期联动**：
   - `init` → `active`：首次 `stage.enter` 成功；
   - `active` → `blocked`：出现持久性运行阻断（如 `integrity == dirty` 且当前无自动路径、作业陷入未决 `unknown`）；**注意：`strict=True` 门禁拦截返回 `ok=false` 且绝不将 `run_state` 改为 `blocked`，也不递增 `revision`**；
   - `blocked` → `active`：对应持久化 `blocked_by` 项消除（`job.sync(unknown_resolution="mark_failed")`、`run.reconcile` 恢复 `clean` 或定向修复重入）；
   - `active` → `completed`：最后一个阶段 `advance` 完成（重算 `delivery` 为 `core_delivered` 或 `e2e_verified`），或全部 `core` 段完成后执行 `stage.update(finalize_core)`（置 `delivery = core_delivered` 并将未执行外部段标为 `StageState.EXTERNAL_PENDING`）；
   - `completed`（`core_delivered`）→ `active`：直接对未执行的 `external` 段（`not_started` / `external_pending`）调用 `stage.enter`（支持 `local` 或 `external_intake`）激活后续外部验证，全部通过后再次 `completed` 并升级至 `e2e_verified`。

### 4.4 `--strict` 请求级纯拒绝拦截、`stage.confirm`、`stage.waive` 与规则治理语义

`strict` 为请求级布尔参数（默认 `False`，只读接口允许透传但仅回显不拦截），由 `02` 解析透传，由 `SFL Flow Engine` 在 `stage.update(advance)` 与跨段 `stage.enter` 两处统一执行裁决。**所有返回 `ok=false` 的常规拒绝（含 `strict=True` 拦截）严格不修改 `SFLContext.run_state`、不递增 `revision`**（仅放行前实时复算磁盘哈希发现事后篡改时，作为防篡改自卫例外写入 `integrity=dirty` 并阻断）。

#### 裁决真值表（`GateVerdict` × `Waiver` × `strict`）

| 当前 `GateVerdict`（`active_verdict_stale == False`） | `Waiver` 状态 | 默认模式（`strict=False`） | 严格模式（`strict=True`） | `SFLContext` 与落盘副作用 |
| --- | --- | --- | --- | --- |
| `pass`（`integrity=clean`、`active_verdict_stale=False`、实时证据哈希一致；**即使 `SnapshotRef` 为 `stale` 也不阻断**） | 无需 | **允许** `advance` / 下一段 `enter` | **允许** `advance` / 下一段 `enter` | 正常推进，`rev+1`（放行前实时复算 `verdict.evidence_refs` 哈希；若失配则置 `dirty` 阻断） |
| `pass`（但 `active_verdict_stale == True` 或证据已 `stale`） | 无需 | **拒绝** `advance`（`ok=false`，提示重跑 `stage.check`） | **拒绝** `advance`（`ok=false`，`GATE_STRICT_BLOCKED`） | **不改 `run_state`，`rev` 不变**（可记 `mutates_state=False` 审计） |
| `undetermined`（缺证、含未锁盘必检脚本或待人审） | 无 | **拒绝** `advance`（`ok=false`，`GATE_WAIVER_REQUIRED`，推荐补证、`rule.approve`+重验、`stage.confirm` 或 Human `stage.waive`） | **拒绝** `advance`（`ok=false`，`GATE_STRICT_BLOCKED`） | **不改 `run_state`，`rev` 不变**（`strict=True` 可从日志尾部追加 `gate.strict_blocked(mutates_state=False)`） |
| `undetermined` | 有效 Human `Waiver`（匹配 `attempt_id`、`freshness != stale` 且实时哈希一致） | **允许** `advance`，附 `warnings` 标注豁免放行，原 `GateVerdict` 保持 `undetermined` 且 `waiver_ref=None` | **允许** `advance`（`integrity=clean` 且豁免未过期），在 `journal` 标记 `waived_under_strict=True` | 原 `GateVerdict` 永不改写；阶段标 `waived`；`rev+1` |
| `fail`（常规业务规则失败） | 无 | **拒绝** `advance`（`ok=false`，`GATE_WAIVER_REQUIRED`，按 `on_fail` 优先级首匹配推荐 `retry`/`rollback` 或 Human `stage.waive`） | **拒绝** `advance`（`ok=false`，`GATE_STRICT_BLOCKED`） | **不改 `run_state`，`rev` 不变**（可记 `gate.strict_blocked(mutates_state=False)`） |
| `fail`（已审批脚本哈希篡改，已置 `integrity=dirty`） | 禁止豁免 | **硬拒绝** `advance` 与 `stage.waive`（`STATE_DIRTY_REQUIRES_RECONCILE`） | **硬拒绝** `advance` 与 `stage.waive`（`STATE_DIRTY_REQUIRES_RECONCILE`） | 篡改已触发 `dirty` + 自动 `revoked`，必须修复并 `reconcile` |
| `fail`（常规业务规则失败） | 有效 Human `Waiver`（`advance_with_defect`） | **允许** `advance`，附 `warnings`，阶段标 `waived`，`delivery` 封顶不得达 `e2e_verified` | **允许** `advance`（`integrity=clean` 且豁免未过期），标记 `waived_under_strict=True` | 原 `GateVerdict` 保持 `fail` 且 `waiver_ref=None`；`rev+1` |
| `fail` / `undetermined` | 过期 `Waiver`（证据/规则版本已变或已重入 `aNN+1`） | **拒绝** `advance`（`ok=false`，提示豁免过期） | **拒绝** `advance`（`ok=false`，`GATE_STRICT_BLOCKED`） | **不改 `run_state`，`rev` 不变** |

#### 通道授权、放行实时复算、`stage.confirm` 与 `stage.waive` 核心实现

```python
import re

HUMAN_SIGNER_RE = re.compile(r"^human:[A-Za-z0-9._-]+$")


def assert_human_governance_channel(channel: ActorChannel, signer: str, action: str) -> None:
    """Enforce Human-only authorization for stage.waive, rule.approve, and rule.revoke.

    Blocks mcp unconditionally; allows cli and trusted in-process python with valid human:<id> signer.
    """
    if channel == ActorChannel.MCP:
        raise EngineDomainError("AUTH_WAIVE_CHANNEL_FORBIDDEN", f"{action} is forbidden on mcp channel")
    if channel not in (ActorChannel.CLI, ActorChannel.PYTHON):
        raise EngineDomainError("AUTH_WAIVE_CHANNEL_FORBIDDEN", f"Unsupported governance channel: {channel}")
    if not HUMAN_SIGNER_RE.match(signer):
        raise EngineDomainError("AUTH_INVALID_SIGNER_FORMAT", f"Signer '{signer}' must match ^human:[A-Za-z0-9._-]+$")


def verify_verdict_evidence_live_hashes(
    store_ro: "RunStoreReadProtocol",
    verdict: GateVerdict,
) -> list[str]:
    """Recompute real-time disk SHA-256 for every EvidenceRef bound by an upstream/current GateVerdict.

    Returns list of tampered/missing evidence_ids. Non-empty result triggers dirty tamper escalation
    and blocks stage.update(advance) or cross-stage stage.enter.
    """
    mismatched: list[str] = []
    for ev in verdict.evidence_refs:
        actual_sha = store_ro.compute_evidence_disk_sha256(ev)
        if actual_sha is None or actual_sha != ev.sha256:
            mismatched.append(ev.evidence_id)
    return mismatched


def handle_stage_confirm(
    ctx: SFLContext,
    store_ro: "RunStoreReadProtocol",
    attempt: Attempt,
    latest_verdict: GateVerdict,
    current_rule_set_version: str,
    *,
    signer: str,
    decisions: list[SemanticDecision],
    evidence_hashes: dict[str, Sha256Hex],
    rule_set_version: str,
) -> tuple[ConfirmationRecord, GateVerdict]:
    """Normal semantic review confirmation with live disk SHA-256 & dual rule_set_version check."""
    if not HUMAN_SIGNER_RE.match(signer):
        raise EngineDomainError("AUTH_INVALID_SIGNER_FORMAT", f"Invalid signer format: {signer}")
    # 1. rule_set_version must match BOTH current active ruleset AND latest_verdict.rule_set_version
    if latest_verdict.rule_set_version != current_rule_set_version:
        raise EngineDomainError(
            "CONFLICT_EVIDENCE_PIN_MISMATCH",
            "Active rule_set_version advanced since latest stage.check; re-run stage.check before stage.confirm",
        )
    if rule_set_version != current_rule_set_version:
        raise EngineDomainError("CONFLICT_EVIDENCE_PIN_MISMATCH", "Confirmation rule_set_version is stale")
    # 2. Recompute live disk SHA-256 for all pinned & verdict-bound evidence inside the transaction
    required_ids = set(evidence_hashes.keys()) | {ev.evidence_id for ev in latest_verdict.evidence_refs}
    for evid_id in sorted(required_ids):
        ev = attempt.evidence_refs.get(evid_id)
        if ev is None or ev.freshness != EvidenceFreshness.VERIFIED:
            raise EngineDomainError("CONFLICT_EVIDENCE_PIN_MISMATCH", f"Evidence '{evid_id}' missing or not verified")
        expected_sha = evidence_hashes.get(evid_id, ev.sha256)
        if ev.sha256 != expected_sha:
            raise EngineDomainError("CONFLICT_EVIDENCE_PIN_MISMATCH", f"Evidence '{evid_id}' pin mismatch")
        live_sha = store_ro.compute_evidence_disk_sha256(ev)
        if live_sha is None or live_sha != expected_sha:
            raise EngineDomainError("EVIDENCE_HASH_MISMATCH", f"Live disk SHA-256 mismatch for '{evid_id}'")
    # 3. Only semantic rules may be confirmed via stage.confirm (syntactic rules are machine-only)
    semantic_ids = {c.rule_id for c in latest_verdict.checks if c.rule_level == RuleLevel.SEMANTIC}
    invalid = {d.rule_id for d in decisions} - semantic_ids
    if invalid:
        raise EngineDomainError("INPUT_VALIDATION_ERROR", f"Cannot confirm non-semantic rules: {sorted(invalid)}")
    # 4. Record confirmation and aggregate into a NEW append-only GateVerdict (judge = signer directly)
    record = ConfirmationRecord(
        confirmation_id=new_id("cfm"),
        stage_id=attempt.stage_id,
        checkpoint_id=latest_verdict.checkpoint_id,
        attempt_id=attempt.attempt_id,
        signer=signer,
        decisions=decisions,
        evidence_refs=evidence_hashes,
        rule_set_version=rule_set_version,
        at=utc_now(),
    )
    new_verdict = recompute_verdict_with_confirmation(latest_verdict, record)
    # Invariant: new_verdict.judge == signer (already 'human:<id>'; NEVER prepend 'human:' again)
    return record, new_verdict


def handle_stage_waive(
    ctx: SFLContext,
    store_ro: "RunStoreReadProtocol",
    *,
    channel: ActorChannel,
    stage_id: SnakeCaseId,
    waiver_kind: WaiverKind,
    signer: str,
    reason: str,
    evidence_hashes: dict[str, Sha256Hex],
    target_stage_id: SnakeCaseId | None = None,
) -> Waiver:
    """Human-only exception override; blocks mcp, allows cli and python with valid human:<id> signer."""
    assert_human_governance_channel(channel, signer, "stage.waive")
    if ctx.integrity == IntegrityState.DIRTY:
        raise EngineDomainError("STATE_DIRTY_REQUIRES_RECONCILE", "Cannot waive while run integrity is dirty")
    stage_rt = ctx.stages[stage_id]
    verdict_id = stage_rt.active_verdict_id

    if stage_rt.active_attempt_id is not None:
        if not evidence_hashes:
            raise EngineDomainError("INPUT_VALIDATION_ERROR", "evidence_refs is required for attempt-bound waiver")
        attempt = store_ro.load_attempt(ctx.run_id, stage_id, stage_rt.active_attempt_id)
        for evid_id, expected_sha in evidence_hashes.items():
            ev = attempt.evidence_refs.get(evid_id)
            if ev is None or ev.freshness in (EvidenceFreshness.STALE, EvidenceFreshness.MISSING):
                raise EngineDomainError("CONFLICT_EVIDENCE_PIN_MISMATCH", f"Evidence '{evid_id}' is stale or missing")
            if ev.sha256 != expected_sha:
                raise EngineDomainError("CONFLICT_EVIDENCE_PIN_MISMATCH", f"Evidence '{evid_id}' hash mismatch")
            live_sha = store_ro.compute_evidence_disk_sha256(ev)
            if live_sha is None or live_sha != expected_sha:
                raise EngineDomainError("EVIDENCE_HASH_MISMATCH", f"Live disk SHA-256 mismatch for '{evid_id}'")
    else:
        if waiver_kind != WaiverKind.SKIP_STAGE:
            raise EngineDomainError("STATE_STAGE_NOT_ENTERED", "Only skip_stage waiver is allowed without open attempt")
        if not evidence_hashes:
            raise EngineDomainError(
                "INPUT_VALIDATION_ERROR",
                "skip_stage waiver without open attempt requires verified env_probe_ref or baseline.json hash",
            )
        verify_skip_stage_anchor_hashes(store_ro, ctx, evidence_hashes)

    # Historical GateVerdict.waiver_ref stays None; effective waiver binds on StageRuntimeState.active_waiver_ref
    return Waiver(
        waiver_id=new_id("wvr"),
        run_id=ctx.run_id,
        stage_id=stage_id,
        attempt_id=stage_rt.active_attempt_id,
        waiver_kind=waiver_kind,
        target_stage_id=target_stage_id,
        verdict_id_overridden=verdict_id,
        reason=reason,
        signer=signer,
        channel="cli" if channel == ActorChannel.CLI else "python",
        evidence_refs=evidence_hashes,
        rule_set_version=stage_rt.active_verdict_rule_set_version,
        expires_on_reenter=True,
        at=utc_now(),
    )
```

> **与 `02` `waiver_kind` 的一致约定**：`01` 与 `02` 共用三值枚举 `waiver_kind`（`skip_stage` / `advance_with_defect` / `override_undetermined`），确保 `delivery` 封顶规则精确区分“跳段”“带缺陷推进”与“未定项放行”。

### 4.5 自引导 `next_actions` 与 `blocked_by` 推导规则

引擎在每次动作结束后按确定性优先级推导 `next_actions`（交由 `02` 写入 `ServiceResponse`）：

| 当前最高优先级条件 | `blocked_by` | 推荐主动作（`primary`） | 备选动作（`alternative` / `human_required`） |
| --- | --- | --- | --- |
| 存在未核定的 `pending_job_intents` | `["job_intent_uncommitted:<job_id>"]` | `run.reconcile(mode="apply", expected_revision=...)` | 接管或核定未提交作业后再继续，禁止重复启动 |
| `integrity == dirty` | `["integrity_dirty"]` | 若受损段已置 `pending_reenter`：`stage.enter(stage_id=...)` 修复重入；否则 `run.reconcile(mode="apply", expected_revision=...)` | `stage.update(retry\|rollback)` 后重入修复并再行 `run.reconcile` 恢复 `clean` |
| 存在 `cancelling` 作业（进程组未退出） | `["job_cancelling:<job_id>"]` | `job.status(job_id=...)` | `job.cancel(job_id=..., force=True)`（强杀确认退出） |
| 存在终态未入账 `job` | `["job_unsynced:<job_id>"]` | `job.sync(job_id=..., expected_revision=...)` | `job.status(job_id=...)` |
| 存在运行中 `job` | `["job_running:<job_id>"]` | `job.status(job_id=...)` | `job.cancel(job_id=...)` |
| 历史已结案段 `active_verdict_stale == True` 且 `integrity == clean` | `["upstream_verdict_stale:<stage_id>"]` | `stage.check(stage_id=...)`（原地只读复验） | 若复验失败按 `on_fail` 回退 |
| `run_state == completed` 且 `delivery == core_delivered` 且存在 `external_pending` 段 | `[]` | `run.export()` | 工具链或外部产物就绪后直接 `stage.enter(external_stage_id, execution_mode="local"\|"external_intake")` 推进至 `e2e_verified` |
| 全部 `core` 段通过且当前 `external` 段工具缺失 | `["external_tool_missing:<stage_id>"]` | `stage.enter(stage_id=..., execution_mode="external_intake")`（若支持）或 `stage.update(action="finalize_core")` | Human CLI `stage.waive(waiver_kind="skip_stage")` |
| `run_state == init` 或当前段 `not_started \| pending_reenter \| stale` | `[]` | `stage.enter(stage_id=...)` | — |
| 当前段停在 `agent` 任务组但快照 `stale` | `["snapshot_stale:<stage_id>"]` | `stage.refresh(stage_id=..., expected_revision=...)` | 刷新后调用 `stage.next(stage_id=...)` |
| 当前段停在 `agent` 任务组且快照 `fresh`（`stage_state == active`） | `[]` | `stage.next(stage_id=...)` | `stage.submit_step(step_id=...)` |
| 全部必选步骤完成待验收（`stage_state == awaiting_check`） | `[]` | 若含未锁盘 `completed_staged` 步：Human CLI `rule.approve` + `stage.check`；否则 `stage.check(stage_id=...)` | — |
| `verdict == undetermined`（待补证、未锁盘脚本或待人审） | `["gate_undetermined:<verdict_id>"]` | 缺证：`stage.submit_step`；未锁盘：CLI `rule.approve` + `stage.check`；待语义确认：`stage.confirm`（`human_required`） | CLI `stage.waive`（`human_required`） |
| `verdict == fail` | `["gate_failed:<verdict_id>"]` | 按 `StageSpec.on_fail` 的 `(priority, 声明序)` 首匹配推荐 `stage.update(retry)` 或 `stage.update(rollback, target=...)` | 常规失败允许 CLI `stage.waive`（`human_required`）；脚本篡改禁止豁免 |
| `verdict == pass`（`active_verdict_stale == False`）或存在有效 `Waiver` | `[]` | `stage.update(action="advance")` | 若已至末段：`run.export` |

## 5. 内置 `op` 与异步 `job` 调度及跨会话接手机制

### 5.1 只读与写动作调度隔离

为避免只读查询产生隐式副作用或引发并发竞争，引擎严格区分只读与驱动型写动作：

- **严格只读接口**：`env.doctor`、`run.status`、`run.export`、`stage.next`、`job.status`、`rule.list`、`kb.search` 仅通过 `RunStoreReadProtocol` 访问磁盘，进程内不注入 `StepRunner` 与 `JobManager.launch/cancel`，从类型边界杜绝只读触发调度。
- **驱动型写动作**：仅 **`stage.enter`**、**`stage.submit_step`**（全通或未锁盘暂存接纳后）与 **`job.sync`**（作业终态入账且语法校验通过/暂存接纳后）调用 `drive_to_next_block()`，将连续的内置确定性步骤向前推进至下一个需要外部输入或等待的阻塞点，原生支持“Agent 任务组 ↔ 内置 `op` / 异步 `job`”任意交替编排与 `external_intake` 跳过本地 `job`。

### 5.2 Drive-to-Next-Block 调度循环算法（含 `external_intake` 与两阶段防重复启动）

```mermaid
flowchart TD
    Start["Write Action: stage.enter / stage.submit_step(accepted) / job.sync(succeeded)"]
    Cursor["Find next step in StageSpec.subflows not in completed/completed_staged/skipped_external"]
    AllDone{"All required steps done?"}
    ExtSkip{"external_intake and skip_on_external_intake?"}
    MarkSkip["Mark step skipped_external and continue"]
    CheckMode{"Next step exec_mode?"}
    RunOp["Execute built-in op via StepHandlerProtocol"]
    HashOp["Compute artifact sha256 + run step syntactic rules"]
    OpOk{"Step rules pass or staged?"}
    MarkOpDone["Mark completed or completed_staged + append EvidenceRef"]
    StopOpFail["Block: op_failed (keep prior completed ops in bundle)"]
    CheckJob{"Existing active_job or pending_job_intent?"}
    StopPendingIntent["Block: pending_job_intent (forbid duplicate spawn until reconciled)"]
    Phase1Intent["Phase 1: Commit jobs/job_id/intent.json + SFLContext.pending_job_intents"]
    LaunchJob["Phase 2: JobManager.launch_detached (start_new_session=True)"]
    StopJob["Block: awaiting_async_job (stage_state=awaiting_job)"]
    StopAgent["Block: awaiting_agent_task_group (stage_state=active)"]
    StopCheck["Block: ready_for_stage_check (stage_state=awaiting_check)"]
    Commit["SFLFlowEngine commits single atomic CommitBundle (rev+1)"]

    Start --> Cursor
    Cursor --> AllDone
    AllDone -->|"yes"| StopCheck
    AllDone -->|"no"| ExtSkip
    ExtSkip -->|"yes"| MarkSkip
    MarkSkip --> Cursor
    ExtSkip -->|"no"| CheckMode
    CheckMode -->|"op"| RunOp
    CheckMode -->|"job"| CheckJob
    CheckMode -->|"agent"| StopAgent
    RunOp --> HashOp
    HashOp --> OpOk
    OpOk -->|"yes"| MarkOpDone
    MarkOpDone --> Cursor
    OpOk -->|"no"| StopOpFail
    CheckJob -->|"pending_intent"| StopPendingIntent
    CheckJob -->|"active_job"| StopJob
    CheckJob -->|"none"| Phase1Intent
    Phase1Intent --> LaunchJob
    LaunchJob --> StopJob
    StopOpFail --> Commit
    StopPendingIntent --> Commit
    StopJob --> Commit
    StopAgent --> Commit
    StopCheck --> Commit
```

调度循环精确伪代码：

```python
SATISFIED_STEP_STATUSES = (
    StepStatus.COMPLETED,
    StepStatus.COMPLETED_STAGED,
    StepStatus.SKIPPED_EXTERNAL,
)


class BlockStopResult(StrictModel):
    block_reason: Literal[
        "awaiting_agent_task_group",
        "awaiting_async_job",
        "pending_job_intent",
        "op_failed",
        "ready_for_stage_check",
    ]
    next_task_group_id: SnakeCaseId | None = None
    active_job_handle: AsyncJobHandle | None = None
    pending_intent: JobIntent | None = None
    failed_step_id: SnakeCaseId | None = None
    failed_rule_results: list[RuleResult] = Field(default_factory=list)
    executed_op_steps: list[SnakeCaseId] = Field(default_factory=list)


def drive_to_next_block(
    *,
    ctx: SFLContext,
    stage_spec: StageSpec,
    attempt: Attempt,
    registry: StageRegistry,
    step_runner: StepRunner,
    job_manager: JobManager,
    gate_evaluator: GateEvaluator,
    pending_bundle: CommitBundle,
) -> BlockStopResult:
    """Advance continuous op/job steps until hitting an agent, async job, failure, or stage check boundary.

    Note: Invoked ONLY after RunStore has acquired run .lock and validated idempotency_key + expected_revision,
    eliminating revision-conflict orphan spawns.
    """
    executed_ops: list[SnakeCaseId] = []

    for step in stage_spec.subflows:
        rec = attempt.step_records[step.step_id]
        if rec.status in SATISFIED_STEP_STATUSES:
            continue

        # Bypass local job steps cleanly when stage entered in external_intake mode
        if attempt.execution_mode == "external_intake" and step.skip_on_external_intake:
            rec.status = StepStatus.SKIPPED_EXTERNAL
            rec.completed_at = utc_now()
            continue

        # Ensure all intra-stage dependencies (explicit + inputs/outputs derived DAG) are satisfied
        unmet = [d for d in step.depends_on if attempt.step_records[d].status not in SATISFIED_STEP_STATUSES]
        if unmet:
            raise EngineDomainError("step_dependency_unmet", f"Step '{step.step_id}' waiting on {unmet}")

        if step.exec_mode == ExecMode.AGENT:
            return BlockStopResult(
                block_reason="awaiting_agent_task_group",
                next_task_group_id=step.task_group_id,
                executed_op_steps=executed_ops,
            )

        if step.exec_mode == ExecMode.OP:
            handler = registry.resolve_step_handler(step.handler_id)
            op_out = step_runner.execute_op(ctx, stage_spec, step, attempt, handler)
            staged_refs = step_runner.hash_and_stage_evidence(op_out, attempt)
            eval_outcome = gate_evaluator.evaluate_step_rules(ctx, stage_spec, step, attempt, staged_refs)
            if eval_outcome.disposition in ("verified", "staged"):
                freshness = (
                    EvidenceFreshness.VERIFIED
                    if eval_outcome.disposition == "verified"
                    else EvidenceFreshness.STAGED
                )
                for ev in staged_refs:
                    ev.freshness = freshness
                    attempt.evidence_refs[ev.evidence_id] = ev
                    rec.active_evidence_ids.append(ev.evidence_id)
                rec.status = (
                    StepStatus.COMPLETED
                    if eval_outcome.disposition == "verified"
                    else StepStatus.COMPLETED_STAGED
                )
                rec.completed_at = utc_now()
                executed_ops.append(step.step_id)
                pending_bundle.add_op_record(step.step_id, staged_refs, eval_outcome.results)
                continue
            # Deterministic op failed: stop loop, preserve already completed prior ops in bundle
            rec.status = StepStatus.FAILED
            rec.last_error_rule_ids = [r.rule_id for r in eval_outcome.results if r.result != VerdictValue.PASS]
            pending_bundle.add_op_failure(step.step_id, eval_outcome.results)
            return BlockStopResult(
                block_reason="op_failed",
                failed_step_id=step.step_id,
                failed_rule_results=eval_outcome.results,
                executed_op_steps=executed_ops,
            )

        if step.exec_mode == ExecMode.JOB:
            intent_key = f"{stage_spec.stage_id}:{attempt.attempt_id}:{step.step_id}"
            # Guard 1: forbid duplicate spawn if an uncommitted JobIntent exists for this step
            if intent_key in ctx.pending_job_intents:
                return BlockStopResult(
                    block_reason="pending_job_intent",
                    pending_intent=ctx.pending_job_intents[intent_key],
                    executed_op_steps=executed_ops,
                )
            # Guard 2: forbid duplicate spawn if an unsynced/running/cancelling handle already exists
            if rec.active_job_id and rec.active_job_id in ctx.active_jobs:
                handle = job_manager.load_handle(ctx.run_id, rec.active_job_id)
                return BlockStopResult(
                    block_reason="awaiting_async_job",
                    active_job_handle=handle,
                    executed_op_steps=executed_ops,
                )
            # Two-Phase Launch: Phase 1 persists jobs/<job_id>/intent.json + SFLContext.pending_job_intents BEFORE spawn
            adapter = registry.resolve_job_adapter(step.handler_id)
            intent = job_manager.prepare_and_persist_intent(ctx, stage_spec, step, attempt, adapter)
            ctx.pending_job_intents[intent_key] = intent
            pending_bundle.commit_job_intent_phase1(intent)
            # Phase 2 spawns detached job_shim; handle.json written once and intent cleared in final commit
            handle = job_manager.launch_detached_from_intent(ctx, intent, adapter)
            ctx.pending_job_intents.pop(intent_key, None)
            rec.status = StepStatus.RUNNING
            rec.active_job_id = handle.job_id
            attempt.job_ids.append(handle.job_id)
            ctx.active_jobs[handle.job_id] = stage_spec.stage_id
            pending_bundle.job_handles_to_write.append(handle)
            return BlockStopResult(
                block_reason="awaiting_async_job",
                active_job_handle=handle,
                executed_op_steps=executed_ops,
            )

    return BlockStopResult(
        block_reason="ready_for_stage_check",
        executed_op_steps=executed_ops,
    )
```

> **异常边界说明**：① `drive_to_next_block()` 在获取 run `.lock` 并验证 `idempotency_key` 与 `expected_revision` **之后**才调用，杜绝提交因版本冲突回滚后残留孤儿进程；② 若连续执行 `op_1`（成功）与 `op_2`（失败），`pending_bundle` 保留 `op_1` 已验证证据并将 `op_2` 记为 `failed` 一次性提交（`rev + 1`）；③ 若在两阶段作业启动的 Phase 1（写 `intent.json` + `pending_job_intents`）之后、Phase 2 提交之前发生崩溃，恢复流程先核定并接管该意图，**严禁直接启动第二份训练/导出作业**。

### 5.3 异步作业两阶段防重复启动、确认取消与版本化入账回执

长耗时任务（PTQ 校准、QAT 训练、ONNX 导出、Pulsar2 编译等）独立于单次 MCP/CLI 会话运行，目录位于 `.axq/runs/<run_id>/jobs/<job_id>/`：

```text
jobs/<job_id>/
├── intent.json         # [Phase 1 Pre-Spawn] 启动前落盘的作业意图（含 run/stage/attempt/step 键）
├── spec.json           # [Immutable] 启动参数、环境变量白名单与期望 evidence_id 路径
├── handle.json         # [Immutable Once-Written] 启动完成写入的初始 AsyncJobHandle，永不就地覆写
├── sync_r<rev>.json    # [Append-Only Versioned] 每次状态翻转/取消/终态同步落盘的不可变回执（JobSyncReceipt）
├── heartbeat.json      # 由脱离会话的 job_shim 定期原子刷新（{"pid", "pgid", "create_time", "ts", "progress"}）
├── exit.json           # 作业结束时由 job_shim 原子写出（{"exit_code", "finished_at", "signal"}）
├── stdout.log          # 标准输出追加日志
└── stderr.log          # 标准错误追加日志
```

关键生命周期机制：

1. **两阶段脱离启动（`intent.json` + `pending_job_intents` → `launch_detached`）**：
   - **Phase 1（启动前落盘意图）**：在 `.lock` 内校验 `expected_revision` 与幂等性后，先原子写入 `jobs/<job_id>/spec.json` 与 `jobs/<job_id>/intent.json`，并在 `SFLContext.pending_job_intents["<stage>:<attempt>:<step>"]` 登记且落盘 `job.intent_recorded`；
   - **Phase 2（脱离拉起与句柄定格）**：`JobManager` 以 `start_new_session=True` 拉起独立进程组 `job_shim`（`pgid = pid`），`job_shim` 启动即回写 `pid`/`pgid`/`process_create_time` 至 `heartbeat.json`；引擎随即将初始 `AsyncJobHandle` 一次性写入不可变 `jobs/<job_id>/handle.json`、清除 `pending_job_intents`、登记 `ctx.active_jobs[job_id]` 并原子提交主事务；
   - **崩溃窗口接管**：若 Phase 1 后、Phase 2 提交前进程中断，重启后 `run.reconcile` 维度 5 扫描 `pending_job_intents` 与 `jobs/<job_id>/{intent.json, heartbeat.json, exit.json}`——若进程已启动且存活/已退出，直接**接管**进 `active_jobs` 并补写 `handle.json`；若确认未曾成功拉起，才清理意图允许重试；**未核定前禁止重启第二份作业**。
2. **跨会话只读探测（`job.status`）**：
   - 先读取 `ctx.active_job_receipts.get(job_id)` 指向的最新已提交不可变回执 `sync_r<rev>.json`（忽略任何未被 `SFLContext` 引用的未提交孤立 `sync_r*.json`）：
     - 若已提交回执中 `synced == True`：直接返回已入账终态，`needs_sync = False`。
     - 否则若 `exit.json` 存在且 JSON 完整：按退出码/取消信号推算 `live_status`（`succeeded` / `failed` / `cancelled`），标记 **`needs_sync = True`**，在 `next_actions` 引导调用 `job.sync(job_id, expected_revision=ctx.revision)`。
     - 否则校验本机 OS 进程表 `(pid, process_create_time)` 是否同主同进程存活：
       - 若已提交回执为 `JobStatus.CANCELLING` 且进程仍存活 → `live_status = cancelling, needs_sync = False`（提示等待退出或 `job.cancel(force=True)`）；
       - 若存活且 `heartbeat.json` 未超时（默认 `300s`）→ `live_status = running, needs_sync = False`；
       - 若进程不存在且无 `exit.json` → `live_status = unknown, needs_sync = True`，在 `next_actions` 引导携带 `unknown_resolution` 调用 `job.sync` 或执行 `run.reconcile`。
3. **版本化终态入账与自动续推（`job.sync`）**：
   - `job.sync(job_id, unknown_resolution=None, expected_revision=..., idempotency_key=...)` 持锁重新探测实时状态：
   - **若 `live_status in {running, cancelling}`**：**严格拒绝入账，返回 `ok=false` + `JOB_STILL_RUNNING`（`revision` 不变）**，明确区分“继续轮询”与“真正失败”。
   - **若 `live_status == unknown`**：
     - 未传 `unknown_resolution` → 返回 `ok=false` + `JOB_STATUS_UNKNOWN`（`revision` 不变），提示传入 `unknown_resolution="reprobe"` 或 `"mark_failed"`；
     - `unknown_resolution == "reprobe"` → 重新探测 OS 进程表与 `exit.json`（若发现已退出则按对应终态继续入账；若仍失联则返回 `JOB_STATUS_UNKNOWN`，`revision` 不变，绝不擅自标失败）；
     - `unknown_resolution == "mark_failed"` → 写入不可变版本化回执 `jobs/<job_id>/sync_r<next_rev>.json(status=failed, synced=True, unknown_resolution="mark_failed")`，步骤标 `failed`，移除 `active_jobs`，解除阻塞并提交（`rev + 1`）。
   - **若 `live_status == succeeded`**：按 `spec.json` 复算全部产物字节数与 `sha256`，构造 `EvidenceRef` 并运行 `step_rule_ids` 语法校验：
     - 全通过或满足未锁盘脚本暂存接纳：写入不可变版本化回执 **`jobs/<job_id>/sync_r<next_rev>.json(status=succeeded, synced=True)`**（**绝不在提交前就地覆写旧 `handle.json`**），在 `SFLContext.active_job_receipts[job_id]` 与 `rec.latest_job_receipt_ref` 指向该新回执，从 `ctx.active_jobs` 移除，标记步骤为 `completed`（或 `completed_staged`），**同事务内立即续跑 `drive_to_next_block()`** 并原子提交（`rev + 1`）；
     - 产物缺失或必检规则失败：写入 `sync_r<next_rev>.json(status=failed, synced=True)`，步骤标 `failed`，提交失败诊断（`rev + 1`）。
   - **若 `live_status in {failed, cancelled}`**：写入不可变 `sync_r<next_rev>.json(status=live_status, synced=True)`，从 `ctx.active_jobs` 移除，步骤标 `failed`（若 `cancelled` 则标可重试），原子提交（`rev + 1`）。
4. **确认退出型受控取消（`job.cancel`）**：
   - 校验作业未终态入账后，向进程组 `-pgid` 发送 `SIGTERM` 并等待默认 `5s` 优雅退出窗口：
   - **情况 A（窗口内确认进程组已退出，或 `force=True` 发送 `SIGKILL` 后确认进程组已退出）**：写入不可变 `jobs/<job_id>/sync_r<next_rev>.json(status=cancelled, synced=True)`，从 `ctx.active_jobs` 移除，释放阶段 `awaiting_job` 并原子提交（`rev + 1`）；
   - **情况 B（`force=False` 且 `5s` 窗口结束后进程组仍存活）**：**严禁提前记 `cancelled` 或 `synced=True`**！仅写入不可变 `jobs/<job_id>/sync_r<next_rev>.json(status=cancelling, synced=False, signal_sent="SIGTERM")`，**保留 `job_id` 在 `ctx.active_jobs` 中、保持阶段处于阻塞态 `awaiting_job`、严禁 `stage.update(retry)` 或启动新作业**（`rev + 1`），并在 `next_actions` 引导继续 `job.status` 轮询或升级调用 `job.cancel(force=True)`，直至确认原进程组彻底退出才转 `cancelled`。

## 6. 通用 Gate & Reconcile 执行与核验框架

### 6.1 Gate 执行框架与 `01`/`03`/`05` 接口边界

`01` 仅实现通用的规则调度、内容寻址版本指纹计算、效力封顶与三值聚合以及六维核验框架，不内置具体 AXERA QAT 领域规则或适配脚本 AST 细则，三方接口契约如下：

- **来自 `03`**：在 `StageSpec.rules[]` 中声明该阶段挂载的 `rule_id`（统一 `syn.builtin.*` / `syn.adapted.<stage_id>.*` / `sem.builtin.*` / `sem.stage.<stage_id>.*`）、`rule_level`、`rule_origin`、`scope`、`confirmation_policy`、`params` 及按 `priority` 排序的 `on_fail[]` 映射；在 `StageSpec.checkpoints[].required_evidence_ids` 中声明精确必选产物 ID。
- **来自 `05`**：实现两类执行器并注册到 `01` 框架：
  1. `RuleHandlerProtocol`：内置语法级校验函数（`rule_origin == "builtin"`），提供 `impl_version`；
  2. `AdaptedScriptRunnerProtocol`：项目适配检查脚本（`rule_origin == "project_adapted"`）的受控沙箱执行与静态自检器；**运行期脚本路径、冻结哈希与审批状态的唯一权威为 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json`**（绝不读取 `specs_snapshot.json` 中的静态字段作为哈希基准）。

```python
@runtime_checkable
class AdaptedScriptRunnerProtocol(Protocol):
    """Protocol implemented by 05 to validate and run project-adapted syntactic check scripts."""

    def validate_script(
        self,
        *,
        axq_root: str,
        manifest_entry: AdaptedRuleManifestEntry,
    ) -> tuple[bool, dict[str, Any]]:
        """Run AST safety guard and minimal dry-run protocol check for rule.validate."""
        ...

    def resolve_and_verify_script(
        self,
        *,
        axq_root: str,
        manifest_entry: AdaptedRuleManifestEntry,
        rule_set_snapshot: RuleSetSnapshot,
    ) -> tuple[str, Sha256Hex | None, bool]:
        """Resolve script path safely under .axq/, recompute live disk sha256, and compare against manifest + snapshot."""
        ...

    def execute_script(
        self,
        *,
        script_path: str,
        actual_sha256: Sha256Hex,
        rule_spec: RuleSpec,
        manifest_entry: AdaptedRuleManifestEntry,
        attempt: Attempt,
        evidence_map: dict[str, EvidenceRef],
        timeout_sec: int,
    ) -> RuleResult:
        """Run adapted script in isolated read-only mode and parse structured RuleResult (detail: dict)."""
        ...
```

### 6.2 唯一 `rule_set_version` 内容寻址公式、单步暂存与段末 Gate 三值聚合

#### 唯一 `rule_set_version` 纯内容寻址公式（无自增计数器）

全系统统一由 `01` 定义唯一 `compute_rule_set_version` 算法，格式固定为 **`rsv1:<sha256[:16]>`**（纯内容寻址，不引入单调计数器，确保跨主机与重放得到完全一致的版本号）：

```python
def compute_rule_set_version(
    *,
    builtin_ruleset_version: str,
    stage_spec: StageSpec,
    manifest_entries_by_rule_id: dict[str, AdaptedRuleManifestEntry],
    rubric_contents_by_ref: dict[str, str],
) -> tuple[str, list[dict[str, Any]]]:
    """Single canonical content-addressed rule_set_version formula (rsv1:<sha256[:16]>).

    Authoritative runtime source for adapted script_sha256 & approval_status is
    rules/adapted/manifest.json (NEVER run.init frozen specs_snapshot.json).
    Includes rubric body SHA-256 (not just path) and canonical params SHA-256.
    """
    normalized_rules: list[dict[str, Any]] = []
    for r in sorted(stage_spec.rules, key=lambda item: item.rule_id):
        manifest_entry = (
            manifest_entries_by_rule_id.get(r.rule_id)
            if r.rule_origin == RuleOrigin.PROJECT_ADAPTED
            else None
        )
        rubric_body = rubric_contents_by_ref.get(r.rubric_ref, "") if r.rubric_ref else None
        normalized_rules.append({
            "rule_id": r.rule_id,
            "rule_level": r.rule_level.value,
            "rule_origin": r.rule_origin.value,
            "required": r.required,
            "scope": r.scope.value,
            "step_ids": sorted(r.step_ids),
            "confirmation_policy": r.confirmation_policy,
            "impl_version": r.impl_version,
            "handler_id": r.handler_id,
            "script_sha256": manifest_entry.script_sha256 if manifest_entry else None,
            "approval_status": (
                manifest_entry.approval_status.value
                if manifest_entry
                else ("unregistered" if r.rule_origin == RuleOrigin.PROJECT_ADAPTED else None)
            ),
            "params_sha256": sha256_canonical_json(r.params),
            "rubric_sha256": sha256_utf8(rubric_body) if rubric_body is not None else None,
        })

    payload = {
        "schema": "rsv1",
        "builtin_ruleset_version": builtin_ruleset_version,
        "stage_id": stage_spec.stage_id,
        "rules": normalized_rules,
    }
    digest = sha256_canonical_json(payload)
    return f"rsv1:{digest[:16]}", normalized_rules
```

关键版本不变量：
- 仅将同一份适配脚本从 `validated -> approved`（哪怕脚本字节未变）、脚本升级 `vN -> vN+1`、脚本被 `revoked`、规则 `params` / `impl_version` / `confirmation_policy` 变更、或语义 `rubric` 正文内容变化，均必然导致 `rule_set_version` 变更；
- 变更结果由 `SFL Flow Engine` 在单事务内原子写入 `rules/rule_set_snapshot.json` 并刷新 `StageRuntimeState.current_rule_set_version`；
- 任意规则的运行期单条有效哈希记为 `rule_effective_hash = sha256_canonical_json(normalized_rule_entry)`，供段末缓存核对使用。

#### 单步提交（`stage.submit_step`）校验与未锁盘暂存接纳规则

1. **已接纳步骤重提防误覆盖**：若目标 `step_id` 已处于 `StepStatus.COMPLETED` 或 `StepStatus.COMPLETED_STAGED`，调用方未显式传 `replace_accepted=True` 时，直接拒绝返回 `ok=false`、`STATE_REPLACE_ACCEPTED_REQUIRED`（`revision` 不变）；传入 `replace_accepted=True` 后校验 `step_spec.retryable == True`、将旧证据标 `superseded_by` 并触发 §7.5 的单步重跑失效传播。
2. **仅 `required == True` 规则阻断或封顶**：`required == False` 的可选单步规则无论返回 `fail` 或 `undetermined`，仅记入 `checks[]` 与 `warnings[]`，绝不拒收或触发封顶。
3. **单步三分支处置**：
   - **全通过（`verified`）**：所有必检 `builtin` + `approved` 单步规则均返回 `pass` → 接纳证据为 `EvidenceFreshness.VERIFIED`，步骤记 `StepStatus.COMPLETED`，继续 `drive_to_next_block()`，原子提交（`rev + 1`）。
   - **未锁盘暂存接纳（`staged`）**：所有必检 `builtin` 与 `approved` 单步规则均 `pass`、无任何必检 `fail`，但存在必检 `validated`（未锁盘）适配脚本返回 `raw_result == "pass"` → 施加效力封顶（`RuleResult.raw_result = "pass"`, `RuleResult.result = "undetermined"`, `approval_status = "validated"`），**暂存接纳（`ok=true`、`rev + 1`）**：证据记 `EvidenceFreshness.STAGED`，步骤记 **`StepStatus.COMPLETED_STAGED`**（允许继续后续步骤与 `drive_to_next_block()`），并附 `warnings` 与 `next_actions` 引导 Human 在段末验收前执行 `rule.approve`；待脚本锁盘后由段末 `stage.check` 复验通过即可将证据转正为 `VERIFIED`、步骤升为 `COMPLETED`。
   - **语法拒收（`rejected`）**：任一必检单步规则返回 `fail`（含 `validated` 脚本 `raw_result == "fail"`），或 `draft`/`revoked`/`unregistered` 阻断，或磁盘证据哈希不符 → 拒收返回 `ok=false`（`revision` 不变），从 `journal.ndjson` 尾部读取 `seq` 与前驱哈希追加 `step.rejected(mutates_state=False)`，不写入正式证据、不传播 `stale`。（例外：若单步执行期即发现已审批脚本磁盘哈希篡改，直接按篡改自卫逻辑落盘 `integrity=dirty` + 自动 `revoked` + `GATE_SCRIPT_HASH_MISMATCH`。）

#### 段末 Gate 求值、并发真值与已结案阶段原地复验

`evaluate_stage_gate(ctx, stage_spec, attempt, manifest, rule_set_snapshot, existing_confirmations)` 严格执行以下步骤（零 LLM 参与、不读取 `Knowledge Router`）：

0. **前置检查与已结案阶段原地复验分支**：
   - **开放尝试（`attempt.status == OPEN`）**：检查全部必选步骤（非 `external_intake` 跳过的步骤）是否均处于 `{COMPLETED, COMPLETED_STAGED, SKIPPED_EXTERNAL}`。**若存在未完成的必选步骤，直接拒绝调用并返回 `ok=false`、`STATE_REQUIRED_STEPS_INCOMPLETE`（不产出 `GateVerdict`，`revision` 不变）**，与“步骤已完成但登记证据事后缺失（允许执行 `stage.check` 并产出 `GateVerdict`）”严格区分。
   - **已结案阶段原地只读复验（`attempt.status == COMPLETED`）**：仅当 `stage_rt.active_verdict_stale == True` 且 `ctx.integrity == IntegrityState.CLEAN`（例如规则经 `rule.approve` 升级后复验上游已结案段）时放行；复验过程**对冻结的 `aNN/` 目录严格只读**（不重开 `aNN`、不创建 `aNN+1`、不移动 `current_stage_id`），复用原 `aNN` 物理证据在最新 `rule_set_version` 下重跑全量校验，并在 `gates/<stage_id>/` 追加新 `GateVerdict`（`rev + 1`）。
1. **精确 `required_evidence_ids` 与实时磁盘哈希复算（非短路）**：
   - 遍历 `checkpoint.required_evidence_ids`（按精确 `evidence_id` 校验存在性，避免同 `kind` 可选件顶替交付件），再校验 `ev.kind == ArtifactSpec.kind` 及实时磁盘 `sha256 == ev.sha256`；
   - 发现缺失或失配时记录至 `missing_evidence_ids` / 诊断项，但**不短路中止**——继续求值全部不依赖该缺失文件的规则，确保并存的确定性失败不被掩盖。
2. **项目适配脚本实时防篡改核验（以 `manifest.json` + `rule_set_snapshot.json` 为唯一权威）**：
   - **`approved` 且实时磁盘哈希失配（或脚本被删）**：**绝不执行篡改脚本**；产出 `RuleResult(result="fail", raw_result=None, approval_status="revoked", kb_error_code="GATE_SCRIPT_HASH_MISMATCH", ...)`，并**在本次 `stage.check` 同一事务内直接落盘 `verdict="fail"` + `SFLContext.integrity = dirty` + 自动将 `manifest.json` 中该版本标 `revoked` 并更新 `rule_set_snapshot.json`**，与正常 `rule.approve` 换版严格区分。
   - **`validated` 且哈希匹配清单**：执行脚本，保留 `raw_result="fail"` 为 `fail`，将 `raw_result="pass"` 封顶降级为 `result="undetermined"`（附 `GATE_ADAPTED_RULE_UNAPPROVED`）。
   - **`draft` / `superseded` / `revoked` / 未登记**：禁止执行，直接产出 `result="undetermined"`（附 `GATE_ADAPTED_RULE_NOT_VALIDATED` / `GATE_RULE_VERSION_INACTIVE`）。
3. **覆盖全部 `step` + `stage` 语法规则（版本敏感安全缓存）**：
   - 段末 `stage.check` **必须覆盖本段全部 `scope == "step"` 与 `scope == "stage"` 的语法规则**（杜绝规则升级后旧单步结果漏检）；
   - 仅当缓存键 **`(rule_id, evidence_sha256, rule_effective_hash)`** 完全命中且 `approval_status` 与当前 `manifest.json` 一致时才可复用单步 `RuleResult`；规则版本、审批状态、参数或证据任一变化均强制重跑；
   - 若某 `COMPLETED_STAGED` 步骤的必检适配脚本已获 `approved` 且本次段末重跑全部通过，在本次提交中将其 `EvidenceRef.freshness` 从 `STAGED` 转正为 `VERIFIED`、步骤状态从 `COMPLETED_STAGED` 升为 `COMPLETED`。
4. **语义规则按 `confirmation_policy` 条件求值**：
   - `always_human`：仅当存在匹配该 `rule_id`、`confirmation.rule_set_version == current_rule_set_version` 且绑定证据实时磁盘哈希一致的 `ConfirmationRecord` 时采纳其 `decision`（`pass`/`fail`）；否则 `undetermined`；
   - `human_on_warning`：读取关联语法检查与指标结果——**若零错误且零告警（如 `S6` `errors == 0, warnings == 0`），自动判为 `pass`（免人工签字）**并在 `RuleResult.detail` 记录 `{"auto_passed": True, "policy": "human_on_warning", "warning_count": 0}`；若存在任何告警则须等待人工 `ConfirmationRecord`（缺签为 `undetermined`）；
   - `auto_if_metrics_pass`：按 `rule_spec.params` 声明的确定性指标门槛核验——指标清晰达标且无告警时自动 `pass`；处于临界带、有告警或指标缺失时须人工 `ConfirmationRecord`（缺签为 `undetermined`）。
5. **非短路三值聚合真值表（针对 `required == True` 规则与证据校验，严格遵循 `fail > undetermined > pass`）**：

| 盘面条件（仅统计 `required == True` 项） | 最终 `GateVerdict.verdict` | `integrity` 与附加治理动作 |
| --- | --- | --- |
| 任一 `approved` 适配脚本实时磁盘哈希失配（篡改） | **`fail`** | **当次事务立即置 `integrity=dirty` + 自动 `revoked` + `GATE_SCRIPT_HASH_MISMATCH`**（禁止豁免） |
| 必选证据缺失/漂移 **与** 另一有效证据触发的确定性必检规则 `fail` **同时发生** | **`fail`**（`fail > undetermined`） | 保留**双诊断**（同时输出 `missing_evidence_ids` 与 `failed_rule_ids`），引导先修复确定失败并补证 |
| 任一必检语法/语义规则为 `fail`（无缺失冲突） | **`fail`** | 按 `StageSpec.on_fail` 的 `(priority, 声明序)` 首匹配给出唯一推荐回退/重试路由 |
| 无任何 `fail`，但存在必选证据缺失/失配、未锁盘必检脚本（`validated` 封顶 / `draft` / `revoked`）、规则执行异常或待人审语义项 | **`undetermined`** | 分别指引补证、`rule.approve`+重跑 `stage.check` 或 `stage.confirm` |
| 全部必选 `required_evidence_ids` 存在且哈希一致、全部必检 `step`+`stage` 语法规则通过（适配脚本均 `approved`）、全部必检语义规则已通过或按 `confirmation_policy` 自动通过 | **`pass`** | 若含 `staged` 证据已由本次复验转正为 `verified` |
| 非必选规则（`required == False`）返回 `fail` 或 `undetermined` | **不改变主 `verdict`** | 记入 `checks[]` 与 `warnings[]` |

6. **当次原子提交与 `stale` 复位**：`SFL Flow Engine` 在本次调用内将新 `GateVerdict` 写入 `gates/<stage_id>/<verdict_id>.json`、更新 `active_verdict_id` / `active_verdict` / `active_verdict_rule_set_version`、**强制复位 `stage_rt.active_verdict_stale = False` 并清空已解决的 `stale_reasons`**、追加 `gate.evaluated`（`rev + 1`）并刷新 `STATE.md`。

### 6.3 `run.reconcile` 六维一致性核验算法

`run.reconcile(run_id, mode="apply" | "check_only", expected_revision=..., repair_journal_tail=False)` 提供完全确定性的离线/跨会话一致性核验（**`mode="apply"` 即非 `dry_run` 时 `expected_revision` 必填，且仅当实际产生 SSOT 状态变更时 `revision + 1`**）：

| 核验维度 | 核验内容 | 异常检出码（`finding_code`） | 严重级 | `mode="apply"` 处置动作 |
| --- | --- | --- | --- | --- |
| 1. 账本与上下文 | 校验 `journal.ndjson` 全文件逐行 JSON、`seq` 连续性与 `prev_event_hash` 哈希链（涵盖全部 `mutates_state=True/False` 事件）；将末条 **`mutates_state=True`** 事件的 `revision`/`seq`/`event_hash` 与 `SFLContext` 比对；扫描 `.tmp.*` 残留 | `journal_hash_chain_broken` / `journal_ahead_of_context` / `orphan_temp_file` | `error`（残留临时文件为 `warning`） | 链断标 `dirty`；若 `journal` 领先于 `SFLContext` 且 `repair_journal_tail=True`，重放补齐 `SFLContext` 并记 `repaired_from_journal=True`，否则标 `dirty` |
| 2. 规格与规则集权威 | 对比静态 `specs_snapshot.json` 与 `stage_specs_pinned`；**以 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json` 为唯一权威**，对全部 `project_adapted` 脚本实时复算磁盘 `sha256` 并用 `compute_rule_set_version` 重算当前版本 | `spec_snapshot_mismatch` / `adapted_script_tampered` / `rule_set_version_changed` | `error`（合法 `rule.approve` 换版传播为 `warning`+`stale`） | 若 `approved` 脚本未经 `rule.approve` 发生磁盘哈希漂移，标 `dirty` 并自动 `revoked`；若 `rule_set_version` 变更则调用 `propagate_invalidation("rule_set_changed")`（仅标 verdict 与快照 `stale`，不标未变物理证据） |
| 3. 生效证据与冻结目录 | 遍历当前活跃及未取代的生效 `EvidenceRef` 核验存在性、字节数与 `sha256`；校验已结案（`completed`/`failed`/`superseded`）`aNN/` 目录下的 `attempt.json` 与登记产物未被事后篡改 | `evidence_missing` / `evidence_hash_mismatch` / `frozen_attempt_tampered` | `error` | 将对应 `EvidenceRef.freshness` 置 `missing`/`stale`，受影响 verdict 标 `active_verdict_stale=True`，`SFLContext.integrity -> dirty`（引导对受影响段执行 `retry` + 定向修复重入 `stage.enter`） |
| 4. 目标仓库基线 | 只读探测 `User Target Repo` 的 `baseline_files_sha256` 与 `git HEAD`（不写入目标仓库） | `target_repo_head_drifted` / `baseline_file_changed` | `git HEAD` 漂移为 `info`/`warning`（**不触发快照 `stale`**）；`baseline_files_sha256` 变更按关键度为 `warning`/`error` | 仅 `baseline_files_sha256` 变更通过 6 维 `deps_fingerprint` 触发依赖快照 `stale`；关键评估口径基线文件被篡改时标 `dirty` |
| 5. 两阶段作业意图与活跃作业 | ① 优先扫描 `ctx.pending_job_intents` 与 `jobs/*/intent.json`：核查是否已启动/存活/已退出；② 对 `ctx.active_jobs`（含 `running`/`cancelling`）逐一探活，忽略未提交的孤立 `sync_r*.json` | `job_intent_adopted` / `job_intent_aborted` / `job_unsynced_terminal` / `job_cancelling_alive` / `job_process_unknown` / `orphan_sync_receipt` | `warning` / `error` | 已启动的 `pending_job_intents` 直接**接管**进 `active_jobs`（禁止重起第二份）；确认未启动的意图标记清理；`cancelling` 进程已退出时指引 `job.sync`；`unknown` 作业置 `run_state=blocked` 并引导 `unknown_resolution` |
| 6. 快照与派生视图 | 统一调用 `04` `PromptAssembler.compute_deps_fingerprint()` 唯一 6 维公式复算活跃 `SnapshotRef`；核对 `STATE.md` 头部 `derived_from_revision` 与 `derived_from_event_hash` | `snapshot_stale` / `state_md_missing_or_stale` | `warning` / `info` | 过期快照标记 `freshness=stale`（`stage.next` 将引导 `stage.refresh`）；自动无损重建 `STATE.md`（仅重建派生视图不单独递增 `revision`） |

**`clean` ↔ `dirty` 翻转与防死锁恢复不变量**：

- 只要六维核验中出现任一未解决的 `severity == "error"` 发现，`resulting_integrity = IntegrityState.DIRTY`；
- 在 `dirty` 状态下，受影响阶段通过 `stage.update(retry)` → 定向修复重入 `stage.enter`（期间 `integrity` 保持 `dirty`）→ 合法重产证据 → `stage.check` 产出新有效判定（且若涉脚本篡改已完成吊销处置/重审）后，再次运行 `run.reconcile(mode="apply", expected_revision=...)` 确认**零 `severity == "error"`**，方可将 `SFLContext.integrity` 恢复为 `IntegrityState.CLEAN`；
- 若 `mode="apply"` 核验发现零偏差、无任何 SSOT 状态字段变更，则 `state_mutated = False`、**`revision` 保持不变**（避免无变更 `reconcile` 消耗版本号引发客户端 `CONFLICT_REVISION_MISMATCH`）；
- `run.reconcile` **绝不静默把磁盘上的未登记新文件自动写入 `EvidenceRef` 冒充合法提交，也绝不自动将失败/未定 gate 改为 `pass`**。

## 7. Run Store (SSOT) 持久化、并发控制与失效传播

### 7.1 `.axq/` 目录与文件精细布局规范

严格承接 [01_axera-qat-mcp_architecture.md](../01_axera-qat-mcp_architecture.md#L194-L214) §4.2 目录分区，定义各精确文件路径、权威性与写入模式：

```text
<workspace>/.axq/                                # 可通过配置移出业务仓库；run 内禁止绝对逃逸路径
├── index.json                                   # 轻量 run 索引与 current_run_id 指针（原子替换）
├── specs/                                       # 可选：Layer 2 用户项目级 StageSpec 覆盖目录
├── rules/
│   ├── manifest.json                            # 可选：项目级共享适配检查脚本元数据清单（详见 05）
│   └── adapted/                                 # 可选：项目级共享适配检查脚本库（跨 run 复用时须镜像冻结）
└── runs/<run_id>/
    ├── .lock                                    # POSIX flock run 级独占排他锁文件
    ├── SFLContext.json                          # [SSOT] 运行期权威上下文（原子替换）
    ├── state/
    │   ├── journal.ndjson                       # [SSOT] Append-Only 审计与重放事件日志（尾部定序哈希链）
    │   ├── STATE.md                             # [Derived View] 随时可删可重建的人读折叠视图
    │   ├── reconcile_latest.json                # 最近一次 ReconcileReport 持久化副本
    │   └── idempotency/
    │       └── <sha256(key)[:32]>.json          # 幂等提交回执 O(1) 索引（可由 journal 重建）
    ├── context/
    │   ├── baseline.json                        # [SSOT Frozen] 归一化输入基线（run.init 冻结）
    │   └── specs_snapshot.json                  # [SSOT Frozen] 静态 StageSpec 拓扑快照（run.init 冻结，非适配脚本哈希权威）
    ├── rules/
    │   ├── rule_set_snapshot.json               # [SSOT] 当前各阶段生效 rule_set_version 与全量规则/哈希冻结权威表
    │   ├── approvals/
    │   │   └── <approval_id>.json               # [Append-Only] Human-only 规则审批锁盘 / 吊销签字记录
    │   └── adapted/
    │       ├── manifest.json                    # [SSOT] 本 run 适配脚本路径、sha256 与审批状态的唯一权威清单
    │       └── <stage_id>/<rule_slug>.v<N>.py   # [Append-Only] LLM 生成的项目适配检查脚本（已审批置只读 0444）
    ├── prompts/
    │   └── <stage_id>/
    │       ├── <snapshot_id>.md                 # [Immutable Snapshot] 实例化 Prompt 文本
    │       └── <snapshot_id>.meta.json          # [Immutable Snapshot] SnapshotRef 元数据
    ├── knowledge/
    │   └── <snapshot_id>.json                   # [Immutable Snapshot] 知识路由结果快照（advisory）
    ├── stages/
    │   └── <stage_id>/
    │       └── aNN/                             # [Append-Only] 仅由 stage.enter 创建；结案即冻结只读
    │           ├── attempt.json                 # Attempt 元数据（打开及结案快照）
    │           ├── steps/
    │           │   └── <step_id>_sub<NNN>.json  # 单步提交与规则结果明细
    │           └── artifacts/                   # inline 小文件产物（<= 1 MiB）；大文件仅存 external_ref
    ├── gates/
    │   └── <stage_id>/
    │       ├── <verdict_id>.json                # [Append-Only] 每次 stage.check / confirm 产出不可变判定（waiver_ref 恒 null）
    │       └── confirmations/
    │           └── <confirmation_id>.json       # [Append-Only] 人工语义确认记录
    ├── jobs/
    │   └── <job_id>/                            # 异步作业两阶段意图、不可变句柄、版本化回执与日志
    │       ├── intent.json                      # [Phase 1 Pre-Spawn] 启动前落盘意图
    │       ├── spec.json                        # [Immutable] 启动参数与期望 evidence_id 路径
    │       ├── handle.json                      # [Immutable Once-Written] 启动初始句柄（永不就地覆写）
    │       ├── sync_r<rev>.json                 # [Append-Only Versioned] 每次状态翻转/取消/终态同步回执
    │       ├── heartbeat.json                   # job_shim 定期原子刷新
    │       ├── exit.json                        # job_shim 退出时原子写出
    │       ├── stdout.log
    │       └── stderr.log
    ├── rollbacks/
    │   └── <rollback_id>.json                   # [Append-Only] 跨段回退记录
    └── waivers/
        └── <waiver_id>.json                     # [Append-Only] Human-only 豁免记录
```

路径与存储模式约束：

- **路径安全边界**：`store.layout` 强制校验所有 `inline` 证据与 run 内相对路径经 `Path.resolve()` 后必须位于 `.axq/runs/<run_id>/` 子树内（适配脚本位于 `.axq/` 隔离树内），禁止 `..` 路径穿越与外部符号链接逃逸；`external_ref` 路径记录规范化路径与目标仓库相对路径，仅用于只读哈希复算，绝不写入目标仓库。
- **大小文件分流**：小于等于 `1 MiB` 的 JSON/YAML/文本摘要默认 `inline` 落盘到 `aNN/artifacts/`；超过阈值或模型权重/ONNX/AXModel/完整训练日志采用 `external_ref`，仅登记路径、字节数与 `sha256`。

### 7.2 单一事务提交协议：原子写、并发锁、乐观并发与幂等重放

`LocalFileRunStore.commit(run_id, expected_revision, idempotency_key, request_digest, commit_fn)` 封装全部写事务，保证**互斥并发控制、响应丢失可重放、尾部定序哈希链连续，以及断电/崩溃不产生半写 SSOT**。

```mermaid
sequenceDiagram
    participant Engine as SFLFlowEngine (01)
    participant Store as LocalFileRunStore (01)
    participant Lock as Run .lock (flock)
    participant Disk as .axq/runs/{run_id}/

    Engine->>Store: commit(expected_rev, idem_key, req_digest, plan)
    Store->>Lock: acquire LOCK_EX (timeout=10s)
    Store->>Disk: read SFLContext.json + idempotency index

    alt idem_key exists in idempotency index
        alt saved.request_digest == req_digest
            Store->>Lock: release LOCK_EX
            Store-->>Engine: replay cached EngineActionResult (replayed=True, same rev)
        else saved.request_digest != req_digest
            Store->>Lock: release LOCK_EX
            Store-->>Engine: raise idempotency_conflict
        end
    else idem_key absent or not seen
        alt expected_rev != current_ctx.revision
            Store->>Lock: release LOCK_EX
            Store-->>Engine: raise revision_conflict (include current_revision)
        else revision matches
            Store->>Disk: 1. atomic write immutable detail files (aNN/gates/sync_r{rev}/rules/waivers/prompts)
            Store->>Disk: 2. read tail (seq, event_hash) from state/journal.ndjson + append next event + fsync
            Store->>Disk: 3. atomic replace SFLContext.json (rev+1) + dir fsync
            Store->>Disk: 4. atomic write state/idempotency/{key_hash}.json (if idem_key)
            Store->>Disk: 5. best-effort atomic replace state/STATE.md (+ index.json if needed)
            Store->>Lock: release LOCK_EX
            Store-->>Engine: return committed EngineActionResult (rev+1)
        end
    end
```

关键工程决策说明：

1. **先查 `idempotency_key`，再查 `expected_revision`**：当写请求（例如 `expected_revision=14, idempotency_key="chk-01"`）在服务端成功提交至 `revision=15`，但响应在进程/管道传输途中丢失时，调用方会原样重发同一 `expected_revision=14` 与 `idempotency_key="chk-01"`。先命中幂等索引并校验 `request_digest`（由动作名 + 规范化请求参数 + 原始 `expected_revision` 计算）一致，即可无副作用原样返回首次 `revision=15` 的结果，避免误报 `revision_conflict`。若同一 `idempotency_key` 被复用于不同请求参数（`request_digest` 不等），立即拒绝返回 `idempotency_conflict`。
2. **原子替换实现（`atomic.py`）**：写同目录临时文件 `<target>.tmp.<pid>.<nonce>` → `f.flush()` → `os.fsync(f.fileno())` → `os.replace(tmp, target)` → 对父目录 `os.fsync(dir_fd)`，确保任一并发读进程只会读到完整旧版或完整新版，绝不会读到截断 JSON。
3. **尾部定序哈希链与纯审计拒收事件（`step.rejected` / `gate.strict_blocked`）落盘规则**：
   - 在持有 `.lock` 的每一次 `journal.ndjson` 追加操作（无论 `mutates_state=True` 还是 `mutates_state=False`）中，**`RunStore` 始终从 `state/journal.ndjson` 尾部读取最后一条完整事件的 `tail_seq` 与 `tail_event_hash`**，并据此构造新事件的 `seq = tail_seq + 1`、`prev_event_hash = tail_event_hash`，严禁从 `SFLContext.last_journal_seq` 推导 `seq` 或前驱哈希。
   - 纯审计事件（`step.rejected`、`gate.strict_blocked` 等）设定 `mutates_state=False` 且 `revision = ctx.revision`，仅追加写入 `journal.ndjson` + `fsync`，**不改写 `SFLContext.json`、不递增 `revision`**；紧随其后的正常写事务同样读取该尾部 `seq + 1` 与 `event_hash` 续接链条，彻底杜绝单步拒收或 `strict` 拦截后出现 `seq` 重号或哈希链断裂。
   - `SFLContext.last_journal_seq` 与 `last_event_hash` 明确记录最后一次 `mutates_state=True` 状态提交对应的事件坐标；`run.reconcile` 维度 1 先检验整份 `journal.ndjson` 的连续哈希链（涵盖全部 `mutates_state=True/False` 事件），再将最后一条 `mutates_state=True` 事件的 `revision`/`seq`/`event_hash` 与 `SFLContext` 核对。
4. **崩溃窗口与恢复矩阵**：

| 崩溃发生点 | 磁盘落盘状态 | 重启后 `run.reconcile` 识别与处置 |
| --- | --- | --- |
| 作业两阶段启动 Phase 1 后、Phase 2 提交前 | `jobs/<job_id>/intent.json` 与 `SFLContext.pending_job_intents` 已落盘，`handle.json` 尚未提交；OS 进程可能已启动或未启动 | `reconcile` 维度 5 扫描 `pending_job_intents` + `heartbeat.json`/`exit.json`/OS 进程表：若已启动则直接**接管**进 `active_jobs` 与 `handle.json`；若确认未拉起则清理意图允许重试；**未核定前禁止重启第二份作业** |
| 步骤 1 中途（写不可变明细或 `sync_r<rev>.json` 时） | 存在未被引用的孤立明细文件（含未提交的 `jobs/<job_id>/sync_r<rev>.json`）或 `.tmp.*`；`handle.json` 未被就地覆写，`journal` 与 `SFLContext` 均为旧 `rev` | SSOT 完全一致无损且作业仍干净保持未入账态；`reconcile` 报告 `orphan_temp_file` / `orphan_sync_receipt`（`warning`），不影响重新执行 `job.sync` 或继续流程 |
| 步骤 2 完成、步骤 3 前（已追加 `journal`，未替换 `SFLContext`） | `journal.ndjson` 末条完整状态事件为 `rev+1`，`SFLContext.json` 仍为 `rev` | `reconcile` 检出 `journal_ahead_of_context`，可通过 `repair_journal_tail=True` 确定性重放该尾事件前滚补齐 `SFLContext`，绝不静默丢弃 |
| 步骤 3 完成、步骤 4 前（已更新 `SFLContext`，未写幂等索引文件） | `journal.ndjson` 已包含 `idempotency_key` 与 `request_digest` | 查找幂等键未命中文件索引时，扫描 `journal.ndjson` 尾部窗口兜底重建幂等索引（`journal` 为 SSOT，索引文件仅为加速层） |
| 步骤 4 完成、步骤 5 前（未刷新 `STATE.md`） | SSOT 全部完成；`STATE.md` 停留在旧 `rev` | `reconcile` 或下一次写动作自动无损重渲染 `STATE.md`（不递增 `revision`） |

### 7.3 `state/journal.ndjson` 事件格式、哈希链与重放算法

每行是一条独立的 UTF-8 紧凑 JSON（以 `\n` 结尾），形成防篡改、防静默截断的哈希链：

```text
event_hash = sha256(canonical_json(event_without_event_hash_field))
event[k].seq == event[k-1].seq + 1                   (always derived from tail of journal.ndjson)
event[k].prev_event_hash == event[k-1].event_hash    (event[1].prev_event_hash is null)
```

标准 `event_type` 集合：

| `event_type` | `mutates_state` | 核心 `payload` 摘要 | 重放对 `SFLContext` 的折叠效果 |
| --- | --- | --- | --- |
| `run.initialized` | `True` | `baseline_summary`、`stage_order`、`stage_specs_pinned`、初始 `rule_set_snapshot` | 初始化空 `SFLContext`，`revision = 1` |
| `stage.entered` | `True` | `stage_id`、`attempt_id`、`execution_mode`、`rule_set_version`、`snapshot_refs`、前导 `op`/`job` 结果 | 递增 `attempt_counter`，打开 `aNN`，旧尝试标 `superseded`，切 `current_stage_id`（`completed+core_delivered` 激活外部段时 `run_state -> active`） |
| `stage.refreshed` | `True` | `stage_id`、`attempt_id`、`superseded_snapshot_ids`、`new_snapshot_refs` | 在当前 `open` attempt 原地标旧快照 `stale` 并挂接新 `fresh` 快照（不新开 `aNN`、不动已完成步骤与证据） |
| `step.submitted` | `True` | `step_id`、`disposition(verified\|staged)`、`evidence_refs`、`superseded_evidence_ids`、后续 `op`/`job` 结果 | 更新步骤状态（`completed` / `completed_staged`）与证据表，应用必要的 `stale` 传播 |
| `step.rejected` | `False` | `step_id`、`failed_rule_ids`、`rejected_artifact_sha256s` | 纯审计记录（尾部定序续接哈希链），**不改变 `SFLContext.revision` 与状态** |
| `job.intent_recorded` | `True` | `job_id`、`intent_key`、`stage_id`、`attempt_id`、`step_id`、`spec_path` | 登记 `SFLContext.pending_job_intents[intent_key]`（两阶段防重复启动 Phase 1） |
| `job.synced` | `True` | `job_id`、`receipt_ref(sync_r<rev>.json)`、`final_status`、`exit_code`、`unknown_resolution?`、`evidence_refs`、后续 `op`/`job` 结果 | 更新 `active_job_receipts`、移除 `active_jobs`，按终态推进或阻断步骤 |
| `job.cancelling` | `True` | `job_id`、`receipt_ref(sync_r<rev>.json)`、`signal("SIGTERM")`、`reason` | 记 `status=cancelling, synced=False`，保持 `active_jobs` 与 `awaiting_job` 阻塞 |
| `job.cancelled` | `True` | `job_id`、`receipt_ref(sync_r<rev>.json)`、`signal`、`reason` | 确认进程组退出后记 `status=cancelled, synced=True`，移除 `active_jobs` 并解除 `awaiting_job` |
| `gate.evaluated` | `True` | `verdict_id`、`checkpoint_id`、`verdict`、`rule_set_version`、`promoted_evidence_ids`、`tamper_revoked_rules?` | 更新 `active_verdict_id`/`active_verdict`、**复位 `active_verdict_stale = False`** 并清 `stale_reasons`；若脚本篡改同步置 `integrity=dirty` + 自动 `revoked` |
| `gate.confirmed` | `True` | `confirmation_id`、`new_verdict_id`、`signer`、`decisions`、`evidence_refs`、`rule_set_version` | 追加确认并更新生效 `GateVerdict(judge=signer)`，复位 `active_verdict_stale = False` |
| `gate.strict_blocked` | `False` | `stage_id`、`verdict_id`、`reason_code("GATE_STRICT_BLOCKED")`、`blocked_by` | 纯审计记录（尾部定序续接哈希链），**不修改 `SFLContext.run_state` 与 `revision`** |
| `stage.waived` | `True` | `waiver_id`、`waiver_kind`、`signer`、`channel`、`verdict_id_overridden` | 挂接 `active_waivers` 与 `active_waiver_ref`（历史 `GateVerdict.waiver_ref` 保持 `None`） |
| `stage.advanced` | `True` | `from_stage_id`、`to_stage_id`、`closed_attempt_id`、`waived_under_strict` | 结案 `aNN -> completed`，切阶段（必要时置未就绪外部段为 `external_pending`），重算 `delivery` 与 `run_state` |
| `run.core_finalized` | `True` | `finalized_core_stages`、`marked_external_pending_stages` | 未执行外部段置 `StageState.EXTERNAL_PENDING`，置 `run_state=completed`、`delivery=core_delivered` |
| `stage.retried` | `True` | `stage_id`、`closed_attempt_id`、`invalidation_diff` | 结案旧尝试，置 `pending_reenter`，应用 `stale` 传播 |
| `stage.rolled_back` | `True` | `rollback_id`、`from_stage_id`、`to_stage_id`、`invalidation_diff` | 切换 `current_stage_id -> target`，对区间内阶段/证据/快照应用 `stale` |
| `rule.registered` | `True` | `rule_id`、`stage_id`、`version`、`script_path`、`script_sha256` | 更新 `rules/adapted/manifest.json` 新增 `draft` 条目 |
| `rule.validated` | `True` | `rule_id`、`stage_id`、`version`、`new_rule_set_version` | 更新 `manifest.json` 为 `validated`，刷新 `rule_set_snapshot.json` 与阶段 `current_rule_set_version` |
| `rule.approved` | `True` | `approval_id`、`rule_id`、`stage_id`、`version`、`signer`、`new_rule_set_version`、`invalidation_diff` | 更新 `manifest.json` 为 `approved`（旧版 `superseded`）、更新 `rule_set_snapshot.json`，仅标 verdict 与快照 `stale`（不标未变物理证据） |
| `rule.revoked` | `True` | `approval_id`、`rule_id`、`stage_id`、`version`、`signer`、`reason`、`new_rule_set_version` | 更新 `manifest.json` 为 `revoked`、更新 `rule_set_snapshot.json`，触发 `rule_set_changed` 传播 |
| `integrity.tamper_detected` | `True` | `trigger_action`、`stage_id`、`tampered_evidence_ids`、`reason` | 放行前实时哈希复算失配触发防篡改升级：置 `integrity=dirty`、标受影响证据与判定失效 |
| `run.reconciled` | `True` | `resulting_integrity`、`findings_summary`、`invalidation_diff`、`adopted_job_ids`、`repaired_from_journal` | 仅在 `mode="apply"` 实际产生状态变更时写入，回写 `integrity`、意图接管、证据/作业/快照修正与 `reconcile_summary` |

重放规约：`replay_journal(events) -> SFLContext` 从首条 `run.initialized` 事件出发，依次验证全文件每条事件的 `seq == prev + 1`、`prev_event_hash` 匹配与重算 `event_hash` 一致；对全部 `mutates_state == True` 事件执行确定性 reducer `apply_event(ctx, event)`（跳过 `mutates_state == False` 纯审计事件），最终得到的 `SFLContext` 字段值必须与磁盘 `SFLContext.json` 逐字段等价。

### 7.4 `STATE.md` 派生折叠与 `run.export` / `run.resume` 存储边界

`state/STATE.md` 严格为**只写派生视图（Derived View）**，可随时删除并经 `render_state_markdown(ctx, store_ro)` 从 SSOT 无损重建。文件顶部固定携带机器可读溯源注释：

```markdown
<!-- DERIVED VIEW — DO NOT EDIT OR USE AS AUTHORITATIVE STATE -->
<!-- derived_from_run: run_20261127_yolov8n_ax650 -->
<!-- derived_from_revision: 23 -->
<!-- derived_from_event_hash: 9f4c...a81b -->

# Run Status: run_20261127_yolov8n_ax650
- Run State: `active` | Integrity: `clean` | Delivery: `in_progress` | Revision: `23`
- Target: `yolov8n` on `AX650N` (repo HEAD: `4195cbd6f19f`)
- Current Stage: `qat_training` (`S4`) | State: `awaiting_check` | Attempt: `a01` (`open`)

## Stage Progress
| Alias | Stage ID | Kind | State | Active Attempt | Verdict | Waiver | Stale |
| --- | --- | --- | --- | --- | --- | --- | --- |
...

## Active Jobs & Blockers
...

## Recommended Next Actions
1. `stage.check(stage_id="qat_training", expected_revision=23)` — All subflows completed; run stage gate.
```

- **`run.export`**：严格只读；打包 `SFLContext.json`、`state/journal.ndjson`、`state/STATE.md`、`context/`、`rules/`、`gates/`、`waivers/`、`rollbacks/`、`prompts/`、`knowledge/` 与各 `aNN/` 元数据及 `inline` 小文件，并生成 `external_refs_manifest.json`（大文件仅导出路径、字节数与 `sha256`，不拷贝权重/模型二进制）。
- **`run.resume`**：非 `dry_run` 时必填 `expected_revision`；内部调用 `run.reconcile(mode="apply")` 核验磁盘完整性（仅当实际产生 SSOT 状态变更时 `revision + 1`），无损刷新 `STATE.md` 与 `.axq/index.json`，确保换 Agent 接手时无需对话历史即可依据 `next_actions` 续跑。

### 7.5 四类重试粒度、唯一 6 维指纹与精细 `stale` 失效传播算法

为彻底消除“重试”与“上游/规则/模板改动”在跨阶段协同中的歧义，引擎将 4 类重试粒度（对齐总览 §4.2）与规则/脚本/基线变更统一纳入单一失效传播框架 `propagate_invalidation(ctx, trigger)`，并统一委托 `04` 的 `PromptAssembler.compute_deps_fingerprint()` 判定快照新鲜度：

```mermaid
flowchart TD
    T1["1. Step Syntax Rejected (submit_step fail)"] -->|"no formal evidence"| NoStale["No stale propagation, same aNN, tail-seq journal step.rejected only"]
    T2["2. Accepted Step Rerun (replace_accepted=True, same aNN)"] -->|"BFS over depends_on + inputs/outputs"| IntraStep["Downstream steps in aNN, stage verdict and dependent snapshots become stale"]
    IntraStep -->|"ONLY if cross-stage consumed artifact content changed"| DownStage["Consuming downstream stages become stale"]
    T3["3. Whole-Stage Retry (stage.update retry)"] -->|"mark stage pending_reenter"| StageInv["Stage verdict becomes stale, prior aNN becomes superseded on next enter"]
    StageInv --> DownStage
    T4["4. Cross-Stage Rollback (stage.update rollback target)"] -->|"append Rollback record"| RangeInv["All executed stages from target onward become stale, target becomes pending_reenter"]
    T5["5. RuleSet Change (rule.approve / rule.revoke)"] -->|"mark_evidence=False for source and downstream"| RuleInv["Affected and downstream verdicts + snapshots become stale; unchanged physical evidence stays verified"]
    RuleInv --> InPlaceCheck["Closed stages allow read-only in-place stage.check; open attempt uses stage.refresh"]
    DownStage --> MarkAll["Downstream EvidenceRef, Verdict and SnapshotRef marked stale"]
```

五类触发源影响矩阵：

| 触发源 | 作用范围 | 是否新开 `aNN` | 旧记录保留方式 | 下游 `stale` 传播集合 | 快照重装配与复验入口 |
| --- | --- | --- | --- | --- | --- |
| 1. 单步语法拒收重交 | 当前未接纳单步 | **否**（沿用 `aNN`） | 尾部定序记 `step.rejected(mutates_state=False)`，`rev` 不变 | 无 | 无需重装配 |
| 2. 已接纳单步段内重跑（须 `replace_accepted=True`） | 当前段内该单步及依赖步 | **否**（沿用 `aNN`，追加新 `EvidenceRef`） | 旧 `EvidenceRef` 标 `superseded_by`，不改写原文件 | 沿有效 `depends_on`（含 `inputs`/`outputs` 自动推导边）标本段后续依赖步骤、本段 `active_verdict` 与依赖快照为 `stale`；**仅当跨段消费的产物内容真正发生变化（`new_sha256 != old_sha256`）时才向下游消费段传播** | 同事务在进入下一任务组时装配新快照，或由 `stage.refresh` 在当前 `aNN` 原地刷新 |
| 3. 整段换尝试重试（`retry`） | 当前整个阶段 | **是**（`update` 置 `pending_reenter`，下次 `stage.enter` 唯一开启 `aNN+1`） | 旧 `aNN/` 目录冻结不删，经事件投影标 `superseded` | 当前段 verdict 与快照标 `stale`；所有位于其后的已执行下游段、证据、verdict 与快照标 `stale` | 下次 `stage.enter` 强制重装配新 `aNN+1` 快照 |
| 4. 跨段回退（`rollback, target`） | `[target, current]` 及之后已执行段 | **是**（回到 `target` 后由 `stage.enter` 开启 `target` 的 `aNN+1`） | 追加 `rollbacks/`；沿途全部历史 `aNN/` 保留冻结 | `[target, current]`（含 `target` 自身判定）及后续已执行段的生效证据（`freshness=stale`）、verdict 与快照统标 `stale`；`target` 置 `pending_reenter` | 回到 `target` 后由 `stage.enter` 开启新 `aNN` 并逐段重装配 |
| 5. 规则升级/审批锁盘（`rule.approve` / `rule.revoke`）或模板/语料/`baseline_files_sha256` 变更 | 挂载该规则的阶段及其下游已执行段 | **否**（保留原 `aNN` 与冻结物理证据） | 原 `GateVerdict` 文件保留不可变，追加新 `rule_set_snapshot.json` | 仅标受影响阶段与下游段的 **`active_verdict_stale=True` 与依赖 `SnapshotRef.freshness=stale`**，**绝不把未变动的物理证据标为 `stale`**（注：裸 `target_repo_git_head` 与 `user_notes` 变化不触发失效） | `open` 尝试通过 `stage.refresh` 原地刷新快照；**已结案历史段（`completed` + `active_verdict_stale=True` + `clean`）直接执行只读原地 `stage.check` 复用原物理证据复验**；stale 快照仅阻断 `stage.next`，不阻断已通过 `stage.check` 的 `advance` |

#### 唯一 `deps_fingerprint` 6 维公式委托规范

引擎不再另行维护独立的指纹公式，在 `stage.enter`、`stage.refresh`、`stage.next` 实时核验以及 `run.reconcile` 维度 6 中**统一调用 `04` 实现的 `PromptAssemblerProtocol.compute_deps_fingerprint()`**（唯一 6 维 Canonical JSON + SHA-256 公式）：

1. **`stage_spec_digest`**：阶段静态规格规范化摘要（含 `stage_id`、`task_group_id`、`spec_version`、步骤/产物/回退/模板引用）；
2. **`template_sha256`**：静态 Prompt 模板正文 + 基础布局模板的 SHA-256；
3. **`rules_digest`**：当前阶段 `rule_set_version`（来自 `rules/rule_set_snapshot.json`）及挂载规则的 `rule_id` / `approval_status` / `script_sha256` 摘要；
4. **`corpus_version`**：本地双形态知识库语料版本；
5. **`context_baseline_digest`**：由 `target_chip`、`model_domain`、`model_name`、`accuracy_target`、`eval_protocol_summary` 与 **`baseline_files_sha256`** 规范化计算；**明确剔除裸 `target_repo_git_head` 与请求级备注字段**，避免 Agent 在目标仓库常规提交代码或修改请求备注时触发无意义全局快照失效；
6. **`upstream_evidence_digests`**：本段依赖的上游有效阶段证据及同 `aNN` 内已接纳前置步骤证据的 `(stage_id, evidence_id, attempt_id, sha256)` 排序数组。

核心失效传播算法伪代码：

```python
class InvalidationTrigger(StrictModel):
    kind: Literal["step_rerun", "stage_retry", "stage_rollback", "rule_set_changed", "baseline_changed"]
    source_stage_id: SnakeCaseId
    source_step_id: SnakeCaseId | None = None
    target_stage_id: SnakeCaseId | None = None
    changed_evidence_ids: list[str] = Field(default_factory=list)
    content_changed: bool = True
    reason: str


class InvalidationDiff(StrictModel):
    affected_stages: list[SnakeCaseId] = Field(default_factory=list)
    stale_steps: list[tuple[SnakeCaseId, SnakeCaseId]] = Field(default_factory=list)
    stale_evidence_ids: list[str] = Field(default_factory=list)
    stale_snapshot_ids: list[str] = Field(default_factory=list)
    stale_verdict_stages: list[SnakeCaseId] = Field(default_factory=list)


def propagate_invalidation(
    ctx: SFLContext,
    specs: dict[SnakeCaseId, StageSpec],
    attempts_by_stage: dict[SnakeCaseId, Attempt],
    trigger: InvalidationTrigger,
) -> InvalidationDiff:
    """Deterministic invalidation propagation across intra-stage DAG and downstream stages."""
    diff = InvalidationDiff()
    order = ctx.stage_order

    def mark_stage_downstream_stale(stage_id: SnakeCaseId, reason: str, mark_evidence: bool = True) -> None:
        rt = ctx.stages[stage_id]
        if rt.stage_state in (StageState.NOT_STARTED, StageState.EXTERNAL_PENDING):
            return
        if stage_id not in diff.affected_stages:
            diff.affected_stages.append(stage_id)
        if rt.active_verdict_id:
            rt.active_verdict_stale = True
            if stage_id not in diff.stale_verdict_stages:
                diff.stale_verdict_stages.append(stage_id)
        if rt.stage_state not in (StageState.PENDING_REENTER,):
            rt.stage_state = StageState.STALE
        if reason not in rt.stale_reasons:
            rt.stale_reasons.append(reason)
        att = attempts_by_stage.get(stage_id)
        if att is not None:
            att.stale = True
            if reason not in att.stale_reasons:
                att.stale_reasons.append(reason)
            if mark_evidence:
                for ev in att.evidence_refs.values():
                    if ev.freshness in (EvidenceFreshness.VERIFIED, EvidenceFreshness.STAGED):
                        ev.freshness = EvidenceFreshness.STALE
                        diff.stale_evidence_ids.append(ev.evidence_id)
            for snap in att.snapshot_refs:
                if snap.freshness == SnapshotFreshness.FRESH:
                    snap.freshness = SnapshotFreshness.STALE
                    diff.stale_snapshot_ids.append(snap.snapshot_id)

    if trigger.kind == "step_rerun":
        stage_id = trigger.source_stage_id
        spec = specs[stage_id]
        att = attempts_by_stage[stage_id]
        # 1. BFS over effective depends_on (explicit + auto-derived inputs/outputs producer-consumer edges)
        queue = [trigger.source_step_id]
        visited = set()
        while queue:
            cur = queue.pop(0)
            for s in spec.subflows:
                if cur in s.depends_on and s.step_id not in visited:
                    visited.add(s.step_id)
                    queue.append(s.step_id)
                    rec = att.step_records[s.step_id]
                    if rec.status in (StepStatus.COMPLETED, StepStatus.COMPLETED_STAGED):
                        rec.status = StepStatus.STALE
                        rec.stale_reason = trigger.reason
                        diff.stale_steps.append((stage_id, s.step_id))
                        for eid in rec.active_evidence_ids:
                            if eid in att.evidence_refs:
                                att.evidence_refs[eid].freshness = EvidenceFreshness.STALE
                                diff.stale_evidence_ids.append(eid)
        # 2. Invalidate current stage verdict & dependent snapshots
        if ctx.stages[stage_id].active_verdict_id:
            ctx.stages[stage_id].active_verdict_stale = True
            diff.stale_verdict_stages.append(stage_id)
        for snap in att.snapshot_refs:
            if snap.freshness == SnapshotFreshness.FRESH:
                snap.freshness = SnapshotFreshness.STALE
                diff.stale_snapshot_ids.append(snap.snapshot_id)
        # 3. Propagate downstream ONLY if cross-stage consumed artifact content actually changed
        if trigger.content_changed and trigger.changed_evidence_ids:
            cross_consumers = _resolve_explicit_downstream_consumers(order, spec, trigger.changed_evidence_ids)
            for ds in cross_consumers:
                mark_stage_downstream_stale(ds, f"upstream_step_rerun:{stage_id}.{trigger.source_step_id}")

    elif trigger.kind == "stage_retry":
        idx = order.index(trigger.source_stage_id)
        mark_stage_downstream_stale(trigger.source_stage_id, trigger.reason, mark_evidence=False)
        ctx.stages[trigger.source_stage_id].stage_state = StageState.PENDING_REENTER
        for ds in order[idx + 1 :]:
            mark_stage_downstream_stale(ds, f"upstream_stage_retry:{trigger.source_stage_id}")

    elif trigger.kind == "stage_rollback":
        target_idx = order.index(trigger.target_stage_id)
        for ds in order[target_idx:]:
            mark_stage_downstream_stale(ds, f"rollback_to:{trigger.target_stage_id}")
        ctx.stages[trigger.target_stage_id].stage_state = StageState.PENDING_REENTER

    elif trigger.kind == "rule_set_changed":
        idx = order.index(trigger.source_stage_id)
        # Never mark unchanged physical EvidenceRefs as stale on rule_set_changed;
        # invalidate verdicts & snapshots so intact artifacts can be re-verified in place via stage.check
        mark_stage_downstream_stale(trigger.source_stage_id, trigger.reason, mark_evidence=False)
        for ds in order[idx + 1 :]:
            mark_stage_downstream_stale(
                ds,
                f"upstream_rule_set_changed:{trigger.source_stage_id}",
                mark_evidence=False,
            )

    elif trigger.kind == "baseline_changed":
        # Triggered ONLY by baseline_files_sha256 mutations (never bare target_repo_git_head)
        for st_id in order:
            att = attempts_by_stage.get(st_id)
            if att:
                for snap in att.snapshot_refs:
                    if snap.freshness == SnapshotFreshness.FRESH:
                        snap.freshness = SnapshotFreshness.STALE
                        diff.stale_snapshot_ids.append(snap.snapshot_id)

    return diff
```

## 8. 四类贯通运行场景的引擎与存储端到端演进示例

以下四类场景严格对齐总览 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md#L202-L212) §5.5，展示从请求入参到 `SFLContext`、`Attempt`、`GateVerdict`、`journal.ndjson` 与磁盘落盘文件的精确演进轨迹。

### 8.1 场景一：缺证 / 待人审分支（`undetermined` → 补证、`stage.confirm`、`strict` 纯拒绝与 Human-only `stage.waive`）

假设当前处于 `quantizability_audit`（`S1`，`attempt_id=a01`，初始 `revision=6`，`run_state=active`，`integrity=clean`），该段必选步骤均已提交完成（注：若必选步骤尚未提交就调 `stage.check`，则直接拒并返回 `STATE_REQUIRED_STEPS_INCOMPLETE`，不产 verdict），但登记证据 `ev_s1_rewrite_diff` 事后在磁盘缺失；本段包含语法规则 `syn.builtin.quantizability_op_coverage` 与必选语义规则 `sem.stage.quantizability_audit.rewrite_rationale`（`confirmation_policy="always_human"`）。

| 步序 | 调用方与动作 | 引擎决策逻辑 | `SFLContext` 变更（`rev` / 状态） | `journal.ndjson` 追加事件（尾部定序） | 落盘明细文件增量 |
| --- | --- | --- | --- | --- | --- |
| 1 | Agent → `stage.check("quantizability_audit", expected_revision=6)` | 必选步骤均已完成；按 `required_evidence_ids` 核验发现 `ev_s1_rewrite_diff` 磁盘缺失（非短路执行其余语法规则全过），且语义项未确认 → `verdict = undetermined` | `rev: 6 -> 7`<br>`stage_state: awaiting_check -> awaiting_confirm`<br>`active_verdict: undetermined` | `seq=9, rev=7, mutates_state=True, gate.evaluated(verdict=undetermined)` | 新增 `gates/quantizability_audit/vrd_001.json`（`waiver_ref=None`）；刷新 `SFLContext.json`、`STATE.md` |
| 2 | Agent 在本地补全 `ev_s1_rewrite_diff` 后调用 `stage.submit_step(..., replace_accepted=True, expected_revision=7)` | 单步语法检查通过，登记 `ev_s1_rewrite_diff(verified)`，驱动至 `ready_for_stage_check` | `rev: 7 -> 8`<br>`stage_state: awaiting_confirm -> awaiting_check` | `seq=10, rev=8, mutates_state=True, step.submitted` | 新增 `a01/artifacts/rewrite_diff.json`、`a01/steps/...` |
| 3 | Agent → `stage.check("quantizability_audit", expected_revision=8)` | 精确 `required_evidence_ids` 与全部 `step`+`stage` 语法规则全 `pass`；语义规则 `sem.stage.quantizability_audit.rewrite_rationale` 仍无 `ConfirmationRecord` → `verdict = undetermined` | `rev: 8 -> 9`<br>`stage_state: awaiting_check -> awaiting_confirm`<br>`active_verdict_id: vrd_002` | `seq=11, rev=9, mutates_state=True, gate.evaluated(verdict=undetermined)` | 追加 `gates/quantizability_audit/vrd_002.json`（保留 `vrd_001.json` 不删，`waiver_ref=None`） |
| 4A（常规分支） | Human → `stage.confirm(signer="human:alice", decisions=[{"rule_id": "sem.stage.quantizability_audit.rewrite_rationale", "decision": "pass", "comment": "ok"}], evidence_refs={...}, rule_set_version="rsv1:...", expected_revision=9)` | 校验 `rule_set_version` 同时等于当前生效版本与 `vrd_002.rule_set_version`；事务内**实时复算全部绑定证据磁盘 SHA-256** 一致 → 落盘确认并重算新 verdict：`verdict = pass, judge = "human:alice"`（严禁再拼前缀） | `rev: 9 -> 10`<br>`stage_state: awaiting_confirm -> passed`<br>`active_verdict_id: vrd_003(pass)` | `seq=12, rev=10, mutates_state=True, gate.confirmed` | 追加 `confirmations/cfm_001.json` 与 `vrd_003.json`；随后 `stage.update("advance", strict=True, expected_revision=10)` 复算证据磁盘哈希通过后（`rev -> 11`）推进至 `S2` |
| 4B-1（异常对比：MCP 越权豁免） | Agent（`channel="mcp"`）→ `stage.waive(...)` | 引擎与 `02` 双重通道校验拦截：`channel == "mcp"` → 拒绝返回 `AUTH_WAIVE_CHANNEL_FORBIDDEN` | **无变化**（`rev` 保持 `9`） | 无状态事件 | 无落盘 |
| 4B-2（异常对比：无豁免 `--strict` 强推） | CI → `stage.update("advance", strict=True, expected_revision=9)` | `verdict == undetermined` 且无 `Waiver`；`strict=True` 返回 `ok=false`、`GATE_STRICT_BLOCKED`，**不修改 `run_state`、不递增 `revision`** | **无变化**（`rev` 保持 `9`，`run_state` 保持 `active`） | `seq=12, rev=9, mutates_state=False, gate.strict_blocked`（从尾部定序续接哈希链） | 不修改 `SFLContext.json` 与 `STATE.md` |
| 4B-3（异常对比：Human CLI 豁免放行） | Human（`channel="cli"`）沿用拒绝前版本调用 `stage.waive(waiver_kind="override_undetermined", signer="human:alice", reason="...", evidence_refs={...}, expected_revision=9)`，再调 `stage.update("advance", strict=True, expected_revision=10)` | `waive` 校验 `evidence_refs` 实时哈希一致且 `freshness != stale`，仅追加 `Waiver` 并挂接 `active_waiver_ref`（**`vrd_002.json` 永久保持 `undetermined` 且 `waiver_ref=None`**）；`advance` 复算证据哈希与豁免有效后放行 | `rev: 9 -> 10 -> 11`<br>`S1.stage_state: waived`<br>`current_stage_id: quant_config_design` | `seq=13, rev=10, mutates_state=True, stage.waived`<br>`seq=14, rev=11, mutates_state=True, stage.advanced(waived_under_strict=True)` | 新增 `waivers/wvr_001.json`；`a01` 结案为 `completed`；未修改 `vrd_002.json` |

### 8.2 场景二：判定已返回、推进前中断恢复与 `idempotency_key` 幂等重放

假设处于 `ptq_baseline`（`S3`，`attempt_id=a01`，初始 `revision=14`），`S3` 的 `on_fail` 规则 `syn.builtin.ptq_drop_limit`（`priority=10`）指向回退目标 `quant_config_design`（`S2`）。

| 步序 | 调用方与事件 | 引擎与 Run Store 行为 | `SFLContext` 变更（`rev` / 状态） | `journal.ndjson` 与幂等索引 |
| --- | --- | --- | --- | --- |
| 1 | Agent A → `stage.check("ptq_baseline", expected_revision=14, idempotency_key="chk-s3-a01-01")`；服务端提交后响应在传输层丢失、会话断开 | `stage.check` 判定精度掉点超阈值 → `verdict = fail`（`vrd_008`）；按崩溃安全顺序写明细 → 尾部定序追加 `journal` → 原子替换 `SFLContext(rev=15)` → 写 `state/idempotency/<hash>.json` → 刷新 `STATE.md` | `rev: 14 -> 15`<br>`S3.stage_state: failed`<br>`S3.active_verdict: fail` | `seq=21, rev=15, gate.evaluated(idempotency_key="chk-s3-a01-01")`；幂等索引缓存完整响应 |
| 2 | 超时重试逻辑原样重发：`stage.check("ptq_baseline", expected_revision=14, idempotency_key="chk-s3-a01-01")` | `RunStore.commit` 持锁后**优先查找幂等索引**，命中且 `request_digest` 一致 → 跳过 `expected_revision` 冲突报错与规则重跑，原样返回 `rev=15` 的 `GateVerdict(fail)`（`replayed=True`） | **无变化**（`rev` 保持 `15`） | 无新事件写入，不重复递增 `revision` |
| 3 | Agent B（全新会话、无对话历史）接手 → `run.status()` + `run.reconcile(mode="apply", expected_revision=15)` | `run.status` 只读返回 `rev=15, S3=failed, next_actions=[stage.update(rollback, target="quant_config_design")]`；`run.reconcile` 核验六维全部一致且零 SSOT 状态变更（`state_mutated=False`），**不递增 `revision`** | **无变化**（`rev` 保持 `15`，`integrity: clean`） | 无新状态事件（更新只读报告 `state/reconcile_latest.json`） |
| 4 | Agent B → `stage.update(action="rollback", target_stage_id="quant_config_design", reason="ptq_drop_exceeded", expected_revision=15)` | 落盘 `rollbacks/rbk_001.json`；结案 `S3/a01 -> failed`；将 `[S2, S3]`（含 `S2` 自身判定）证据与快照标 `stale`；`current_stage_id -> quant_config_design` 并置 `pending_reenter`（**不创建 `S2/a02`**） | `rev: 15 -> 16`<br>`current_stage_id: quant_config_design`<br>`S2.stage_state: pending_reenter` | `seq=22, rev=16, stage.rolled_back(to=quant_config_design)` |

### 8.3 场景三：长作业两阶段启动、跨会话接手与版本化终态入账

假设处于 `qat_training`（`S4`，`attempt_id=a01`，初始 `revision=21`），其 `subflows` 顺序为：`prepare_train_cfg`（`agent`）→ `run_qat_train`（`job`）→ `summarize_ckpt_metrics`（`op`）。

| 步序 | 会话与动作 | 引擎与 Job Manager 行为 | `SFLContext` 变更（`rev` / 状态） | 磁盘与作业状态变化 |
| --- | --- | --- | --- | --- |
| 1 | 会话 A → `stage.submit_step("prepare_train_cfg", artifacts=[...], expected_revision=21)` | 持锁校验版本后单步语法通过 → 进入 `drive_to_next_block()` 遇 `run_qat_train(exec_mode=job)` → **Phase 1 先落盘 `jobs/job_004/intent.json`、`spec.json` 与 `pending_job_intents`** → **Phase 2 `launch_detached` 拉起 `job_shim`**（采集 `pid`/`pgid`/`process_create_time`）→ 一次性写入不可变 `jobs/job_004/handle.json(running)`、清除 `pending_job_intents`、登记 `active_jobs` 并原子提交 | `rev: 21 -> 22`<br>`S4.stage_state: active -> awaiting_job`<br>`active_jobs: {"job_004": "qat_training"}` | 写 `jobs/job_004/intent.json`、`spec.json`、不可变 `handle.json`；追加 `step.submitted` |
| 2 | 会话 A 退出；训练进程在后台继续运行，`job_shim` 周期刷新 `heartbeat.json` | MCP 进程退出不影响独立进程组中的训练作业 | 无变化（`rev=22`） | `jobs/job_004/heartbeat.json`、`stdout.log` 持续更新 |
| 3 | 会话 B 启动 → `run.status()` → `job.status("job_004")`（若误在运行中提前调用 `job.sync("job_004", expected_revision=22)`） | `job.status` 严格只读返回 `live_status="running", needs_sync=False`；若提前调用 `job.sync`，引擎拒绝并返回 **`ok=false` + `JOB_STILL_RUNNING`（`rev` 保持 `22`）** | **绝不变**（`rev=22`） | 无任何 SSOT 写入 |
| 4 | 训练正常结束，`job_shim` 原子写出 `exit.json(exit_code=0)`；会话 B → `job.status("job_004")` | 只读探测发现 `exit.json` 且尚未有已提交终态 `sync_r*.json` → 返回 `live_status="succeeded", needs_sync=True`，`next_actions` 提示 `job.sync("job_004", expected_revision=22)` | **绝不变**（`rev=22`） | `jobs/job_004/exit.json` 存在 |
| 5 | 会话 B → `job.sync("job_004", expected_revision=22, idempotency_key="sync-job-004")` | 持锁复核 `exit.json(0)` → 按 `spec.json` 复算最优权重（`external_ref`）与训练曲线哈希并跑通单步语法规则 → 写入**不可变版本化回执 `jobs/job_004/sync_r23.json(succeeded, synced=True)`**（不覆写 `handle.json`）→ 更新 `active_job_receipts`、移除 `active_jobs` → **同事务内续跑 `drive_to_next_block()`** 执行内置 `summarize_ckpt_metrics(op)` 停在 `ready_for_stage_check` → 单次原子提交 | `rev: 22 -> 23`<br>`S4.stage_state: awaiting_job -> awaiting_check`<br>`active_jobs: {}`<br>`active_job_receipts: {"job_004": "jobs/job_004/sync_r23.json"}` | 新增不可变 `jobs/job_004/sync_r23.json`（保留原 `handle.json`）；登记权重 `EvidenceRef(external_ref, verified)` 与汇总产物；追加 `job.synced` |

### 8.4 场景四：单步重提 vs 整段回退与规则升级原地复验 / 脚本篡改拦截

本场景以三组对照展示四类重试粒度、规则审批升级（`rule.approve` + 已结案原地 `stage.check`）与已审批脚本篡改在状态机与存储侧的精确差异：

| 子场景 | 触发动作 | `Attempt (aNN)` 变化 | `revision` 与 `journal`（尾部定序） | `stale` 传播范围与后续动作 |
| --- | --- | --- | --- | --- |
| **4A：单步语法拒收就地重提** | 在 `quant_config_design`（`S2`, `a01`, `rev=10`, 尾事件 `seq=30`）提交含非法位宽枚举的配置：`stage.submit_step("write_quant_cfg", expected_revision=10)` | **不变**（沿用 `a01`） | `rev` **保持 `10`**；尾部定序追加 `seq=31, rev=10, step.rejected(mutates_state=False)`；Agent 修正后以 `expected_revision=10` 重提通过时从尾部续接 `seq=32, rev=11`，哈希链完全连续 | **无任何 `stale` 传播**；无重号、无链断 |
| **4B：回退 `S2` 修改量化配置触发下游失效** | `S2(a01)`、`S3(a01)`、`S4(a01)` 均已执行（`rev=24`）；因 `S4` 掉点执行 `stage.update("rollback", target_stage_id="quant_config_design", reason="...", expected_revision=24)`，随后调用 `stage.enter("quant_config_design", expected_revision=25)` | `rollback` 阶段**不创建 `a02`**，仅将 `S2` 置 `pending_reenter`；直到 `stage.enter` 才唯一开启 **`S2/a02(open)`** 并将 `S2/a01` 投影标 `superseded` | `rev: 24 -> 25`（`stage.rolled_back` + `rollbacks/rbk_002.json`）<br>`rev: 25 -> 26`（`stage.entered` 打开 `S2/a02`） | `S2`（含自身判定）、`S3`、`S4` 原证据均标 `EvidenceFreshness.STALE`、原 `GateVerdict` 标 `active_verdict_stale=True`、Prompt 与 KB `SnapshotRef` 均标 `SnapshotFreshness.STALE`；`S2/a01`、`S3/a01`、`S4/a01` 物理目录全部冻结保留不删；`stage.enter("quant_config_design")` 时调用 `04` 6 维公式重装配 `S2/a02` 新快照 |
| **4C：规则审批升级（原地复验）vs 脚本篡改（当次 `dirty`）** | `quant_onnx_export`（`S5`, `a01` 已结案 `completed`, `vrd_012`, `rsv1:aaaa...`）已推进到 `S6`（`rev=31`）：<br>① **合法升级**：Human 通过 CLI 调 `rule.approve` 将 `S5` 适配脚本 `v1 -> v2` 锁盘（更新 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json`，版本号变为 `rsv1:bbbb...`）；<br>② **非法篡改对比**：外部私改磁盘上已审批 `v2.py` 字节后执行 `stage.check` | ① 合法升级：**不变**（保留冻结的 `S5/a01` 目录，允许直接原地只读复验，不强制重跑导出）；<br>② 篡改：阻断执行 | ① `rule.approve`：`rev: 31 -> 32`（`rule.approved`）；随后对已结案 `S5` 执行原地只读 `stage.check("quant_onnx_export", expected_revision=32)`：`rev: 32 -> 33` 追加 `vrd_013(rsv1:bbbb...)` 并**复位 `active_verdict_stale = False`**；<br>② 篡改时 `stage.check` **当次事务直接落盘 `verdict=fail` + `integrity=dirty` + 自动 `revoked` + `GATE_SCRIPT_HASH_MISMATCH`** | ① `rule_set_changed` 传播仅标 `S5`/`S6` 的 `active_verdict_stale=True` 与依赖 `SnapshotRef` 为 `stale`，**绝不把未变动的物理证据标为 `stale`**；`S5/a01` 复用原 `verified` 证据通过原地 `stage.check` 即可解除 `S5` 过期，若 `S6` 仍在执行则通过 `stage.refresh` 原地刷新快照；<br>② 篡改触发 `dirty` 且禁止 `stage.waive`，须处置吊销脚本并修复经 `run.reconcile` 零 `error` 后恢复 `clean` |

## 9. 未验证项

- 本专题全部 Pydantic v2 模型、包目录布局、混合注册加载器（含 `inputs`/`outputs` DAG 自动推导与 Additive-Only 超集校验）、状态迁移表（全量 23 工具）、调度循环（含 `external_intake` 与两阶段 `JobIntent`）、单事务原子提交协议（尾部定序 `journal` 与版本化 `sync_r<rev>.json`）、失效传播与六维 `run.reconcile` 算法均为设计提议，尚未在远端开发主机 `devhost:~/workspace/axera-qat-mcp` 编写源码并执行单元测试、并发锁竞争测试与进程强杀崩溃恢复测试。
- POSIX `fcntl.flock` 在远端实际文件系统（本地盘 vs NFS/网络挂载盘）上的独占锁语义，两阶段 `JobIntent` 崩溃接管流程，以及 `job_shim` 在跨会话脱离后对子进程树清理（`pgid` 信号传递、`cancelling` 等待窗口）与 OS `process_create_time` 防 PID 复用的实测行为尚未验证。
- `inline` 与 `external_ref` 的 `1 MiB` 默认分界阈值、`heartbeat.json` 默认 `300s` 失活阈值、`job.cancel` 默认 `5s` 优雅退出窗口及 `.lock` 默认 `10s` 等待超时均为初始设计参数，需待与真实 `QAT.axera` / `QAT.Ultralytics` 长耗时训练作业联调后微调。
- 本专题暴露的 `EngineActionResult`、`StepHandlerProtocol`、`JobAdapterProtocol`、`RuleHandlerProtocol`、`AdaptedScriptRunnerProtocol` 与 `PromptAssemblerProtocol`（含 `04` 唯一 6 维 `compute_deps_fingerprint`）尚未与 `02`–`05` 其余四份专题详设对应的源码实现进行联合类型检查（`mypy`/`pyright`）与端到端联调。

### 2026-11-30 实施复核

已在 `devhost` 跑通声明式作业调度、单次写入中的输入读取，以及跨会话接手。针对回退，实际从 S6 返回 S2，独立复算的 60 项历史文件和引用保持原哈希。完整哈希链、公共乐观锁及六维自动刷新列于推进计划的后续范围。[设计符合性与实测证据](../../analysis/01_axera-qat-mcp_design-conformance.md)
