# axera-qat-mcp 接口与服务层详细设计

> 本文档位于 `docs/design/details/`，对应 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md) §1.1 规划的 `02` 专题详设，上承 [00_axera-qat-mcp_requirements.md](../00_axera-qat-mcp_requirements.md)、[01_axera-qat-mcp_architecture.md](../01_axera-qat-mcp_architecture.md) 与 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md)（v1 合稿冻结基线）。
>
> **本文档负责范围**：`Python Service API` 进程内服务入口、`MCP Server` 与 `CLI (ax_qat)` 轻量接口适配层、通道标识注入与通道权限校验、统一 `ServiceResponse` / `ErrorDetail` 信封协议、全量 **23 个** `<resource>.<action>` 工具规范（22 核心 + 1 可选 `kb.search`）、权威分层错误码闭集、`JSON Schema` 导出约定及 `CLI (ax_qat)` 子命令与退出码规范。
>
> **本文档明确不越界编写**：状态机内部流转与原子持久化实现（归属 `01`）、AXERA QAT 默认 10 段业务规格与产物清单（归属 `03`）、本地双形态知识库检索与 Prompt 装配逻辑（归属 `04`）、具体语法/语义 Gate 规则求值与 LLM 生成项目适配检查脚本执行沙箱（归属 `05`）。
>
> **内容性质声明**：当前远端源码仓库尚未建仓（见 `AGENTS.md` §10），本文档全部模型定义、接口签名、错误码枚举与 CLI 约定均为**设计提议**；涉及 AXERA QAT 工具链与产物的示例口径引自 [00_axera-qat_repository-survey.md](../../analysis/00_axera-qat_repository-survey.md) 已核实记录，具体源码路径与提交号待远端建仓后补充。

## 1. 接口适配层与 `Python Service API` 架构

### 1.1 分层结构与进程内复用原则

依据 [01_axera-qat-mcp_architecture.md](../01_axera-qat-mcp_architecture.md) §2 与 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md) §2，`MCP Server`（面向 AI Agents）与 `CLI (ax_qat)`（面向人工终端与 CI 流水线）均为**轻量接口**适配层，在单一 Python 进程内直接复用同一套 `Python Service API`，禁止由 `MCP Server` 通过子进程调用 `CLI`：

1. **避免协议与类型失真**：进程内直接传递 Pydantic v2 强类型请求/响应模型，消除命令行参数拼接、引号转义与 stderr 污染导致的结构化错误丢失。
2. **单一校验与授权收口**：入参校验、通道权限校验、`idempotency_key` 与 `expected_revision` 透传、`--strict` 请求上下文装配、异常到 `ServiceResponse` 的统一折叠均收敛在 `Python Service API` 内完成；适配层不包含业务状态机逻辑，也不绕过 `Python Service API` 直接访问 `Run Store`。
3. **单一事务提交边界**：`Python Service API` 仅将写操作委托给 `SFL Flow Engine`（`01`），由 `SFL Flow Engine` 作为唯一事务提交者经 `Run Store` 原子落盘；只读查询接口（`env.doctor`、`run.status`、`run.export`、`stage.next`、`job.status`、`rule.list`、`kb.search`）保证不触发内置 `op`、不修改 `revision`、不改变任何 SSOT 状态。

```mermaid
flowchart LR
    subgraph Callers["External Callers"]
        Agent["AI Agents"]
        HumanCI["Human / CI"]
        PyUser["Python Callers"]
    end

    subgraph Adapters["Interface Adapters (02)"]
        MCP["MCP Server (stdio / JSON-RPC)"]
        CLI["CLI (ax_qat)"]
    end

    subgraph ServiceAPI["Python Service API (02)"]
        Ctx["CallContext Injector (channel / actor / strict)"]
        Val["Pydantic v2 Validator"]
        Auth["Channel Auth Guard"]
        Wrap["ServiceResponse Envelope and Error Mapper"]
    end

    subgraph Downstream["Core Service and Read Delegates (01 / 04)"]
        Engine["SFL Flow Engine (01 Single Committer)"]
        ReadQuery["Read-Only Queries (RunStore / JobProbe / EnvProbe / RuleManifest / KB)"]
    end

    Agent -->|"MCP tools/call"| MCP
    HumanCI -->|"Shell / argv"| CLI
    MCP -->|"inject channel=mcp"| Ctx
    CLI -->|"inject channel=cli"| Ctx
    PyUser -->|"inject channel=python"| Ctx
    Ctx --> Val
    Val --> Auth
    Auth -->|"write actions"| Engine
    Auth -->|"read-only queries"| ReadQuery
    Engine --> Wrap
    ReadQuery --> Wrap
    Wrap -->|"JSON + structuredContent"| MCP
    Wrap -->|"stdout JSON / Table + exit code"| CLI
    Wrap -->|"ServiceResponse object"| PyUser
```

建议接口层源码模块布局如下（设计提议，待远端建仓后与 `01` 总包结构对齐）：

| 规划模块路径 | 核心职责 | 对外导出 |
| --- | --- | --- |
| `axera_qat_mcp/api/context.py` | 定义不可伪造的内部 `CallContext` 与全系统统一的 `Channel` 枚举 | `Channel`, `CallContext` |
| `axera_qat_mcp/api/errors.py` | 定义 `ResponseCode`、`ErrorDomain`、`ErrorSeverity`、`RetryStrategy`、`ErrorCode` 闭集、`ErrorDetail` 与异常映射 | `ErrorCode`, `ErrorDetail`, `ServiceError` |
| `axera_qat_mcp/api/envelope.py` | 定义泛型 `ServiceResponse[ResultT]`、`NextAction`、`Blocker`、`WarningItem`、`ResponseMeta` | `ServiceResponse` |
| `axera_qat_mcp/api/requests.py` | 定义全部 23 个工具（22 核心 + 1 可选）的 Pydantic v2 请求与响应 `result` 模型 | `<Resource><Action>Request` / `Result` |
| `axera_qat_mcp/api/service.py` | 定义 `QatService` 进程内统一入口、通道权限拦截、异常捕获与响应封装 | `QatService` |
| `axera_qat_mcp/mcp/server.py` | MCP Server（默认 `stdio` 传输），注册工具、`inputSchema`/`outputSchema` 导出与 `tools/call` 分发 | `create_mcp_server()`, `run_stdio_server()` |
| `axera_qat_mcp/cli/main.py` | `ax_qat` 命令行入口、全局参数解析、子命令路由、`stdout`/`stderr` 分离与退出码映射 | `main()` |

### 1.2 通道标识注入（`CallContext`）与防伪造边界

`Python Service API` 将**业务请求参数**（`Request`）与**服务端调用上下文**（`CallContext`）严格分离，全系统（`01` / `02` / `05`）统一使用三值通道枚举 `Channel = Literal["mcp", "cli", "python"]`：

```python
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Channel = Literal["mcp", "cli", "python"]


class CallContext(BaseModel):
    """服务端内部注入的调用上下文，绝不暴露在 MCP 工具 inputSchema 中。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    channel: Channel
    actor: str = Field(
        ...,
        description="Normalized caller identity, e.g. 'agent:claude-code', 'human:alice', 'ci:gitlab-42'",
    )
    strict: bool = False
    dry_run: bool = False
    request_id: str = Field(..., description="Per-call correlation ID (UUIDv4 / ULID)")
    workspace_root: str | None = None
```

通道标识注入约定如下：

| 调用通道 | 注入位置 | `channel` 固定值 | 默认 `actor` 归一化规则 | 防伪造约束 |
| --- | --- | --- | --- | --- |
| `MCP Server` | `tools/call` 处理器内部 | `"mcp"` | 优先取请求中可选 `actor`（强制校验或归一化带 `agent:` 前缀），否则取 MCP `clientInfo.name` 拼接为 `agent:<client>` | 所有 MCP 请求模型设置 `extra="forbid"` 且不含 `channel` 字段；调用方在 JSON 参数中传入 `channel: "cli"` 会直接触发 `INPUT_UNKNOWN_FIELD` 拒绝 |
| `CLI (ax_qat)` | CLI 顶层入口回调 | `"cli"` | 依次取 `--actor` → 环境变量 `AXQ_ACTOR` → CI 环境推断 `ci:<runner>` → 系统用户 `human:<os_user>` | 命令行不提供覆写 `channel` 的参数 |
| `Python Service API` | `QatService` 构造或显式 `CallContext` | `"python"` | 默认取 `python:<caller>`，允许受信任进程内调用方显式传入 `actor="human:<id>"` 或 `actor="ci:<id>"` | 进程内受信任调用；入口与 `01` 引擎对 `channel="python"` 采用同一授权语义；若通过 `QatService.for_channel("mcp")` 构造测试/嵌入实例，同样严格套用 `mcp` 权限策略 |

### 1.3 本地单机通道权限校验矩阵

`axera-qat-mcp` 面向本地单机或内网开发机部署，**不引入网络鉴权、OAuth 或远端账号体系**；访问控制聚焦于**防止 AI Agent 越权绕过门禁、私自批准适配脚本或自我放行**。`Python Service API` 与底层 `SFL Flow Engine`（`01`）执行**完全一致的通道与签署人授权语义**——`signer` 全流程统一采用 `^human:[A-Za-z0-9._-]+$` 格式（引擎直接赋 `judge = signer`，不再重复拼接 `human:` 前缀）：

| 工具分组 / 工具名 | `channel="mcp"` | `channel="cli"` | `channel="python"` | 权限校验说明 |
| --- | --- | --- | --- | --- |
| `env.doctor`、`run.status`、`run.export`、`stage.next`、`job.status`、`rule.list`、`kb.search` | 允许 | 允许 | 允许 | 严格只读操作，无状态写入风险 |
| `run.init`、`run.resume`、`run.reconcile`、`stage.enter`、`stage.refresh`、`stage.submit_step`、`stage.check`、`stage.update`、`job.sync`、`job.cancel`、`rule.register`、`rule.validate` | 允许 | 允许 | 允许 | 受状态机规则、`expected_revision`、`--strict` 门禁与 AST/协议自检约束 |
| `stage.confirm` | **默认拒绝**（见下说明） | 允许 | 允许（需合法 `human:<id>`） | 正常语义级人工复核：须提供 `signer="human:<id>"` 且绑定实时核验的证据哈希与 `rule_set_version`；任何 `agent:*` / `mcp:*` 签署一律以 `AUTH_SELF_CONFIRM_FORBIDDEN` 拒绝 |
| `stage.waive` | **无条件拦截（返回 `forbidden`）** | 允许 | 允许（需合法 `human:<id>`） | 例外跳段或带缺陷/未定项放行：**MCP 通道不可通过配置开启**，永远返回 `ok=false`、`code="forbidden"`、`error.code="AUTH_WAIVE_CHANNEL_FORBIDDEN"` |
| `rule.approve`、`rule.revoke` | **无条件拦截（返回 `forbidden`）** | 允许 | 允许（需合法 `human:<id>`） | 项目适配脚本锁盘审批与吊销（Human-only）：**MCP 通道不可通过配置开启**，永远返回 `ok=false`、`code="forbidden"`、`error.code="AUTH_RULE_APPROVE_FORBIDDEN"` |

针对三类高敏治理工具的纵深防御细节：

1. **`stage.waive`（双层拦截，Human-only）**：
   - **暴露层**：`MCP Server` 默认不在 `tools/list` 中暴露 `stage.waive`（避免 Agent 误选消耗轮次）；仅在测试模式下允许开启调试暴露选项。
   - **执行层**：无论客户端是否绕过 `tools/list` 直接发送 `tools/call("stage.waive", ...)`，`MCP Server` 与 `Python Service API` 均在权限校验阶段将其显式拦截，返回结构化 `ServiceResponse(ok=False, code="forbidden", error=ErrorDetail(code="AUTH_WAIVE_CHANNEL_FORBIDDEN", ...))`，并在 `next_actions` 中给出可供人工在终端复核并执行的 `ax_qat stage waive ...` 命令模板，而非返回含糊的"未知工具"错误。
2. **`rule.approve` / `rule.revoke`（双层拦截，Human-only）**：
   - **暴露层**：`MCP Server` 默认不在 `tools/list` 中暴露 `rule.approve` 与 `rule.revoke`；Agent 仅可经 MCP 调用 `rule.list`、`rule.register`（登记 `draft`）与 `rule.validate`（执行确定性自检进入 `validated`）。
   - **执行层**：任何 `channel="mcp"` 直接发起的 `rule.approve` / `rule.revoke` 调用一律在权限校验层拦截，返回 `ServiceResponse(ok=False, code="forbidden", error=ErrorDetail(code="AUTH_RULE_APPROVE_FORBIDDEN", ...))`，并在 `next_actions` 中给出附带准确 `rule_id`、`version`、`script_sha256` 与 `expected_revision` 的 `ax_qat rule approve ...` / `ax_qat rule revoke ...` 人工终端命令。`channel="cli"` 与携带合法 `signer="human:<id>"` 的受信任进程内 `channel="python"` 调用允许执行，并同步受 `01` 引擎纵深复核。
3. **`stage.confirm`（防自我放行默认策略）**：
   - 默认策略（`allow_mcp_delegated_confirm = False`）下，`stage.confirm` 仅接受 `cli` 与 `python` 通道调用；`mcp` 通道调用返回 `ok=False`、`code="forbidden"`、`error.code="AUTH_CONFIRM_CHANNEL_RESTRICTED"`，并在 `next_actions` 中给出携带准确 `attempt_id`、`rule_set_version`（`rsv1:<16hex>`）与证据哈希的 `ax_qat stage confirm ...` 命令，确保语义确认由人工直接触发。
   - 若部署方在本地交互式会话中显式配置 `allow_mcp_delegated_confirm = True`，`mcp` 通道仍强制要求 `signer` 符合 `^human:[A-Za-z0-9._-]+$` 格式、拒绝 `agent:*` 自签（`AUTH_SELF_CONFIRM_FORBIDDEN`），并在审计日志 `journal.ndjson` 中如实记录 `channel="mcp"` 与 `delegated_by="agent:<actor>"`，以便 `05` 规定的防自我放行审计核查。

---

## 2. 统一信封协议、写操作公共参数与 JSON Schema 约定

### 2.1 `ServiceResponse` 与 `ErrorDetail` Pydantic v2 定义

严格对齐 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md) §5.1（v1 合稿冻结）的全部共享枚举、`ServiceResponse` 核心字段与 `ErrorDetail` 核心字段（另增 `02` 管理的响应元数据 `meta` 与可重试策略字段，不改变任何冻结字段名与语义）：

```python
from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

ResultT = TypeVar("ResultT")


class ResponseCode(StrEnum):
    """ServiceResponse 顶层粗粒度响应状态码（11 值闭集），直接对应 CLI 退出码与调用方快速分支。"""

    OK = "ok"
    INVALID_INPUT = "invalid_input"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    BLOCKED = "blocked"
    GATE_FAILED = "gate_failed"
    JOB_FAILED = "job_failed"
    ENV_UNAVAILABLE = "env_unavailable"
    STORAGE_ERROR = "storage_error"
    INTERNAL_ERROR = "internal_error"


class RunState(StrEnum):
    """与总览 §4.1 及 01 对齐的 SFLContext 生命周期枚举。"""

    INIT = "init"
    ACTIVE = "active"
    BLOCKED = "blocked"
    COMPLETED = "completed"


class IntegrityState(StrEnum):
    CLEAN = "clean"
    DIRTY = "dirty"


class DeliveryScope(StrEnum):
    IN_PROGRESS = "in_progress"
    CORE_DELIVERED = "core_delivered"
    E2E_VERIFIED = "e2e_verified"


class StageState(StrEnum):
    """与 01 SFL Flow Engine 严格一致的阶段状态枚举（禁止输出枚举外字面量）。"""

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


class JobStatus(StrEnum):
    """与总览 §4.1 及 01 对齐的异步作业状态枚举（显式包含 cancelling）。"""

    CREATED = "created"
    RUNNING = "running"
    CANCELLING = "cancelling"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class WaiverKind(StrEnum):
    """与总览 §3.3 及 01 对齐的人工豁免类型枚举。"""

    SKIP_STAGE = "skip_stage"
    ADVANCE_WITH_DEFECT = "advance_with_defect"
    OVERRIDE_UNDETERMINED = "override_undetermined"


class ApprovalStatus(StrEnum):
    """与 05 对齐的项目适配脚本五态生命周期枚举。"""

    DRAFT = "draft"
    VALIDATED = "validated"
    APPROVED = "approved"
    SUPERSEDED = "superseded"
    REVOKED = "revoked"


class ErrorDomain(StrEnum):
    INPUT = "input"
    AUTH = "auth"
    STATE = "state"
    CONFLICT = "conflict"
    GATE = "gate"
    EVIDENCE = "evidence"
    JOB = "job"
    ENV = "env"
    REGISTRY = "registry"
    STORAGE = "storage"
    KB = "kb"
    INTERNAL = "internal"


class ErrorSeverity(StrEnum):
    """全系统统一二级严重度，不包含其他级别。"""

    ERROR = "error"
    FATAL = "fatal"


class RetryStrategy(StrEnum):
    NONE = "none"
    FIX_INPUT = "fix_input"
    REFRESH_REVISION = "refresh_revision"
    REFRESH_SNAPSHOT = "refresh_snapshot"
    REPLAY_IDEMPOTENT = "replay_idempotent"
    RETRY_STEP = "retry_step"
    RETRY_STAGE = "retry_stage"
    POLL_LATER = "poll_later"
    RECONCILE_FIRST = "reconcile_first"
    HUMAN_ACTION = "human_action"


class KbRef(BaseModel):
    """严格对齐总览 §5.1 与 04 规范：知识引用永远标记 advisory=True，不参与 gate 真值判定。"""

    model_config = ConfigDict(extra="forbid")

    doc_id: str = Field(
        ...,
        pattern=r"^[a-z0-9][a-z0-9._-]{2,79}$",
        description="Canonical dotted KB document ID owned by 04, e.g. 'kb.qat.calib_eval_isolation'",
    )
    anchor: str = Field(
        ...,
        min_length=3,
        max_length=64,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
        description="Lowercase kebab-case section slug without leading '#' ('top' for full document)",
    )
    title: str = Field(..., min_length=1)
    advisory: Literal[True] = True


class ErrorDetail(BaseModel):
    """统一结构化错误详情（总览 §5.1 冻结核心字段 + 可重试扩展字段）。"""

    model_config = ConfigDict(extra="forbid")

    # --- 总览 §5.1 冻结核心字段 ---
    code: str = Field(..., description="Fine-grained ErrorCode value from closed set in section 4.2")
    domain: ErrorDomain
    severity: ErrorSeverity = ErrorSeverity.ERROR
    message: str = Field(..., min_length=1)
    rule_id: str | None = Field(
        default=None,
        pattern=r"^(?:syn\.(?:builtin|adapted\.[a-z][a-z0-9_]*)|sem\.(?:builtin|stage\.[a-z][a-z0-9_]*))\.[a-z0-9_]{2,64}$",
        description="Originating gate rule_id in 05 namespace when error is rule-driven",
    )
    kb_refs: list[KbRef] = Field(default_factory=list)

    # --- 02 扩展恢复引导字段 ---
    retryable: bool = False
    retry_strategy: RetryStrategy = RetryStrategy.NONE
    details: dict[str, Any] = Field(
        default_factory=dict,
        description="Machine-readable structured context (e.g. actual_revision, stale_reasons, missing_paths)",
    )


class NextAction(BaseModel):
    """自引导下一步动作建议，使 Agent 与人工无需猜测流程。"""

    model_config = ConfigDict(extra="forbid")

    tool: str = Field(..., description="Recommended <resource>.<action> tool name")
    channel_hint: Literal["any", "mcp", "cli"] = "any"
    priority: Literal["primary", "alternative", "human_required"] = "primary"
    reason: str = Field(..., min_length=1)
    params_hint: dict[str, Any] = Field(default_factory=dict)
    cli_command: str | None = Field(
        default=None,
        description="Ready-to-run ax_qat CLI command hint, especially when channel_hint='cli'",
    )


class Blocker(BaseModel):
    """当前阻塞项条目，供 Agent 排障与人工介入定位。"""

    model_config = ConfigDict(extra="forbid")

    blocker_type: Literal[
        "gate_rule",
        "missing_evidence",
        "human_confirm",
        "rule_approval",
        "active_job",
        "dirty_state",
        "external_tool",
        "stale_snapshot",
    ]
    summary: str = Field(..., min_length=1)
    stage_id: str | None = None
    rule_id: str | None = None
    evidence_id: str | None = None
    job_id: str | None = None
    kb_refs: list[KbRef] = Field(default_factory=list)


class WarningItem(BaseModel):
    """非阻断告警或状态提示（例如 idempotent_replay、staged 暂存、external 阶段封顶提醒）。"""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    stage_id: str | None = None
    rule_id: str | None = None
    kb_refs: list[KbRef] = Field(default_factory=list)


class EvidenceRefView(BaseModel):
    """对齐总览 §5.1 的 EvidenceRef 序列化视图（权威定义归属 01）。

    path 约定：inline 产物（<= 1 MiB）使用 run 内相对路径（如 stages/<stage>/aNN/artifacts/<file>）；
    大文件（> 1 MiB）使用规范化外部引用（如 ext://target_repo/<rel_path>），绝不裸露不可移植的宿主机绝对路径。
    """

    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    stage_id: str
    attempt_id: str
    path: str
    sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    bytes: int = Field(..., ge=0)
    kind: str
    storage_mode: Literal["inline", "external_ref"]
    produced_by: str
    binding_id: str | None = None
    freshness: Literal["staged", "verified", "stale", "missing"]


class ResponseMeta(BaseModel):
    """02 附加的请求追踪与模式元数据。"""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "0.1"
    tool: str
    channel: Literal["mcp", "cli", "python"]
    strict: bool = False
    dry_run: bool = False
    idempotent_replay: bool = False
    request_id: str
    timestamp: datetime


class ServiceResponse(BaseModel, Generic[ResultT]):
    """全部 23 个工具与 CLI --json 的唯一统一返回信封（严格对齐总览 §5.1）。"""

    model_config = ConfigDict(extra="forbid")

    # 1. 执行状态字段
    ok: bool
    code: ResponseCode
    message: str

    # 2. 错误详情
    error: ErrorDetail | None = None

    # 3. 上下文定位（非 run 级工具如 env.doctor / kb.search 可为 None）
    run_id: str | None = None
    revision: int | None = Field(default=None, ge=0)
    run_state: RunState | None = None
    stage_id: str | None = None
    stage_state: StageState | None = Field(
        default=None,
        description="StageState enum serialized verbatim from SFL Flow Engine (01)",
    )

    # 4. 业务负载
    result: ResultT | None = None

    # 5. 引导与证据（始终以数组序列化，默认空数组）
    next_actions: list[NextAction] = Field(default_factory=list)
    blocked_by: list[Blocker] = Field(default_factory=list)
    evidence: list[EvidenceRefView] = Field(default_factory=list)
    warnings: list[WarningItem] = Field(default_factory=list)

    # 6. 可选追踪元数据
    meta: ResponseMeta | None = None

    @model_validator(mode="after")
    def _validate_envelope_invariants(self) -> "ServiceResponse[ResultT]":
        if self.ok:
            if self.code != ResponseCode.OK:
                raise ValueError("ok=True requires code='ok'")
            if self.error is not None:
                raise ValueError("ok=True requires error=None")
        else:
            if self.code == ResponseCode.OK:
                raise ValueError("ok=False cannot use code='ok'")
            if self.error is None:
                raise ValueError("ok=False requires non-null ErrorDetail")
            if self.result is not None:
                raise ValueError("ok=False requires result=None")
        return self
```

**关键信封语义不变量**：

1. **`ServiceResponse.code` 与 `ErrorDetail.code` 分层不冗余**：
   - `ServiceResponse.code`（`ResponseCode`，11 个枚举值闭集）表达协议级/退出码级结果分类（如 `ok`、`forbidden`、`blocked`、`conflict`、`gate_failed`）；
   - `ErrorDetail.code`（`ErrorCode`，§4.2 完整权威闭集）表达细粒度根因（如 `AUTH_WAIVE_CHANNEL_FORBIDDEN`、`AUTH_RULE_APPROVE_FORBIDDEN`、`GATE_STRICT_BLOCKED`、`STATE_SNAPSHOT_STALE`、`CONFLICT_REVISION_MISMATCH`），供程序化重试与 `04` 知识库 `error_codes` 精确索引。
2. **失败调用不修改权威状态、不递增 `revision`（失败不变性）**：任何返回 `ok=false` 的拒绝调用——**包括 `strict=true` 门禁拦截（`stage.update(advance)` / `stage.enter`）、单步语法拒收（`stage.submit_step`）、`stage.next` 过期快照拦截（`STATE_SNAPSHOT_STALE`）与通道越权拦截**——均绝不修改 `SFLContext` 权威状态（不把 `run_state` 持久化为 `blocked`）且绝不递增 `revision`。纯审计拒收事件（`mutates_state=false`）在写入 `journal.ndjson` 时从日志尾部取 `seq` 与前驱哈希维持链连续，不改变 `SFLContext.revision`。
3. **`stage.check` 产出 `fail`/`undetermined` 属于成功提交的业务结论**：只要规则求值完成并原子落盘了 `GateVerdict`（`revision + 1`），`stage.check` 返回 `ok=true`、`code="ok"`，`result.verdict.verdict` 携带 `"pass" | "fail" | "undetermined"`，同时将未通过项、未锁盘脚本与缺证项映射到 `blocked_by[]`、将修补/锁盘/人审/回退建议写入 `next_actions[]`。仅当 `stage.check` 因必选前序步骤尚未完成（`STATE_REQUIRED_STEPS_INCOMPLETE`）、并发冲突或规则引擎故障无法落盘时，才返回 `ok=false` 且不递增 `revision`。

### 2.2 公共请求基类、幂等重放顺序与 `--strict` 透传

全部工具请求均继承统一基类，禁止传入未定义字段（`extra="forbid"`）。**`strict: bool = False` 提升至最顶层 `BaseToolRequest`**，使只读工具与写工具在 MCP、CLI（`--strict`）与 Python API 三入口上行为完全一致（只读工具接受并透传回显 `meta.strict`，不执行拦截）：

```python
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class BaseToolRequest(BaseModel):
    """全部 23 个工具的公共请求基类；只读工具允许可选 strict 仅用于回显 meta.strict 不拦截。"""

    model_config = ConfigDict(extra="forbid")

    workspace_dir: str | None = Field(
        default=None,
        description="Optional workspace directory containing .axq/; defaults to server/CLI workspace root",
    )
    strict: bool = Field(
        default=False,
        description="Request-level strict flag; echoed in meta.strict for all tools and enforced on advance/enter",
    )


class RunScopedRequest(BaseToolRequest):
    """针对已有 run 的只读工具基类。"""

    run_id: str | None = Field(
        default=None,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$",
        description="Target run_id; when omitted, resolves active run pointer from .axq/index.json",
    )


class WriteToolRequest(RunScopedRequest):
    """针对已有 run 的全部必写工具公共基类（expected_revision 必填）。"""

    expected_revision: int = Field(
        ...,
        ge=0,
        description="Optimistic concurrency guard; must equal current SFLContext.revision",
    )
    idempotency_key: str | None = Field(
        default=None,
        min_length=8,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
        description="Optional caller-generated deduplication key for safe timeout retries",
    )
    actor: str | None = Field(
        default=None,
        max_length=128,
        description="Optional caller identity hint; normalized with channel policy by CallContext",
    )


class ConditionalWriteRequest(RunScopedRequest):
    """run.resume 与 run.reconcile 公共基类：非 dry_run 时强制要求 expected_revision。"""

    dry_run: bool = Field(
        default=False,
        description="When true, executes read-only preview without state mutation or revision check",
    )
    expected_revision: int | None = Field(
        default=None,
        ge=0,
        description="Required when dry_run=False; optional when dry_run=True",
    )
    idempotency_key: str | None = Field(
        default=None,
        min_length=8,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )
    actor: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def _require_expected_revision_when_mutating(self) -> "ConditionalWriteRequest":
        if not self.dry_run and self.expected_revision is None:
            raise ValueError("expected_revision is required when dry_run=False")
        return self
```

> 并发与幂等补充说明：
> - **`run.init` 防双建 run**：创建新 run 时不存在旧 `revision`，不要求 `expected_revision`，但**强烈建议调用方（尤其是 MCP Agent 与 CI 脚本）始终传递 `idempotency_key`**（或显式 `run_id`）；防重作用域键采用规范化三元组 **`(repo_root, model_name, idempotency_key)`**（见下），确保网络/stdio 响应丢失后超时重试不会创建第二份孤立 run 目录。
> - **`run.resume` 与 `run.reconcile` 并发保护与条件递增**：两者继承 `ConditionalWriteRequest`，**非 `dry_run` 时 `expected_revision` 必填**（缺省直接返回 `INPUT_VALIDATION_ERROR`），防止耗时核验期间覆盖并发写入；且两者**仅在实际产生 SSOT 状态变更时才递增 `revision`（`rev+1`）**，磁盘与账本完全一致时返回 `ok=true`、`state_mutated=false` 且 `revision` 不变。

#### 写请求处理管线与幂等重放优先级

写接口在进入 `SFL Flow Engine` 事务提交前，**必须严格按以下顺序执行前置校验**——核心要点是：**`idempotency_key` 查重必须在 `expected_revision` 冲突检查之前执行**。否则当首次写操作已提交（`revision` 从 `N` 升至 `N+1`）而网络/stdio 响应丢失时，客户端携带原 `expected_revision=N` 与同一 `idempotency_key` 重发会误触发 `CONFLICT_REVISION_MISMATCH`。

```mermaid
flowchart TD
    Req["Incoming Write Request"] --> V1{"1. Pydantic Schema Valid?"}
    V1 -->|"No"| E1["Return ok=false (INPUT_VALIDATION_ERROR)"]
    V1 -->|"Yes"| V2{"2. Channel Auth Allowed?"}
    V2 -->|"No (e.g. MCP stage.waive / rule.approve)"| E2["Return ok=false (forbidden / AUTH_*)"]
    V2 -->|"Yes"| V3{"3. idempotency_key Provided and Found?"}
    V3 -->|"Found + Same Payload Hash"| R1["Replay Cached ServiceResponse (idempotent_replay=true, rev unchanged)"]
    V3 -->|"Found + Diff Payload Hash"| E3["Return ok=false (CONFLICT_IDEMPOTENCY_PAYLOAD_MISMATCH)"]
    V3 -->|"Not Found"| V4{"4. expected_revision == current revision?"}
    V4 -->|"No"| E4["Return ok=false (CONFLICT_REVISION_MISMATCH)"]
    V4 -->|"Yes"| Exec["5. SFL Flow Engine Evaluate + Single Atomic Commit"]
    Exec -->|"Business/Gate/Strict Reject (ok=false)"| E5["Return ok=false (rev unchanged, not cached as committed)"]
    Exec -->|"Committed (ok=true)"| OK["Persist Idempotency Receipt + Return ServiceResponse (ok=true, rev+1 if mutated)"]
```

幂等重放接口契约（底层存储由 `01` 在单事务内随 `SFLContext` 原子落盘）：

- **作用域键**：
  - 常规写接口：`(run_id, tool_name, idempotency_key)`；
  - **`run.init`**：**`(repo_root, model_name, idempotency_key)`**（其中 `repo_root` 为 `target_repo` 经 `Path.resolve()` 归一化后的路径字符串），登记在 `.axq/index.json` 幂等索引中，彻底杜绝自动生成 `run_id` 时因响应丢失重试导致的双 run 并存。
- **负载指纹**：对归一化后的请求体（含 `tool_name`、业务参数与 `expected_revision`，不含每次调用生成的 `request_id` 与时间戳）做规范 JSON（`sort_keys=True`）SHA-256。
- **重放响应**：命中且指纹一致时，原样返回首次成功提交的 `ServiceResponse`（保留首次的 `run_id`、`revision`、`result`、`evidence`），并将 `meta.idempotent_replay` 置为 `true`，在 `warnings[]` 追加 `{"code": "IDEMPOTENT_REPLAY_RETURNED", "message": "..."}`。
- **失败不占位**：返回 `ok=false` 的校验失败/冲突/权限拒绝/严格拦截不写入已提交幂等表，调用方修正后可使用新 `idempotency_key`（或修正参数后重提）。

#### `--strict` 请求级透传约定

严格对齐总览 §3.3：

1. `strict: bool = False` 是**请求级参数**，不持久化为 run 级全局开关，因此同一 run 允许开发阶段交互排查（`strict=false`）与 CI 验收阶段硬门禁检查（`strict=true`）自由切换。
2. `02` 在 `BaseToolRequest` 上统一声明可选 `strict: bool = False`，从三种入口（MCP 工具参数 `strict`、CLI `--strict` 或环境变量 `AXQ_STRICT=1`、Python API 关键字参数）统一解析并注入 `CallContext.strict` 与 `ResponseMeta.strict`。
3. `01`（`SFL Flow Engine`）在 **`stage.update(action="advance")`** 与 **`stage.enter`**（跨段上游校验）两处统一执行严格模式拦截：当上游或当前阶段 `GateVerdict` 非 `pass`（或 `active_verdict_stale=true`）且不存在有效未过期人工 `Waiver` 时，拒绝放行并返回 **`ok=false`、`code="blocked"`、`error.code="GATE_STRICT_BLOCKED"`，不修改 `run_state` 与任何 SSOT 状态，也不递增 `revision`**。
4. 对只读查询（`env.doctor`、`run.status`、`run.export`、`stage.next`、`job.status`、`rule.list`、`kb.search`）或 `stage.check`（始终客观求值并落盘 `GateVerdict`），传递 `strict=true` 合法不报错，仅原样回显在 `meta.strict` 中，不执行拦截。

### 2.3 JSON Schema 导出与 MCP 协议编码约定

1. **单一事实来源（SSOT）**：所有 MCP 工具的 `inputSchema` 与 `outputSchema` 均由 `axera_qat_mcp/api/requests.py` 与 `envelope.py` 中的 Pydantic v2 模型在运行期或构建期自动生成，禁止手写维护第二份 JSON Schema。
2. **Schema 方言与自包含规则**：
   - 使用 Pydantic v2 默认的 **JSON Schema Draft 2020-12**；
   - `inputSchema` 使用 `RequestModel.model_json_schema(mode="validation")` 导出，`outputSchema` 使用 `ServiceResponse[ResultModel].model_json_schema(mode="serialization")` 导出；
   - `CallContext` 字段绝不出现在 `inputSchema` 中；
   - 导出给 MCP `tools/list` 时确保 Schema **完全自包含**（仅允许文档内 `#/$defs/...` 引用，禁止外部 URI `$ref`），并提供 `ax_qat schema export --inline-defs` 选项以兼容不支持 `$defs` 的精简 MCP 客户端。
3. **MCP `tools/call` 编码与 `isError` 边界**：
   - 正常业务成功与业务拒绝（`ServiceResponse(ok=False, ...)`）均在 MCP `CallToolResult` 中以 UTF-8 JSON 字符串写入 `content[0]`（`type="text"`），并在支持结构化输出的 MCP SDK 版本中同步填充 `structuredContent` 为等价 JSON 对象；
   - `CallToolResult.isError` 设为 `not response.ok`，使宿主界面直观标记失败工具调用，同时确保 Agent 仍可解析完整 `ServiceResponse` 中的 `error.code`、`rule_id`、`kb_refs` 与 `next_actions`；
   - MCP JSON-RPC 协议层错误码（如 `-32600` Invalid Request、`-32601` Method not found、`-32700` Parse error）仅用于畸形 JSON-RPC 帧或非法 MCP 协议方法，不用于承载业务门禁错误。
4. **Schema 版本兼容**：`ResponseMeta.schema_version` 采用 `MAJOR.MINOR`（当前为 `"0.1"`）。新增可选字段或向 `ErrorCode` 增补枚举属于向后兼容变更；删除或重命名总览 §5.1 冻结字段必须升级主版本。

以 `stage.enter` 为例，从 `StageEnterRequest.model_json_schema(mode="validation")` 导出的自包含 MCP `inputSchema` 片段如下（注意 `additionalProperties: false`、含可选 `execution_mode` 且不含任何 `channel` 字段）：

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "StageEnterRequest",
  "type": "object",
  "additionalProperties": false,
  "required": ["stage_id", "expected_revision"],
  "properties": {
    "workspace_dir": { "type": ["string", "null"], "default": null },
    "run_id": { "type": ["string", "null"], "pattern": "^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$", "default": null },
    "stage_id": { "type": "string", "pattern": "^[a-z][a-z0-9_]{1,63}$" },
    "execution_mode": { "type": "string", "enum": ["local", "external_intake"], "default": "local" },
    "expected_revision": { "type": "integer", "minimum": 0 },
    "idempotency_key": { "type": ["string", "null"], "minLength": 8, "maxLength": 128, "default": null },
    "actor": { "type": ["string", "null"], "maxLength": 128, "default": null },
    "strict": { "type": "boolean", "default": false },
    "refresh_kb": { "type": "boolean", "default": false }
  }
}
```

---

## 3. 全量 `<resource>.<action>` 工具规范（23 个工具）

系统共定义 **23 个** `<resource>.<action>` 工具（**22 个核心工具 + 1 个可选辅助工具 `kb.search`**），与 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md) §3.2 完全一致。全部工具按资源域分为六组：

| # | 工具名 | 读/写 | 递增 `revision` | `expected_revision` | `idempotency_key` | `strict` 生效 | 通道策略 | 对应 CLI 命令 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `env.doctor` | 只读 | 否 | 不适用 | 不适用 | 仅回显 | 全通道 | `ax_qat doctor` |
| 2 | `run.init` | 写 | 创建（`=1`） | 不适用 | **强烈建议** | 仅回显 | 全通道 | `ax_qat init` |
| 3 | `run.status` | 只读 | 否 | 不适用 | 不适用 | 仅回显 | 全通道 | `ax_qat status` |
| 4 | `run.export` | 只读 | 否 | 不适用 | 不适用 | 仅回显 | 全通道 | `ax_qat export` |
| 5 | `run.resume` | 条件写 | 仅实际变更时 `+1` | **非 `dry_run` 必填** | 支持 | 仅回显 | 全通道 | `ax_qat resume` |
| 6 | `run.reconcile` | 条件写 | 仅实际变更时 `+1` | **非 `dry_run` 必填** | 支持 | 仅回显 | 全通道 | `ax_qat reconcile` |
| 7 | `stage.enter` | 写 | 是 | **必填** | 支持 | **是**（上游校验） | 全通道 | `ax_qat stage enter` |
| 8 | `stage.next` | 只读 | 否 | 不适用 | 不适用 | 仅回显 | 全通道 | `ax_qat stage next` |
| 9 | `stage.refresh` | 写 | 刷新时 `+1` | **必填** | 支持 | 仅回显 | 全通道 | `ax_qat stage refresh` |
| 10 | `stage.submit_step` | 写 | 接纳时 `+1` | **必填** | 支持 | 仅回显 | 全通道 | `ax_qat stage submit` |
| 11 | `stage.check` | 写 | 是 | **必填** | 支持 | 仅回显（客观落盘） | 全通道 | `ax_qat stage check` |
| 12 | `stage.confirm` | 写 | 是 | **必填** | 支持 | 仅回显 | CLI/Python（MCP 默认拒） | `ax_qat stage confirm` |
| 13 | `stage.update` | 写 | 是 | **必填** | 支持 | **是**（`advance`） | 全通道 | `ax_qat stage update` |
| 14 | `stage.waive` | 写 | 是 | **必填** | 支持 | 仅回显 | **仅 CLI/Python（MCP 硬禁）** | `ax_qat stage waive` |
| 15 | `job.status` | 只读 | 否 | 不适用 | 不适用 | 仅回显 | 全通道 | `ax_qat job status` |
| 16 | `job.sync` | 写 | 终态入账时 `+1` | **必填** | 支持 | 仅回显 | 全通道 | `ax_qat job sync` |
| 17 | `job.cancel` | 写 | 是 | **必填** | 支持 | 仅回显 | 全通道 | `ax_qat job cancel` |
| 18 | `rule.list` | 只读 | 否 | 不适用 | 不适用 | 仅回显 | 全通道 | `ax_qat rule list` |
| 19 | `rule.register` | 写 | 是 | **必填** | 支持 | 仅回显 | 全通道 | `ax_qat rule register` |
| 20 | `rule.validate` | 写 | 通过时 `+1` | **必填** | 支持 | 仅回显 | 全通道 | `ax_qat rule validate` |
| 21 | `rule.approve` | 写 | 是 | **必填** | 支持 | 仅回显 | **仅 CLI/Python（MCP 硬禁）** | `ax_qat rule approve` |
| 22 | `rule.revoke` | 写 | 是 | **必填** | 支持 | 仅回显 | **仅 CLI/Python（MCP 硬禁）** | `ax_qat rule revoke` |
| 23 | `kb.search`（可选） | 只读 | 否 | 不适用 | 不适用 | 仅回显 | 全通道 | `ax_qat kb search` |

> 命名约束：所有工具中的 `stage_id` 参数一律接受语义化 `snake_case`（如 `float_baseline`、`quant_config_design`、`qdq_compliance`，见总览 §5.3）；`S0`–`S9` 仅作为输出字段 `alias` 展示，不作为 `stage_id` 主键入参（传入非合法 `stage_id` 返回 `INPUT_INVALID_STAGE_ID`）。所有 `rule_set_version` 均采用内容寻址格式 `rsv1:<16hex>`（正则 `^rsv1:[0-9a-f]{16}$`）。

### 3.1 环境自检：`env.doctor`

- **语义**：严格只读；探测当前宿主机 Python、PyTorch、ONNX Runtime、ONNXScript、`AXERA_QUANT_SPEC` 校验器、`pulsar2` 工具链、GPU/CUDA 及可选板端评测依赖，划定本次 run 的可执行边界与交付封顶（`core_delivered` vs `e2e_verified`），并签发规范化、带 `sha256` 的只读探针快照引用 `env_probe_ref`（可供后续 `stage.waive(waiver_kind="skip_stage")` 在未入段时作为可核验环境凭据引用）。
- **Python 签名**：`service.env_doctor(req: EnvDoctorRequest, ctx: CallContext) -> ServiceResponse[EnvDoctorResult]`
- **请求参数（`EnvDoctorRequest` 继承 `BaseToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `workspace_dir` | `str \| null` | 否 | `null` | `.axq/` 所在工作区路径，核验读写权限 |
| `target_repo` | `str \| null` | 否 | `null` | 待接入业务仓库绝对路径（只读探测 git 状态与可读性） |
| `target_chip` | `str \| null` | 否 | `null` | 目标芯片型号（如 `AX650N`、`AX620E`），用于检查配套工具链提示 |
| `probes` | `list[str] \| null` | 否 | `null` | 限定探测项子集（默认全量：`python`、`torch`、`onnx`、`axera_quant_spec`、`pulsar2`、`board`、`gpu`） |
| `strict` | `bool` | 否 | `false` | 公共可选（只读仅回显 `meta.strict`） |

- **响应 `result`（`EnvDoctorResult`）**：
  - `runtime`: `{python_version, platform, gpu_available, cuda_version, workspace_writable}`
  - `packages`: `dict[str, {installed: bool, version: str | null, recommended: str | null, compatible: bool}]`（如 `torch` 提示 `2.6`、`onnxruntime`、`onnxscript`）
  - `toolchains`: `dict[str, {available: bool, path: str | null, version: str | null, status: "ok"|"missing"|"version_warn"}]`（覆盖 `axera_quant_spec`、`pulsar2`、`axengine`）
  - `target_repo_probe`: `{path, readable, is_git_repo, git_head, is_dirty} | null`
  - `stage_readiness`: `dict[str, "ready" | "external_missing" | "degraded"]`（区分 `core` 与 `external` 段就绪情况）
  - `recommended_delivery_ceiling`: `"core_delivered" | "e2e_verified"`
  - `env_probe_ref`: `{probe_id, sha256, probed_at, target_chip, missing_toolchains[], canonical_payload}`（带规范 JSON SHA-256 的环境探针快照引用，可用于 `stage.waive(skip_stage)` 举证）
  - `missing_required`: `list[str]`、`missing_optional`: `list[str]`

### 3.2 Run 生命周期：`run.init` / `run.status` / `run.export` / `run.resume` / `run.reconcile`

#### 3.2.1 `run.init`

- **语义**：写操作；在 `<workspace>/.axq/runs/<run_id>/` 初始化隔离工作区、归一化输入基线（`context/baseline.json`）、读取 `target_repo` 只读 `git HEAD`、加载并校验阶段注册表（三层覆盖优先级与 Additive-Only 超集校验见总览 §5.2）、生成首版 `SFLContext.json`（`revision = 1`, `run_state = "init"`）、`rules/rule_set_snapshot.json`（`rsv1:<16hex>`）、`state/journal.ndjson` 与 `STATE.md`。
  - **防双建 run 规则**：强烈建议调用方传入 `idempotency_key`（尤其当省略 `run_id` 由服务端自动生成时）；服务端以 **`(repo_root, model_name, idempotency_key)`** 作为防重作用域键登记至 `.axq/index.json`，超时重试携带相同键与相同归一化负载时直接重放首次创建的 `run_id` 与 `revision=1` 响应（`meta.idempotent_replay=true`），相同键不同负载返回 `CONFLICT_IDEMPOTENCY_PAYLOAD_MISMATCH`；若显式指定已存在的非空 `run_id` 目录且未命中幂等键，返回 `CONFLICT_RUN_ALREADY_EXISTS`。
- **Python 签名**：`service.run_init(req: RunInitRequest, ctx: CallContext) -> ServiceResponse[RunInitResult]`
- **请求参数（`RunInitRequest` 继承 `BaseToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `project_name` | `str` | 是 | - | 接入项目标识（如 `yolo26n-detect`） |
| `target_repo` | `str` | 是 | - | 目标业务仓库绝对路径（只读基线采集，归一化为 `repo_root` 参与幂等防重） |
| `model_name` | `str` | 是 | - | 模型名称（如 `yolo26n`、`ppocrv6_small_rec`） |
| `model_domain` | `str` | 是 | - | 任务域（`detection`、`segmentation`、`classification`、`ocr`、`custom`） |
| `target_chip` | `str` | 是 | - | 目标芯片（如 `AX650N`、`AX620E`、`AX650`） |
| `eval_spec` | `EvalSpecInput` | 是 | - | 评估口径：`{dataset_ref, metric_name, target_threshold, fp32_baseline?, eval_cmd_hint?, notes?}`；缺关键约束时以 `INPUT_MISSING_REQUIRED_CONSTRAINT` 拒绝 |
| `stage_profile` | `str` | 否 | `"axera_qat_default_10"` | 阶段规格模板名称 |
| `spec_overrides_dir` | `str \| null` | 否 | `null` | 用户项目自定义规格覆盖目录（须满足默认 `core` 阶段 `builtin + required=true` 超集约束） |
| `run_id` | `str \| null` | 否 | `null` | 可选自定义 `run_id`；省略时按 `run_<YYYYMMDD>_<shortid>` 生成（此时强烈建议传 `idempotency_key`） |
| `idempotency_key` | `str \| null` | 否（强烈建议） | `null` | 联合 `(repo_root, model_name, idempotency_key)` 防止重试双建 run |
| `workspace_dir` / `actor` / `strict` | 公共可选 | 否 | - | 见 §2.2 |

- **响应 `result`（`RunInitResult`）**：
  - `run_id`, `run_dir`（相对 `.axq/` 路径）, `baseline_ref`（`{path: "context/baseline.json", sha256}`）, `repo_git_head`, `repo_dirty`
  - `spec_version`, `stage_rule_versions: dict[str, str]`（各阶段初始 `rsv1:<16hex>`）, `corpus_version`
  - `stages`: `list[{stage_id, alias, stage_kind, order, external_intake_supported}]`
  - `delivery_ceiling`: `"core_delivered" | "e2e_verified"`
  - `next_actions`: 默认指向 `stage.enter(stage_id="float_baseline", expected_revision=1)`。

#### 3.2.2 `run.status`

- **语义**：严格只读；返回 `SFLContext` 当前完整投影、各阶段最新 attempt / verdict / stale / waiver 状态、活跃异步作业列表、待审批适配规则摘要与待人工确认列表。跨会话恢复时为首选只读探针。
- **Python 签名**：`service.run_status(req: RunStatusRequest, ctx: CallContext) -> ServiceResponse[RunStatusResult]`
- **请求参数（`RunStatusRequest` 继承 `RunScopedRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `run_id` / `workspace_dir` / `strict` | 公共可选 | 否 | active run | 目标 run、工作区路径与只读回显 `strict` |
| `include_stages` | `bool` | 否 | `true` | 是否返回全量阶段摘要列表 |
| `include_jobs` | `bool` | 否 | `true` | 是否返回活跃与未入账作业列表 |
| `include_waivers` | `bool` | 否 | `true` | 是否返回已签署的豁免摘要 |
| `include_evidence_summary` | `bool` | 否 | `false` | 是否附加当前段最新证据索引摘要（含 `evidence_id` 与 `sha256`，便于构造 `confirm`/`waive` pins） |

- **响应 `result`（`RunStatusResult`）**：
  - `run_id`, `project_name`, `target_chip`, `run_state`, `integrity`, `delivery`, `delivery_ceiling`
  - `current_stage_id`, `current_attempt_id`, `pending_enter_stage_id`
  - `spec_version`, `rule_set_version`（当前阶段 `rsv1:<16hex>`）, `corpus_version`
  - `stages`: `list[{stage_id, alias, stage_kind, stage_state, active_attempt_id, latest_verdict, active_verdict_stale, waived, rule_set_version}]`
  - `active_jobs`: `list[JobHandleSummary]`（含 `job_id`, `stage_id`, `step_id`, `persisted_status: JobStatus`, `sync_required_hint`）
  - `pending_rule_approvals`: `list[{rule_id, stage_id, version, script_sha256, approval_status}]`
  - `pending_confirmations`: `list[{stage_id, attempt_id, rule_ids[], rule_set_version}]`
  - `waivers`: `list[{waiver_id, stage_id, waiver_kind, signer, signed_at}]`
  - `state_md_path`: `str`

#### 3.2.3 `run.export`

- **语义**：只读操作（不改写 `SFLContext` 与 `revision`）；导出可迁移/可审计的交接快照或归档包。大文件（权重、ONNX、`.axmodel`、训练日志）仅导出 `EvidenceRef` 引用与 `sha256`，不复制二进制本体。
- **Python 签名**：`service.run_export(req: RunExportRequest, ctx: CallContext) -> ServiceResponse[RunExportResult]`
- **请求参数（`RunExportRequest` 继承 `RunScopedRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `run_id` / `workspace_dir` / `strict` | 公共可选 | 否 | active run | 目标 run 与工作区路径 |
| `format` | `"json" \| "bundle_tar_gz" \| "markdown_summary"` | 否 | `"json"` | 导出格式 |
| `output_path` | `str \| null` | 否 | `null` | 目标落盘路径（`bundle_tar_gz` 时必填；`json`/`markdown_summary` 省略时直接内联返回） |
| `include_prompts` | `bool` | 否 | `true` | 是否包含不可变 prompt 与知识快照元数据 |
| `include_journal` | `bool` | 否 | `false` | 是否包含全量 `state/journal.ndjson` 审计事件 |

- **响应 `result`（`RunExportResult`）**：`export_format`、`output_path`、`bundle_sha256`、`bytes`、`included_files[]`、`integrity`、`delivery`、`inline_payload`（当未写文件时返回序列化对象或 Markdown 文本）。

#### 3.2.4 `run.resume`

- **语义**：条件写操作（默认先核验磁盘一致性并更新活跃指针；支持 `dry_run=true` 只读预演）；用于进程重启或换 Agent 接手时，零对话历史重建当前任务上下文与交接摘要。
  - **非 `dry_run` 时 `expected_revision` 必填**（由 `ConditionalWriteRequest` 校验）；
  - **仅在实际产生 SSOT 状态变更时才递增 `revision`（`rev+1`）**（如 `reconcile` 修正了 `integrity`/`freshness`/作业状态）；若账本与磁盘完全一致且无需改写 `SFLContext`，返回 `ok=true`、`state_mutated=false` 且 `revision` 保持不变。
- **Python 签名**：`service.run_resume(req: RunResumeRequest, ctx: CallContext) -> ServiceResponse[RunResumeResult]`
- **请求参数（`RunResumeRequest` 继承 `ConditionalWriteRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `run_id` | `str` | 是 | - | 显式指明要恢复的目标 `run_id` |
| `reconcile` | `bool` | 否 | `true` | 恢复前是否执行磁盘产物、哈希、脚本与脱管作业核验 |
| `dry_run` | `bool` | 否 | `false` | `true` 时执行纯只读交接摘要与核验预演，不写盘、不改 `revision` |
| `expected_revision` | `int \| null` | **非 `dry_run` 时必填** | `null` | 乐观并发守卫；`dry_run=false` 省略时返回 `INPUT_VALIDATION_ERROR` |
| `workspace_dir` / `idempotency_key` / `actor` / `strict` | 公共可选 | 否 | - | 见 §2.2 |

- **响应 `result`（`RunResumeResult`）**：
  - `run_id`, `dry_run`, `state_mutated: bool`, `resumed_from_revision`, `integrity`, `delivery`
  - `current_stage_id`, `current_attempt_id`, `pending_enter_stage_id`
  - `reconcile_summary`: `RunReconcileResult | null`
  - `active_jobs`: `list[JobHandleSummary]`
  - `stale_items`: `list[{kind, id, stage_id, reason}]`
  - `handoff_brief`: `{completed_stages[], active_focus, blocking_summary, recommended_first_call}`

#### 3.2.5 `run.reconcile`

- **语义**：条件写操作；调用 `Gate & Reconcile Engine`（`01`）执行六维核验（`journal` 哈希链、证据与冻结脚本 `sha256`、`baseline_files_sha256`、快照指纹、脱管作业与启动意图 `intent.json` 存活状态、规则集快照一致性），并按需重建派生视图 `STATE.md`。
  - `dry_run=false`（默认）：**`expected_revision` 必填**；单事务内将发现的实质偏差回写到 `SFLContext.integrity`（`clean` / `dirty`）、更新 `EvidenceRef.freshness`、`JobStatus` 与 `SnapshotRef.freshness`、追加 `journal` 事件并重建 `STATE.md`。**仅在实际产生 SSOT 状态变更时 `revision + 1`**；若盘面与账本完全一致（无任何状态字段变更），返回 `ok=true`、`state_mutated=false` 且 `revision` 不变。
  - `dry_run=true`：纯只读诊断，`expected_revision` 可省略，不写盘、不改 `revision`，完整返回差异清单。
- **Python 签名**：`service.run_reconcile(req: RunReconcileRequest, ctx: CallContext) -> ServiceResponse[RunReconcileResult]`
- **请求参数（`RunReconcileRequest` 继承 `ConditionalWriteRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `run_id` / `workspace_dir` | `str \| null` | 否 | active run | 目标 run 与工作区路径 |
| `stage_id` | `str \| null` | 否 | `null` | 仅核验指定阶段；省略时全量核验 |
| `verify_hashes` | `bool` | 否 | `true` | 是否重算全部已登记证据与冻结适配脚本的 `sha256` |
| `probe_jobs` | `bool` | 否 | `true` | 是否探测活跃异步作业及未提交启动意图的进程存活状态 |
| `rebuild_state_md` | `bool` | 否 | `true` | 非 `dry_run` 时是否从 SSOT 重建派生视图 `STATE.md` |
| `dry_run` | `bool` | 否 | `false` | `true` 时执行纯只读核验，不写盘且不递增 `revision` |
| `expected_revision` | `int \| null` | **非 `dry_run` 时必填** | `null` | 乐观并发守卫；`dry_run=false` 省略时返回 `INPUT_VALIDATION_ERROR` |
| `idempotency_key` / `actor` / `strict` | 公共可选 | 否 | - | 见 §2.2 |

- **响应 `result`（`RunReconcileResult`）**：
  - `dry_run`, `state_mutated: bool`, `previous_integrity`, `new_integrity`
  - `checked_evidence_count`, `verified_count`, `mismatch_count`, `missing_count`
  - `discrepancies`: `list[{kind: "hash_mismatch"|"missing_file"|"untracked_artifact"|"stale_snapshot"|"unknown_job"|"uncommitted_job_intent"|"baseline_files_changed"|"script_hash_changed"|"journal_hash_chain_broken", severity: "warning"|"error", stage_id?, attempt_id?, path?, expected_sha256?, actual_sha256?, detail}]`
  - `job_probes`: `list[{job_id, previous_status: JobStatus, probed_status: JobStatus}]`
  - `state_md_rebuilt`: `bool`

### 3.3 阶段与步骤驱动：`stage.*`（8 个工具）

#### 3.3.1 `stage.enter`

- **语义**：写操作，**`Stage Attempt (aNN)` 的唯一开启点**（见总览 §4）。
  - 跨段入段前实时复算上游 `GateVerdict.evidence_refs` 的磁盘 `sha256`（失配则置 `integrity="dirty"` 并以 `STATE_DIRTY_REQUIRES_RECONCILE` 阻断）；校验上游阶段 gate 或人工 `Waiver`（受 `strict` 约束，拦截时返回 `ok=false` 且不改状态不升 `revision`）。
  - `integrity == "dirty"` 时硬拒绝跨段 `stage.enter`，但允许对受影响当前段处于 `pending_reenter` 的修复重入。
  - 当 run 已通过 `stage.update(finalize_core)` 封顶为 `completed + core_delivered` 后，**允许后续外部工具链/板端就绪时对 `external` 阶段（`pulsar2_compile` / `board_eval`）直接调用 `stage.enter`**，将 `run_state` 重新激活为 `active` 以迈向 `e2e_verified`。
  - 加载 `StageSpec`、打开新 `aNN` 目录、记录本次 `execution_mode`（`local` 或 `external_intake`）、由 `04` 预取知识并冻结不可变 Prompt/KB 快照（若 `StageSpec.required_doc_ids` 缺失返回 `KB_REQUIRED_DOC_MISSING`）、连续执行阶段开头的内置 `op` 或启动首个异步 `job`（`external_intake` 模式下跳过标记 `skip_on_external_intake=true` 的本地作业步并直接解锁 Agent 外部产物登记步）直到下一个阻塞点，一次性原子提交（`revision + 1`）。若前导内置 `op` 执行失败，仍原子提交当前 `aNN`（`rev+1`）并以 `blocking_reason="op_failed"` 返回 `failed_step_id` 与 `failed_rules`。
- **Python 签名**：`service.stage_enter(req: StageEnterRequest, ctx: CallContext) -> ServiceResponse[StageEnterResult]`
- **请求参数（`StageEnterRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `stage_id` | `str` | 是 | - | 目标进入阶段 `snake_case` ID（如 `quant_config_design`、`pulsar2_compile`） |
| `execution_mode` | `Literal["local", "external_intake"]` | 否 | `"local"` | 阶段执行模式；仅 `StageSpec.external_intake_supported=true` 的阶段（如 `pulsar2_compile`、`board_eval`）允许传入 `"external_intake"` 跳过本地作业步并开启外部产物登记 |
| `refresh_kb` | `bool` | 否 | `false` | 强制按当前知识库最新版本重装配知识快照 |
| `expected_revision` | `int` | 是 | - | 乐观锁期望版本 |
| `strict` | `bool` | 否 | `false` | 严格校验上游 gate；上游未 `pass`（或 `active_verdict_stale=true`）且无有效 `Waiver` 时返回 `GATE_STRICT_BLOCKED`（不改状态不升 `revision`） |
| `run_id` / `workspace_dir` / `idempotency_key` / `actor` | 公共可选 | 否 | - | 见 §2.2 |

- **响应 `result`（`StageEnterResult`）**：
  - `stage_id`, `alias`, `attempt_id`（如 `"a01"`）, `stage_kind`, `execution_mode: "local" | "external_intake"`, `spec_version`, `rule_set_version`（`rsv1:<16hex>`）
  - `prompt_snapshot`: `SnapshotRefView`（`snapshot_id`, `kind`, `stage_id`, `attempt_id`, `task_group_id`, `path`, `sha256`, `deps_fingerprint`, `corpus_version`, `freshness`, `created_at`）
  - `kb_snapshot`: `SnapshotRefView`
  - `plan_summary`: `{task_groups: list[{task_group_id, step_ids[], summary}], checkpoints: list[str], required_evidence_ids: list[str]}`
  - `executed_ops`: `list[{step_id, handler_id, status, duration_ms, produced_evidence_ids[]}]`
  - `skipped_steps`: `list[str]`（`external_intake` 模式下被跳过的本地 `job`/`op` 步骤 ID）
  - `started_job`: `JobHandleSummary | null`
  - `blocking_reason`: `"agent_task_group" | "running_job" | "ready_for_check" | "op_failed"`
  - `failed_step_id`: `str | null`（当 `blocking_reason == "op_failed"` 时非空）
  - `failed_rules`: `list[RuleResultView]`（当 `blocking_reason == "op_failed"` 时返回失败明细）

#### 3.3.2 `stage.next`

- **语义**：严格只读；绝不调度内置 `op`、绝不修改 `revision`、绝不隐式推进状态。在返回 `TaskPack` 前实时核验当前活跃 Prompt/KB 快照的 `freshness` 与 6 维 `deps_fingerprint`（由 `04` 提供唯一指纹算法）：
  - **快照新鲜（`fresh`）**：返回当前活跃 `aNN` 下首个未完成任务组的完整 `TaskPack`（严格对齐总览 §5.1 冻结字段）；若当前正等待异步作业、已满足段末校验条件或待人工确认，则通过 `status` 与 `next_actions` 明确指示（`ok=true`）。
  - **快照过期（`stale`）**：**严禁返回过期 `TaskPack`**，严格保持只读不写盘，直接返回 **`ok=false`、`code="conflict"`、`error.code="STATE_SNAPSHOT_STALE"`**，在 `error.details.stale_reasons[]` 列出精确的字段级过期原因（如 `template_changed`、`corpus_version_changed`、`rule_set_changed`、`upstream_evidence_changed:<stage>:<ev_id>`），在 `blocked_by[]` 附加 `blocker_type="stale_snapshot"`，并在 `next_actions[]` 引导调用 **`stage.refresh`** 原地重装配后再重调 `stage.next`。
- **Python 签名**：`service.stage_next(req: StageNextRequest, ctx: CallContext) -> ServiceResponse[StageNextResult]`
- **请求参数（`StageNextRequest` 继承 `RunScopedRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `run_id` / `workspace_dir` / `strict` | 公共可选 | 否 | active run | 目标 run、工作区路径与只读回显 `strict` |
| `stage_id` | `str \| null` | 否 | 当前活跃段 | 指定查询阶段 ID（须与当前活跃段一致，否则返回只读状态提示） |
| `include_step_details` | `bool` | 否 | `true` | 是否按需展开当前任务组内逐步骤验收条件与预期产物 |
| `max_kb_refs` | `int` | 否 | `5` | 附带 `knowledge_refs` 上限（范围 `0`–`20`） |

- **响应 `result`（`StageNextResult`，仅 `ok=true` 时返回）**：
  - `stage_id`, `attempt_id`
  - `status`: `"task_ready" | "awaiting_job" | "ready_for_check" | "awaiting_confirm" | "stage_not_entered" | "completed"`
  - `task_pack`: `TaskPackView | null`（严格对齐总览 §5.1 冻结字段：`run_id`, `stage_id`, `attempt_id`, `task_group_id`, `goal`, `shared_constraints`, `steps[]` (`step_id`, `title`, `status: StepStatus`, `acceptance_criteria`, 可选 `expected_artifacts[]`, `guidance?`), `prompt_snapshot_ref: SnapshotRefView`, `knowledge_snapshot_ref: SnapshotRefView`, `rendered_prompt`, `upstream_evidence_refs: list[EvidenceRefView]`, `knowledge_refs[]` (`advisory: true`), `knowledge_match_status`, `section4_integrity_sha256`）
  - `active_job`: `JobHandleSummary | null`

#### 3.3.3 `stage.refresh`

- **语义**：写操作；专用于在当前阶段 `open` attempt 内**原地重装配过期的（`stale`）Prompt 与知识快照**（如模板正文更新、知识语料升级、同段已接纳步骤重跑，或 `rule.approve`/`rule.revoke` 变更 `rule_set_version` 后）。
  - **核心不变式**：**绝不新开 `aNN`、不影响已完成步骤与已登记有效物理证据**；旧快照文件在 `prompts/`、`knowledge/` 下冻结保留不删，本次单事务基于最新 6 维 `deps_fingerprint` 追加新不可变快照文件、更新当前活跃快照指针并递增 `revision`（`rev+1`）。
  - 前置校验：目标阶段必须存在 `open` attempt（否则返回 `STATE_ATTEMPT_NOT_OPEN`）；若 `StageSpec.required_doc_ids` 缺失返回 `KB_REQUIRED_DOC_MISSING`。若当前所有活跃快照均已是 `fresh` 且 `force=false`，返回 `ok=true`、`refreshed=false` 且不空耗 `revision`；若存在过期快照或 `force=true`，生成新快照并原子提交 `rev+1`。
- **Python 签名**：`service.stage_refresh(req: StageRefreshRequest, ctx: CallContext) -> ServiceResponse[StageRefreshResult]`
- **请求参数（`StageRefreshRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `stage_id` | `str` | 是 | - | 目标阶段 ID（须存在 `open` attempt） |
| `attempt_id` | `str \| null` | 否 | 当前 `open` attempt | 显式限定当前打开的 attempt ID，防跨 attempt 误刷新 |
| `task_group_id` | `str \| null` | 否 | 当前未完成任务组 | 可选指定重装配目标任务组 |
| `force` | `bool` | 否 | `false` | 即使当前快照为 `fresh` 也强制重装配并落盘新快照（`rev+1`） |
| `expected_revision` / `idempotency_key` / `actor` / `strict` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`StageRefreshResult`）**：
  - `stage_id`, `attempt_id`, `task_group_id`, `refreshed: bool`
  - `previous_prompt_snapshot_id`: `str | null`, `prompt_snapshot`: `SnapshotRefView`
  - `previous_kb_snapshot_id`: `str | null`, `kb_snapshot`: `SnapshotRefView`
  - `resolved_stale_reasons`: `list[str]`
  - `rule_set_version`: `str`（`rsv1:<16hex>`）, `corpus_version`: `str`
  - `next_actions`: 引导调用 `stage.next` 获取最新 `TaskPack`。

#### 3.3.4 `stage.submit_step`

- **语义**：写操作；提交 Agent 在本地环境完成的单步产物、文件哈希与指标摘要。服务端复算磁盘文件 `sha256` 并执行该步绑定的**单步语法级校验规则**（`scope == "step"`）：
  - **已接纳步重提守卫**：若 `step_id` 在本 `aNN` 内已接纳且请求未传 `replace_accepted=true`，拒绝覆盖并返回 `ok=false`、`code="conflict"`、`error.code="STATE_REPLACE_ACCEPTED_REQUIRED"`（`revision` 不变）。显式传 `replace_accepted=true` 时，由 `01` 将旧证据指针标为 `superseded`，沿本段步骤依赖图（`depends_on` + 产物 `inputs`/`outputs` 推导边）标下游步骤、本段判定及依赖快照为 `stale`（同段快照随后经 `stage.refresh` 原地重装配）。
  - **校验失败**：拒绝接纳证据，**不递增 `revision`**，仅在 `journal.ndjson` 追加一条纯审计失败事件（`mutates_state=false`，从日志尾部取 `seq`），返回 `ok=false`、`code="gate_failed"` 与携带 `rule_id` 及 `kb_refs[]` 的 `ErrorDetail`；Agent 对照 `kb_refs` 在本地修正后沿用同一 `aNN` 与当前 `revision` 重提。
  - **校验通过（含未锁盘脚本暂存）**：
    - 当全部 `builtin` 与 `approved` 适配单步必检规则均 `pass` 时，原子提交 `EvidenceRef(freshness="verified")`（`rev+1`），并连续执行紧随其后的内置 `op` 或启动异步 `job` 直到下一个阻塞点；
    - 当全部 `builtin` 单步规则 `pass`、存在 `validated`（未锁盘）适配单步必检脚本且其 `raw_result="pass"` 时，按 `00` §4.1 与 `05` §6.1 暂存登记 `EvidenceRef(freshness="staged")`（`rev+1`），并在 `warnings[]` 附 `GATE_ADAPTED_RULE_UNAPPROVED` 提示人工锁盘，锁盘后由 `stage.check` 复验转正为 `verified`。
- **Python 签名**：`service.stage_submit_step(req: StageSubmitStepRequest, ctx: CallContext) -> ServiceResponse[StageSubmitStepResult]`
- **请求参数（`StageSubmitStepRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `stage_id` | `str` | 是 | - | 当前阶段 ID |
| `attempt_id` | `str` | 是 | - | 当前打开的 attempt ID（如 `a01`），防止跨 attempt 误提交 |
| `step_id` | `str` | 是 | - | 目标步骤 ID（须属于当前开放的任务组或显式 `replace_accepted=true` 的本段步） |
| `artifacts` | `list[ArtifactSubmission]` | 是 | - | `{evidence_id, path, sha256, kind, storage_mode: "inline"\|"external_ref", bytes?, binding_id?}`；服务端强制复算 `sha256` 并校验路径安全边界 |
| `metrics` | `dict[str, Any]` | 否 | `{}` | 结构化指标键值（如浮点/量化 mAP、cosine、校验统计） |
| `summary` | `str` | 是 | - | 简明人读执行说明（仅作审计附注，绝不作为 gate 真值依据） |
| `replace_accepted` | `bool` | 否 | `false` | 是否允许覆盖同一 `aNN` 内已接纳步骤并沿段内依赖图传播 `stale` |
| `expected_revision` / `idempotency_key` / `actor` / `strict` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`StageSubmitStepResult`，仅 `ok=true` 时返回）**：
  - `stage_id`, `attempt_id`, `step_id`, `accepted: True`
  - `verified_evidence`: `list[EvidenceRefView]`（含 `verified` 或未锁盘暂存态 `staged`）
  - `syntactic_checks`: `list[RuleResultView]`
  - `superseded_evidence_ids`: `list[str]`、`marked_stale_steps`: `list[str]`、`marked_stale_snapshots`: `list[str]`
  - `executed_ops`: `list[ExecutedOpSummary]`、`started_job`: `JobHandleSummary | null`
  - `remaining_steps_in_group`: `int`、`stage_ready_for_check`: `bool`

#### 3.3.5 `stage.check`

- **语义**：写操作；执行检查点（默认 `checkpoint_id = stage_id`）的全量语法级规则（含 `step` 与 `stage` 范围、`builtin` 与 `project_adapted`，依据权威 `rules/rule_set_snapshot.json` 实时核验脚本哈希并施加 `05` 效力封顶）及语义级规则状态汇总（遵守每条规则的 `confirmation_policy`），按非短路聚合与 **`fail > undetermined > pass`** 优先级，**在本次调用内立即原子提交**不可变 `GateVerdict`、复位 `active_verdict_stale=false`、更新 `SFLContext`、`journal.ndjson` 与 `STATE.md`（`revision + 1`）。
  - **支持已结案历史阶段原地只读复验**：除当前处于 `open` 的 attempt 外，**当某历史阶段已结案（`completed`）且因上游规则升级/锁盘导致 `active_verdict_stale=true` 时，允许显式传入该历史 `stage_id` 与原 `attempt_id` 直接调用 `stage.check` 原地只读复验**——不新开 `aNN`、保持历史目录冻结与当前流程位置不变，直接复用原冻结物理证据在新 `rule_set_version` 下追加新不可变 `GateVerdict`（通过时复位 `active_verdict_stale=false`，并解阻可复用下游的复验）。
  - **区分"步骤未完成"与"已完成步骤证据缺失"**：若本段尚有必选前序步骤未完成（或有活跃未入账作业），`stage.check` 直接拒绝并返回 `ok=false`、`code="blocked"`、`error.code="STATE_REQUIRED_STEPS_INCOMPLETE"`（或 `CONFLICT_ACTIVE_JOB_RUNNING`），不产出 `GateVerdict`、不递增 `revision`；若所有必选步骤已完成但磁盘文件缺失/漂移，则按 fail-closed 正常落盘 `GateVerdict`（`undetermined` 或并发硬失败时取 `fail`）并递增 `revision`。
  - **已审批脚本篡改阻断**：若检测到已锁盘（`approved`）适配脚本磁盘 `sha256` 与清单/快照不符，本次原子事务直接落盘 `GateVerdict(verdict="fail")`、置 `SFLContext.integrity="dirty"` 并自动吊销该异常脚本版本。
- **Python 签名**：`service.stage_check(req: StageCheckRequest, ctx: CallContext) -> ServiceResponse[StageCheckResult]`
- **请求参数（`StageCheckRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `stage_id` | `str` | 是 | - | 待验收的当前阶段 ID，或已结案且 `active_verdict_stale=true` 的历史阶段 ID |
| `attempt_id` | `str \| null` | 否 | 当前活跃 attempt | 显式限定目标 attempt；对已结案历史阶段原地复验时建议显式传入原 `attempt_id` |
| `checkpoint_id` | `str \| null` | 否 | `stage_id` | 检查点 ID（默认一段一出口） |
| `recompute_hashes` | `bool` | 否 | `true` | 是否在求值前强制复算全部绑定证据与适配脚本磁盘 `sha256` |
| `expected_revision` / `strict` / `idempotency_key` / `actor` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`StageCheckResult`）**：
  - `verdict`: `GateVerdictView`（严格对齐总览 §5.1 冻结字段：`verdict_id`, `stage_id`, `checkpoint_id`, `attempt_id`, `verdict`, `rule_set_version` (`rsv1:<16hex>`), `checks[]` (`rule_id`, `rule_level`, `rule_origin`, `raw_result?`, `approval_status?`, `script_sha256?`, `result`, `detail: dict`), `evidence_refs: list[EvidenceRefView]`, `judge` (`mcp | human:<id>`), `confirmations: list[ConfirmationRecordView]`, `waiver_ref: None`, `at`）
  - `is_historical_recheck`: `bool`（对已结案且 `active_verdict_stale=true` 阶段原地复验时为 `true`）
  - `promoted_staged_evidence_ids`: `list[str]`（脚本锁盘后由 `staged` 转正为 `verified` 的证据 ID）
  - `failed_rules`: `list[RuleResultView]`
  - `unapproved_adapted_rules`: `list[{rule_id, version, script_sha256, approval_status}]`
  - `pending_semantic_rules`: `list[RuleResultView]`
  - `missing_evidence_ids`: `list[str]`
  - `recommended_route`: `"advance" | "retry" | "rollback" | "confirm" | "approve_rule" | "supplement_evidence"`
  - `recommended_rollback_target`: `str | None`（来自 `03` 按 `priority` 首匹配的 `on_fail` 溯源目标段）

#### 3.3.6 `stage.confirm`

- **语义**：写操作；**正常语义级人工复核动作**（不视为缺陷豁免）。绑定签署人 `signer`（`^human:[A-Za-z0-9._-]+$`）、当前 `attempt_id`、证据哈希钉选 `evidence_refs` 与 `rule_set_version`（`rsv1:<16hex>`），写入不可变 `ConfirmationRecord`，重算并追加新不可变 `GateVerdict`（`judge = signer`，不改写历史 verdict 文件，历史 `waiver_ref` 保持 `null`），在单事务内原子提交（`revision + 1`）。
  - **强绑定双重校验**：
    1. 入参 `rule_set_version` **必须同时等于当前生效规则集版本（`rules/rule_set_snapshot.json`）且等于本段最新 `GateVerdict.rule_set_version`**；若刚通过 `rule.approve` 升级了规则集但尚未重跑 `stage.check`，须先重跑 `stage.check` 生成新版 `GateVerdict` 再确认，否则拒绝并返回 `CONFLICT_EVIDENCE_PIN_MISMATCH`。
    2. 引擎在确认事务内对 `evidence_refs` 中每项证据**实时复算磁盘 `sha256`** 并核验 `freshness == "verified"`，任何失配或文件被替换立即拒绝并返回 `CONFLICT_EVIDENCE_PIN_MISMATCH`（连同变更的 `evidence_id` 列表）。
- **Python 签名**：`service.stage_confirm(req: StageConfirmRequest, ctx: CallContext) -> ServiceResponse[StageConfirmResult]`
- **请求参数（`StageConfirmRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `stage_id` | `str` | 是 | - | 目标阶段 ID |
| `attempt_id` | `str` | 是 | - | 所确认的 attempt ID |
| `checkpoint_id` | `str \| null` | 否 | `stage_id` | 检查点 ID |
| `signer` | `str` | 是 | - | 人工签署人，必须匹配 `^human:[A-Za-z0-9._-]+$`（引擎直接赋 `judge = signer`） |
| `decisions` | `list[SemanticDecision]` | 是 | - | `[{rule_id, decision: "pass"\|"fail", comment, rubric_responses?: list[{question_id, answer, cited_evidence_ids[]}]}]`（至少 1 项，仅限语义规则） |
| `evidence_refs` | `list[EvidenceHashPin]` | 是 | - | `[{evidence_id, sha256}]`，强绑定人工审阅时的证据版本并在事务内实时复算磁盘哈希 |
| `rule_set_version` | `str` | 是 | - | 匹配 `^rsv1:[0-9a-f]{16}$`，必须同时等于当前生效规则集版本与最新 `GateVerdict.rule_set_version` |
| `expected_revision` / `idempotency_key` / `actor` / `strict` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`StageConfirmResult`）**：`confirmation: ConfirmationRecordView`（`confirmation_id`, `stage_id`, `checkpoint_id`, `attempt_id`, `signer`, `rule_ids`, `decision`, `comment`, `rubric_responses`, `evidence_refs`, `rule_set_version`, `at`）、`evidence_pins_verified: True`、`verdict: GateVerdictView`（重算后的最新不可变 `GateVerdict`，其 `confirmations[]` 包含完整 `ConfirmationRecord` 对象列表、`evidence_refs[]` 包含完整 `EvidenceRef` 对象列表、`waiver_ref: null`）。

#### 3.3.7 `stage.update`

- **语义**：写操作；执行注册表允许的四类受控流转动作：
  - **`advance`**：推进至相邻下一段。放行前由 `01` 实时复算本段 `GateVerdict.evidence_refs` 磁盘哈希（失配即置 `integrity="dirty"` 并返回 `STATE_DIRTY_REQUIRES_RECONCILE`），并按 `GateVerdict` / `Waiver` / `active_verdict_stale` / `strict` 裁决：无有效 `pass` 或 `Waiver` 时返回 `ok=false`、`code="blocked"`（`strict=true` 返回 `GATE_STRICT_BLOCKED`，`strict=false` 返回 `GATE_WAIVER_REQUIRED`），**拦截绝不修改 `run_state` 与任何状态、绝不递增 `revision`**。
  - **`finalize_core`**：当全部 8 个 `core` 阶段均处于 `passed`（或有效 `waived`）且无 `stale`、`integrity == "clean"` 时，显式封顶核心交付，将 `run_state` 置为 `"completed"`、`delivery` 置为 `"core_delivered"`（`rev+1`）；**同时保留后续对 `external` 段（`pulsar2_compile` / `board_eval`）直接调用 `stage.enter` 重新激活 run 至 `e2e_verified` 的合法入口**。
  - **`retry`**：结案当前段 `aNN` 并标记当前段 `pending_reenter`（以供下次 `stage.enter` 唯一开启 `aNN+1`），触发整段级下游 `stale` 传播。
  - **`rollback`**：回退至 `target_stage_id`（`idx(target) <= idx(current)`），追加 `rollbacks/` 记录，将 `[target, current]` 区间（含 `target` 自身判定）所有下游阶段、证据、gate 与 Prompt/KB 快照统一标 `stale`。
  - **`stage.update` 绝不直接创建 `aNN`**，只更新 `SFLContext` 的当前位置/待重入/交付状态并追加记录，后续由 `stage.enter` 唯一开启新 `aNN`。
- **Python 签名**：`service.stage_update(req: StageUpdateRequest, ctx: CallContext) -> ServiceResponse[StageUpdateResult]`
- **请求参数（`StageUpdateRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `stage_id` | `str` | 是 | - | 当前所处阶段 ID（`finalize_core` 时通常为最后一个核心段 `compile_config`） |
| `action` | `"advance" \| "retry" \| "rollback" \| "finalize_core"` | 是 | - | 受控流转动作 |
| `target_stage_id` | `str \| null` | `rollback` 时必填 | `null` | 回退目标阶段 ID（`advance`/`retry`/`finalize_core` 时必须为 `null`） |
| `reason` | `str \| null` | `rollback` 时必填 | `null` | 重试、回退或封顶原因，写入审计轨迹与 `rollbacks/` |
| `expected_revision` / `strict` / `idempotency_key` / `actor` | 公共写参数 | `expected_revision` 必填 | - | `strict=true` 时对 `advance` 执行严格拦截（返回 `ok=false`，不改状态不升 `revision`） |

- **响应 `result`（`StageUpdateResult`）**：
  - `action`, `from_stage_id`, `to_stage_id`, `from_attempt_id`, `pending_enter_stage_id`
  - `superseded_attempt_ids: list[str]`, `marked_stale_stages: list[str]`, `marked_stale_snapshots: list[str]`
  - `rollback_record_id: str | null`, `waiver_applied_id: str | null`
  - `delivery`: `DeliveryScope`（`in_progress` / `core_delivered` / `e2e_verified`）

#### 3.3.8 `stage.waive`（仅 CLI / 受信任 Python，MCP 硬禁）

- **语义**：写操作；**Human-only 例外放行动作——`mcp` 通道调用一律返回 `ok=false`、`code="forbidden"`、`error.code="AUTH_WAIVE_CHANNEL_FORBIDDEN"`，`cli` 及携带合法 `signer="human:<id>"` 的受信任进程内 `python` 通道允许**。用于在 `waivers/` 下追加不可变人工签署的 `Waiver` 记录，支持三类 `waiver_kind`（严格对齐 `00` §3.3 与 `01` `WaiverKind`）：
  - `skip_stage`：显式跳过未执行阶段（如本机缺 Pulsar2 时跳过 `pulsar2_compile`）；无 `open` attempt 时**接受 `env.doctor` 返回的带 `sha256` 的 `env_probe_ref` 或 `context/baseline.json` 引用**作为可核验凭据；
  - `advance_with_defect`：带已知 `fail` 缺陷放行（要求当前阶段 `integrity == "clean"`，且脚本篡改触发的 `dirty` 严禁豁免；使用后 `delivery` 不得达 `e2e_verified`）；
  - `override_undetermined`：带未定项（如待确认或缺失可选凭据）例外放行。
  - **不可变性红线**：豁免只追加 `waivers/<waiver_id>.json` 并更新 `StageRuntimeState.active_waiver_ref`，**绝不改写历史不可变 `GateVerdict` 文件（历史 `GateVerdict.waiver_ref` 恒保持 `null`）**。引擎同时校验绑定证据的实时磁盘 `sha256` 与 `freshness != "stale"`。
- **Python 签名**：`service.stage_waive(req: StageWaiveRequest, ctx: CallContext) -> ServiceResponse[StageWaiveResult]`
- **请求参数（`StageWaiveRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `stage_id` | `str` | 是 | - | 被豁免或跳过的阶段 ID |
| `attempt_id` | `str \| null` | `advance_with_defect` / `override_undetermined` 必填 | `null` | 被豁免的 attempt ID（`skip_stage` 未入段时可为 `null`） |
| `waiver_kind` | `"skip_stage" \| "advance_with_defect" \| "override_undetermined"` | 是 | - | 豁免类型（严格对齐 `01` `WaiverKind`） |
| `target_stage_id` | `str \| null` | 否 | `null` | `skip_stage` 跨段跳过时可选声明的落点阶段 ID |
| `signer` | `str` | 是 | - | 签署人，须匹配 `^human:[A-Za-z0-9._-]+$` |
| `reason` | `str` | 是 | - | 豁免理由（`min_length=10`），记入审计与 `waivers/` |
| `evidence_refs` | `list[EvidenceHashPin]` | `advance_with_defect` / `override_undetermined` 必填非空 | `[]` | 绑定的证据哈希清单（`[{evidence_id, sha256}]`，支持引用 `context/baseline.json`）；引擎实时校验哈希且 `freshness != stale` |
| `env_probe_ref` | `EnvProbeRefPin \| null` | `skip_stage` 且 `evidence_refs` 为空时必填 | `null` | `env.doctor` 返回的带 `sha256` 环境探针快照引用（`{probe_id, sha256, probed_at, target_chip, missing_toolchains[]}`），用于无 `open` attempt 时证明外部环境约束 |
| `expected_revision` / `idempotency_key` / `actor` / `strict` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`StageWaiveResult`）**：`waiver_id`、`stage_id`、`attempt_id`、`waiver_kind`、`target_stage_id`、`signer`、`reason`、`evidence_refs`、`env_probe_ref`、`preserved_verdict: GateVerdictView | null`（原样回显未被篡改的历史 `GateVerdict`，其 `waiver_ref` 保持 `null`）、`waiver_path`、`signed_at`。

### 3.4 异步长任务管理：`job.status` / `job.sync` / `job.cancel`

#### 3.4.1 `job.status`

- **语义**：严格只读；探测脱离会话运行的异步长任务（如 PTQ/QAT 训练、QuantONNX 导出、Pulsar2 编译）的实时状态与最新日志尾部，**不改写 `SFLContext` 与 `revision`**。当实时状态已进入终态（`succeeded` / `failed` / `cancelled`）或进程失联（`unknown`）且尚未入账时，`sync_required = true`，并在 `next_actions` 中明确提示调用 `job.sync`。
- **Python 签名**：`service.job_status(req: JobStatusRequest, ctx: CallContext) -> ServiceResponse[JobStatusResult]`
- **请求参数（`JobStatusRequest` 继承 `RunScopedRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `job_id` | `str` | 是 | - | 目标异步作业句柄 ID |
| `tail_log_lines` | `int` | 否 | `30` | 返回日志尾部行数（范围 `0`–`500`） |
| `run_id` / `workspace_dir` / `strict` | 公共可选 | 否 | active run | 目标 run、工作区路径与只读回显 `strict` |

- **响应 `result`（`JobStatusResult`）**：`job_id`, `stage_id`, `attempt_id`, `step_id`, `persisted_status: JobStatus`, `live_status: JobStatus`（`created | running | cancelling | succeeded | failed | cancelled | unknown`）, `synced: bool`, `sync_required: bool`, `pid: int | null`, `exit_code: int | null`, `started_at`, `ended_at`, `elapsed_seconds`, `progress: dict[str, Any] | null`, `log_path`, `log_tail: list[str]`。

#### 3.4.2 `job.sync`

- **语义**：写操作；将已进入终态的异步作业结果正式入账——复算作业输出产物 `sha256`、执行单步语法校验、原子更新作业与阶段状态（`revision + 1`）；若作业成功且后续存在连续内置 `op` 或下一个异步 `job`，自动推进至下一个阻塞点。**若作业仍处于 `running` 或 `cancelling` 非终态，拒绝入账并返回 `ok=false`、`code="conflict"`、`error.code="JOB_STILL_RUNNING"`（不修改状态、不递增 `revision`）**，明确区分"继续轮询"与"作业失败"。
- **Python 签名**：`service.job_sync(req: JobSyncRequest, ctx: CallContext) -> ServiceResponse[JobSyncResult]`
- **请求参数（`JobSyncRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `job_id` | `str` | 是 | - | 已达终态或 `unknown` 态的异步作业 ID |
| `unknown_resolution` | `"mark_failed" \| "reprobe" \| null` | 否 | `null` | 仅当作业处于 `unknown` 失联态时指明处置策略 |
| `expected_revision` / `idempotency_key` / `actor` / `strict` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`JobSyncResult`）**：`job_id`, `stage_id`, `attempt_id`, `step_id`, `final_status`（`succeeded | failed | cancelled | unknown`）, `exit_code`, `verified_evidence: list[EvidenceRefView]`, `syntactic_checks: list[RuleResultView]`, `executed_ops: list[ExecutedOpSummary]`, `started_next_job: JobHandleSummary | null`, `stage_ready_for_check: bool`。

#### 3.4.3 `job.cancel`

- **语义**：写操作；向活跃异步作业进程组发送终止信号并持久化取消状态与审计事件（`revision + 1`）。**仅当确认目标进程组已彻底退出时，才落盘终态 `cancelled` 并释放阶段阻塞**；若温和信号（`SIGTERM`）等待窗口结束后进程仍存活，则落盘 `new_status="cancelling"` 并保持阶段处于 `awaiting_job` 阻塞态，在 `next_actions` 中引导轮询 `job.status` 或显式传 `force=true` 升级强杀，防止双份训练并发写盘。若作业已处于终态则返回 `JOB_ALREADY_TERMINAL`。
- **Python 签名**：`service.job_cancel(req: JobCancelRequest, ctx: CallContext) -> ServiceResponse[JobCancelResult]`
- **请求参数（`JobCancelRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `job_id` | `str` | 是 | - | 待终止的活跃作业 ID |
| `reason` | `str` | 是 | - | 取消原因，记入作业审计事件 |
| `force` | `bool` | 否 | `false` | `false` 发送温和终止信号（`SIGTERM`），`true` 允许升级强杀（`SIGKILL`） |
| `expected_revision` / `idempotency_key` / `actor` / `strict` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`JobCancelResult`）**：`job_id`, `previous_status: JobStatus`, `new_status: Literal["cancelling", "cancelled"]`, `process_exited: bool`, `signal_sent`, `cancelled_at`。

### 3.5 适配规则治理：`rule.*`（5 个工具）

本组 5 个工具完整承接 `05_axera-qat-mcp_gate-rules.md` 定义的项目适配检查脚本生命周期（`draft → validated → approved → superseded / revoked`）与防"自我放行"治理闭环。所有规则状态权威落盘于 `.axq/runs/<run_id>/rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json`，统一由 `SFL Flow Engine`（`01`）原子提交。

#### 3.5.1 `rule.list`

- **语义**：严格只读；查询当前 run 各阶段的生效 `rule_set_version`（`rsv1:<16hex>`）、已挂载 `builtin` 与 `project_adapted` 规则清单、适配脚本版本、`script_sha256` 与 `approval_status`，用于 Agent 检查未锁盘规则或人工审阅前核对摘要。
- **Python 签名**：`service.rule_list(req: RuleListRequest, ctx: CallContext) -> ServiceResponse[RuleListResult]`
- **请求参数（`RuleListRequest` 继承 `RunScopedRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `run_id` / `workspace_dir` / `strict` | 公共可选 | 否 | active run | 目标 run、工作区路径与只读回显 `strict` |
| `stage_id` | `str \| null` | 否 | `null` | 按阶段过滤；省略时返回全部阶段 |
| `rule_origin` | `"builtin" \| "project_adapted" \| null` | 否 | `null` | 按规则来源过滤 |
| `approval_status` | `list[ApprovalStatus] \| null` | 否 | `null` | 按适配脚本审批状态过滤（如 `["draft", "validated"]`） |
| `include_inactive` | `bool` | 否 | `false` | 是否包含 `superseded` / `revoked` 历史版本 |
| `include_snapshot_detail` | `bool` | 否 | `false` | 是否附带当前 `rule_set_snapshot.json` 摘要 |

- **响应 `result`（`RuleListResult`）**：`run_id`、`stage_rule_versions: dict[str, str]`（各阶段当前 `rsv1:<16hex>`）、`rules: list[RuleManifestItemView]`（含 `rule_id`, `stage_id`, `scope`, `step_ids[]`, `rule_level`, `rule_origin`, `required`, `version?`, `script_path?`, `script_sha256?`, `approval_status?`, `author_actor?`, `approved_by?`, `approved_at?`, `approval_ref?`, `params{}`）、`rule_set_snapshot_path: str`。

#### 3.5.2 `rule.register`

- **语义**：写操作（`rev+1`）；在受控目录 `.axq/runs/<run_id>/rules/adapted/<stage_id>/<rule_slug>.v<N>.py` 登记一条新的项目适配检查脚本版本为 `draft` 状态并写入 `rules/adapted/manifest.json`。
  - 强校验：`rule_id` 必须匹配 `^syn\.adapted\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]{2,48}$`；`script_path` 位于受控目录内且无 `..` 路径穿越或外部符号链接；`version` 严格大于既有最大版本号（禁止覆写旧版文件）；服务端实时复算磁盘 `script_sha256` 与请求一致；严格满足 Additive-Only 约束（不得屏蔽或降级 `builtin` 必检规则）。登记 `draft` **不改变当前 `rule_set_version`**，也不允许直接参与门禁求值（未自检脚本触发 `GATE_ADAPTED_RULE_NOT_VALIDATED`）。
- **Python 签名**：`service.rule_register(req: RuleRegisterRequest, ctx: CallContext) -> ServiceResponse[RuleRegisterResult]`
- **请求参数（`RuleRegisterRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `rule_id` | `str` | 是 | - | 适配规则 ID，须匹配 `^syn\.adapted\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]{2,48}$` |
| `stage_id` | `str` | 是 | - | 挂载阶段 `snake_case` ID（须与 `rule_id` 第三段一致） |
| `scope` | `"step" \| "stage"` | 否 | `"stage"` | 执行范围 |
| `step_ids` | `list[str]` | `scope="step"` 时必填非空 | `[]` | 单步范围绑定的步骤 ID 列表 |
| `required` | `bool` | 否 | `true` | 是否为必检规则 |
| `version` | `int` | 是 | - | 单调递增正整数版本（`>= 1`），禁止复用或覆盖既有版本 |
| `script_path` | `str` | 是 | - | 相对 `.axq/` 的受控路径 `runs/<run_id>/rules/adapted/<stage_id>/<rule_slug>.v<N>.py` |
| `script_sha256` | `str` | 是 | - | 64 位小写 hex；服务端实时复算核验一致 |
| `rationale` | `str` | 是 | - | 生成该适配检查规则的业务依据（`min_length=10`） |
| `input_evidence_kinds` | `list[str]` | 是 | - | 声明消费的证据 `kind` 列表（至少 1 项） |
| `params` | `dict[str, Any]` | 否 | `{}` | 确定性静态规则参数 |
| `timeout_sec` | `int` | 否 | `30` | 单次执行超时上限（`1`–`300` 秒） |
| `expected_revision` / `idempotency_key` / `actor` / `strict` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`RuleRegisterResult`）**：`rule_id`、`stage_id`、`version`、`script_path`、`script_sha256`、`approval_status: "draft"`、`manifest_path`、`rule_set_version`（保持原 `rsv1:<16hex>` 不变）；`next_actions` 引导调用 `rule.validate`。

#### 3.5.3 `rule.validate`

- **语义**：写操作（通过时 `rev+1`）；对处于 `draft` 状态的适配脚本执行确定性安全与协议自检：① 核验磁盘 `script_sha256` 与 `manifest.json` 一致；② AST 静态安全检查（0 违规，禁止写盘/网络/危险反射）；③ 只读沙箱最小样例干跑校验退出码与 stdout 合法 `RuleResult` JSON 协议。
  - 自检通过：原子更新 `approval_status = "validated"` 并落盘 `static_check_report`（`rev+1`）；在 `next_actions` 中生成面向人工的 `ax_qat rule approve ...` 命令（提醒：`validated` 状态下 `raw_result=pass` 仍封顶为 `undetermined`）。
  - 自检失败：返回 `ok=false`（对应 `GATE_SANDBOX_MUTATION_VIOLATION`、`GATE_RULE_PROTOCOL_CONFLICT`、`GATE_RULE_TIMEOUT` 或 `GATE_RULE_EXECUTION_ERROR`），不修改 `approval_status`、不递增 `revision`。
- **Python 签名**：`service.rule_validate(req: RuleValidateRequest, ctx: CallContext) -> ServiceResponse[RuleValidateResult]`
- **请求参数（`RuleValidateRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `rule_id` | `str` | 是 | - | 目标适配规则 ID |
| `version` | `int` | 是 | - | 待自检版本号（`>= 1`） |
| `sample_evidence_refs` | `list[EvidenceHashPin] \| null` | 否 | `null` | 可选只读干跑证据样本；省略时使用最小合约样本 |
| `timeout_sec` | `int \| null` | 否 | `null` | 可选干跑超时覆盖（`1`–`300` 秒） |
| `expected_revision` / `idempotency_key` / `actor` / `strict` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`RuleValidateResult`）**：`rule_id`、`stage_id`、`version`、`script_sha256`、`previous_status`、`approval_status: "validated"`、`static_check_report: {passed: True, checked_at, ast_violations: [], dry_run_protocol_ok: True, duration_ms}`。

#### 3.5.4 `rule.approve`（仅 CLI / 受信任 Python，MCP 硬禁）

- **语义**：写操作（`rev+1`）；**Human-only 锁盘审批动作——`mcp` 通道调用一律返回 `ok=false`、`code="forbidden"`、`error.code="AUTH_RULE_APPROVE_FORBIDDEN"`，`cli` 及携带合法 `signer="human:<id>"` 的受信任进程内 `python` 通道允许**。
  - 前置校验：① 通道授权与 `signer` 格式合法；② 目标版本处于 `validated` 状态（若为 `draft` 返回 `GATE_ADAPTED_RULE_NOT_VALIDATED`，若已 `superseded`/`revoked` 返回 `GATE_RULE_VERSION_INACTIVE`）；③ 请求钉选的 `script_sha256` 与 `manifest.json` 及磁盘实时复算哈希三方一致（失配返回 `GATE_SCRIPT_HASH_MISMATCH`）。
  - 单事务原子提交（`rev+1`）：追加不可变 `rules/approvals/<approval_id>.json`；将脚本文件置只读（`0444`）；将该版本置为 `approved`（同 `rule_id` 既有 `approved` 旧版自动置为 `superseded`）；重新计算并写入 `rules/rule_set_snapshot.json` 与新的内容寻址 `rule_set_version`（`rsv1:<16hex>`）；**将挂载阶段及下游阶段的 `active_verdict_stale` 置为 `true` 并将依赖快照标 `stale`（不标未变动的物理证据为 `stale`）**。
  - 审批后下一步：须先重跑 `stage.check` 以基于新 `rule_set_version` 签发最新 `GateVerdict`（可复用原冻结物理证据）；若仍有待人审语义项再调用 `stage.confirm`。
- **Python 签名**：`service.rule_approve(req: RuleApproveRequest, ctx: CallContext) -> ServiceResponse[RuleApproveResult]`
- **请求参数（`RuleApproveRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `rule_id` | `str` | 是 | - | 目标适配规则 ID |
| `version` | `int` | 是 | - | 待锁盘版本号（须处于 `validated`） |
| `script_sha256` | `str` | 是 | - | 人工审阅确认的 64 位小写 hex 摘要，防止审阅后被替换 |
| `signer` | `str` | 是 | - | 人工签署人，必须匹配 `^human:[A-Za-z0-9._-]+$` |
| `comment` | `str` | 是 | - | 审批结论与审阅说明（`min_length=5`） |
| `expected_revision` / `idempotency_key` / `actor` / `strict` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`RuleApproveResult`）**：`approval_id`、`rule_id`、`stage_id`、`version`、`script_sha256`、`approval_status: "approved"`、`superseded_version: int | null`、`previous_rule_set_version: str`、`new_rule_set_version: str`（`rsv1:<16hex>`）、`marked_verdict_stale_stages: list[str]`、`marked_stale_snapshots: list[str]`、`approval_path`、`approved_by`、`approved_at`。

#### 3.5.5 `rule.revoke`（仅 CLI / 受信任 Python，MCP 硬禁）

- **语义**：写操作（`rev+1`）；**Human-only 吊销动作——`mcp` 通道调用一律返回 `ok=false`、`code="forbidden"`、`error.code="AUTH_RULE_APPROVE_FORBIDDEN"`，`cli` 及携带合法 `signer="human:<id>"` 的受信任进程内 `python` 通道允许**。将指定版本脚本由 `draft | validated | approved` 置为终态 `revoked`；若被吊销版本属于当前生效规则集，单事务内重新计算 `rule_set_version`（`rsv1:<16hex>`）、更新 `rules/rule_set_snapshot.json`，并将受影响阶段及下游阶段 `active_verdict_stale` 置 `true`、依赖快照标 `stale`（不标未变动物理证据为 `stale`）。
- **Python 签名**：`service.rule_revoke(req: RuleRevokeRequest, ctx: CallContext) -> ServiceResponse[RuleRevokeResult]`
- **请求参数（`RuleRevokeRequest` 继承 `WriteToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `rule_id` | `str` | 是 | - | 目标适配规则 ID |
| `version` | `int` | 是 | - | 待吊销版本号 |
| `signer` | `str` | 是 | - | 人工签署人，必须匹配 `^human:[A-Za-z0-9._-]+$` |
| `reason` | `str` | 是 | - | 吊销理由（`min_length=5`） |
| `expected_revision` / `idempotency_key` / `actor` / `strict` | 公共写参数 | `expected_revision` 必填 | - | 见 §2.2 |

- **响应 `result`（`RuleRevokeResult`）**：`revocation_id`、`rule_id`、`stage_id`、`version`、`previous_status: ApprovalStatus`、`approval_status: "revoked"`、`previous_rule_set_version: str`、`new_rule_set_version: str`、`marked_verdict_stale_stages: list[str]`、`marked_stale_snapshots: list[str]`、`revoked_by`、`revoked_at`。

### 3.6 知识库辅助检索：`kb.search`（可选）

- **语义**：严格只读、可选挂载的辅助检索工具。阶段入段时服务端已自动预取知识快照，本工具专供执行遇错或排查精度掉点时按 `error_code`、`rule_id`、芯片与算子症状执行二次确定性图/标签检索。所有结果强制标记 `advisory: true`；未命中时显式返回 `total_hits: 0` 与 `no_match_reason`，绝不编造依据。
- **Python 签名**：`service.kb_search(req: KbSearchRequest, ctx: CallContext) -> ServiceResponse[KbSearchResult]`
- **请求参数（`KbSearchRequest` 继承 `BaseToolRequest`）**：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `query` | `str \| null` | 否 | `null` | 关键词或算子症状检索串（与结构化过滤条件至少提供一项） |
| `stage_id` | `str \| null` | 否 | `null` | 按阶段过滤（`snake_case`） |
| `chip` | `str \| null` | 否 | `null` | 按芯片过滤（如 `AX650N`、`AX620E`） |
| `model_domain` | `str \| null` | 否 | `null` | 按模型域过滤（如 `detection`、`ocr`） |
| `error_code` | `str \| null` | 否 | `null` | 按 §4.2 权威闭集精确 `ErrorCode` 反查排障文档 |
| `rule_id` | `str \| null` | 否 | `null` | 按 `05` 命名空间 `rule_id` 反查对应经验条目 |
| `run_id` | `str \| null` | 否 | `null` | 可选，仅作只读上下文补全 `chip`/`stage_id`/`model_domain` |
| `top_k` | `int` | 否 | `5` | 返回条目上限（范围 `1`–`20`） |
| `workspace_dir` / `strict` | 公共可选 | 否 | - | 见 §2.2 |

- **响应 `result`（`KbSearchResult`）**：`corpus_version`、`advisory: True`、`total_hits: int`、`hits: list[{doc_id, anchor, title, advisory: True, stage_ids[], chips[], error_codes[], evidence_level, excerpt, graph_path?}]`、`no_match_reason: str | None`。

---

## 4. 权威分层错误码闭集（`ErrorCode`）与跨专题对接

### 4.1 命名规则与三层映射

错误码采用 `<DOMAIN_PREFIX>_<SPECIFIC_REASON>`（全大写 `UPPER_SNAKE_CASE`），按 12 个错误域划分前缀；§4.2 为全系统唯一权威错误码闭集（`01` / `03` / `04` / `05` 均严格引用本闭集），每个 `ErrorCode` 静态唯一映射到一个 11 值 `ResponseCode` 与一个 CLI 退出码，严重度严格限定为 **`error | fatal`** 两级：

- `INPUT_*` → `invalid_input`（退出码 `2`）
- `AUTH_*` → `forbidden`（退出码 `7`）
- `STATE_*` → 依语义映射 `not_found`（`3`）、`blocked`（`4`）或 `conflict`（`6`，如 `STATE_SNAPSHOT_STALE`、`STATE_REPLACE_ACCEPTED_REQUIRED`）
- `CONFLICT_*` → `conflict`（退出码 `6`）
- `GATE_*` → 依语义映射 `blocked`（`4`）或 `gate_failed`（`5`）
- `EVIDENCE_*` → 依语义映射 `invalid_input`（`2`，路径越界）、`not_found`（`3`，文件缺失）或 `gate_failed`（`5`，哈希失配）
- `JOB_*` → 依语义映射 `not_found`（`3`）、`conflict`（`6`）或 `job_failed`（`8`）
- `ENV_*` → `env_unavailable`（退出码 `9`）
- `REGISTRY_*` → `invalid_input`（`2`）或 `not_found`（`3`）
- `STORAGE_*` → `storage_error`（退出码 `10`）
- `KB_*` → 依语义映射 `invalid_input`（`2`，语料引用非法错误码）、`not_found`（`3`，缺失必读文档）或 `storage_error`（`10`，语料不可读/加载或完整性校验失败）
- `INTERNAL_*` → `internal_error`（退出码 `11`）

### 4.2 全量 `ErrorCode` 权威闭集规范表

| `ErrorCode` | `domain` | `ResponseCode` | CLI 退出码 | `severity` | `retryable` | `retry_strategy` | 触发场景与处置约定 | 附带 `rule_id` / `kb_refs` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `INPUT_VALIDATION_ERROR` | `input` | `invalid_input` | `2` | `error` | 是 | `fix_input` | Pydantic 类型、范围、正则校验失败，或非 `dry_run` 遗漏 `expected_revision` | 可选 |
| `INPUT_UNKNOWN_FIELD` | `input` | `invalid_input` | `2` | `error` | 是 | `fix_input` | 传入未声明字段（含尝试伪造 `channel`） | 否 |
| `INPUT_INVALID_STAGE_ID` | `input` | `invalid_input` | `2` | `error` | 是 | `fix_input` | `stage_id` 非合法 `snake_case`（如误传 `S2` 简写） | 否 |
| `INPUT_MISSING_REQUIRED_CONSTRAINT` | `input` | `invalid_input` | `2` | `error` | 是 | `fix_input` | `run.init` 缺少芯片、评估指标或精度门槛等必填约束 | 可选 |
| `AUTH_WAIVE_CHANNEL_FORBIDDEN` | `auth` | `forbidden` | `7` | `error` | 否 | `human_action` | `channel="mcp"` 调用 `stage.waive`，无条件拦截并输出 CLI 豁免指引 | 可选 |
| `AUTH_RULE_APPROVE_FORBIDDEN` | `auth` | `forbidden` | `7` | `error` | 否 | `human_action` | `channel="mcp"` 调用 `rule.approve` 或 `rule.revoke`，无条件拦截并输出 CLI 审批/吊销指引 | 可选 |
| `AUTH_CONFIRM_CHANNEL_RESTRICTED` | `auth` | `forbidden` | `7` | `error` | 否 | `human_action` | 默认策略下 `channel="mcp"` 调用 `stage.confirm`，提示人工经 CLI 确认 | 否 |
| `AUTH_SELF_CONFIRM_FORBIDDEN` | `auth` | `forbidden` | `7` | `error` | 否 | `human_action` | `stage.confirm` / `stage.waive` / `rule.approve` / `rule.revoke` 传入 `agent:*` 或 `mcp:*` 作为 `signer` | 否 |
| `AUTH_INVALID_SIGNER_FORMAT` | `auth` | `forbidden` | `7` | `error` | 是 | `fix_input` | `signer` 不符合 `^human:[A-Za-z0-9._-]+$` 格式 | 否 |
| `STATE_RUN_NOT_FOUND` | `state` | `not_found` | `3` | `error` | 否 | `fix_input` | 指定 `run_id` 不存在或 `.axq/index.json` 无活跃 run | 否 |
| `STATE_STAGE_NOT_ENTERED` | `state` | `blocked` | `4` | `error` | 是 | `fix_input` | 未调 `stage.enter` 即调 `submit_step` / `check` / `confirm` | 否 |
| `STATE_ATTEMPT_NOT_OPEN` | `state` | `blocked` | `4` | `error` | 是 | `retry_stage` | 指定 `attempt_id` 已关闭或已被 `superseded`（且不符合历史原地复验条件） | 否 |
| `STATE_REQUIRED_STEPS_INCOMPLETE` | `state` | `blocked` | `4` | `error` | 是 | `retry_step` | 本段必选前序步骤尚未完成即调用 `stage.check`（区别于已完成步骤证据缺失），不产 `GateVerdict`、不升 `revision` | 否 |
| `STATE_REPLACE_ACCEPTED_REQUIRED` | `state` | `conflict` | `6` | `error` | 是 | `fix_input` | 对当前 `aNN` 内已接纳步骤重提产物但未显式传 `replace_accepted=true` | 否 |
| `STATE_INVALID_TRANSITION` | `state` | `blocked` | `4` | `error` | 否 | `fix_input` | 试图跨段推进、非法回退目标、未达核心交付封顶条件调 `finalize_core` 或违反状态机流转表 | 可选 |
| `STATE_UPSTREAM_NOT_PASSED` | `state` | `blocked` | `4` | `error` | 否 | `human_action` | `stage.enter` 发现上游阶段既未 `pass`（或 `active_verdict_stale=true`）也无有效 `Waiver` | 可选 |
| `STATE_DIRTY_REQUIRES_RECONCILE` | `state` | `blocked` | `4` | `error` | 是 | `reconcile_first` | `SFLContext.integrity == "dirty"`（含 `advance`/`enter` 复算上游证据哈希失配触发），禁止推进或跨段入段，要求先修复并 `run.reconcile` | 可选 |
| `STATE_SNAPSHOT_STALE` | `state` | `conflict` | `6` | `error` | 是 | `refresh_snapshot` | `stage.next` 实时指纹比对或读取发现当前活跃 Prompt/KB 快照已 `stale`，拒返过期 `TaskPack` 并在 `details.stale_reasons[]` 说明原因、引导 `stage.refresh` | 否 |
| `STATE_EXTERNAL_STAGE_UNAVAILABLE` | `state` | `blocked` | `4` | `error` | 否 | `human_action` | 尝试以 `local` 模式进入缺少本地外部工具链（Pulsar2/板端）的 `external` 段（可改用 `execution_mode="external_intake"` 或 `stage.waive(skip_stage)`） | 是 |
| `CONFLICT_REVISION_MISMATCH` | `conflict` | `conflict` | `6` | `error` | 是 | `refresh_revision` | `expected_revision` 与磁盘当前 `SFLContext.revision` 不一致；`details` 返回 `actual_revision` | 否 |
| `CONFLICT_IDEMPOTENCY_PAYLOAD_MISMATCH` | `conflict` | `conflict` | `6` | `error` | 否 | `fix_input` | 复用既有 `idempotency_key`（含 `run.init` 三元组）但请求体指纹不同 | 否 |
| `CONFLICT_RUN_ALREADY_EXISTS` | `conflict` | `conflict` | `6` | `error` | 否 | `fix_input` | `run.init` 指定的非空 run 目录已存在且未命中幂等重放，拒绝覆盖 | 否 |
| `CONFLICT_ACTIVE_JOB_RUNNING` | `conflict` | `conflict` | `6` | `error` | 是 | `poll_later` | 仍有未入账或运行中（含 `cancelling`）异步作业时尝试 `stage.check` / `stage.update` | 否 |
| `CONFLICT_EVIDENCE_PIN_MISMATCH` | `conflict` | `conflict` | `6` | `error` | 是 | `refresh_revision` | `stage.confirm` / `stage.waive` 钉选的证据实时磁盘 `sha256`、`freshness` 或 `rule_set_version`（须同时匹配生效规则集与最新 verdict）不一致 | 否 |
| `GATE_SYNTACTIC_FAILED` | `gate` | `gate_failed` | `5` | `error` | 是 | `retry_step` | `stage.submit_step` 单步语法规则不通过；不递增 `revision`，就地修正重提 | **是（`rule_id` + `kb_refs`）** |
| `GATE_STRICT_BLOCKED` | `gate` | `blocked` | `4` | `error` | 否 | `human_action` | `strict=true` 下 `stage.update(advance)` 或 `stage.enter` 遇到未 `pass`（或 `active_verdict_stale=true`）且无有效 `Waiver` 的 gate；不修改状态、不递增 `revision` | **是** |
| `GATE_WAIVER_REQUIRED` | `gate` | `blocked` | `4` | `error` | 否 | `human_action` | 默认模式下 `stage.update(advance)` 遇到 `fail` / `undetermined` 且未签发有效 `Waiver` | **是** |
| `GATE_ADAPTED_RULE_NOT_VALIDATED` | `gate` | `blocked` | `4` | `error` | 是 | `fix_input` | 项目适配脚本仍处于 `draft` 尚未通过 `rule.validate` 自检，禁止作为门禁规则执行或审批 | **是** |
| `GATE_ADAPTED_RULE_UNAPPROVED` | `gate` | `blocked` | `4` | `error` | 否 | `human_action` | 项目适配脚本仅处于 `validated` 尚未经 Human `rule.approve` 锁盘，`raw_result=pass` 被封顶为 `undetermined` | **是** |
| `GATE_SEMANTIC_CONFIRM_REQUIRED` | `gate` | `blocked` | `4` | `error` | 否 | `human_action` | 存在必审语义规则尚未获有效 `stage.confirm` 人工确认（或旧确认因证据/规则变更已失效） | **是** |
| `GATE_RULE_VERSION_INACTIVE` | `gate` | `blocked` | `4` | `error` | 是 | `fix_input` | 引用或尝试操作已处于 `superseded` 或 `revoked` 状态的失效规则版本 | **是** |
| `GATE_RULE_TIMEOUT` | `gate` | `gate_failed` | `5` | `error` | 是 | `retry_step` | 内置规则、外部 CLI 或项目适配脚本执行超过 `timeout_sec` 被强杀 | **是** |
| `GATE_RULE_PROTOCOL_CONFLICT` | `gate` | `gate_failed` | `5` | `error` | 是 | `fix_input` | 规则脚本输出违反 `05` 统一执行协议（非约定 JSON、退出码与 `result` 冲突或缺失必填字段） | **是** |
| `GATE_RULE_EXECUTION_ERROR` | `gate` | `gate_failed` | `5` | `error` | 是 | `retry_step` | 校验工具或项目适配脚本运行期崩溃或异常退出 | **是** |
| `GATE_SANDBOX_MUTATION_VIOLATION` | `gate` | `gate_failed` | `5` | `fatal` | 否 | `reconcile_first` | 适配脚本违反只读沙箱约束企图写盘或篡改工作区，触发安全阻断、`integrity="dirty"` 并吊销脚本 | **是** |
| `GATE_SCRIPT_HASH_MISMATCH` | `gate` | `gate_failed` | `5` | `fatal` | 否 | `reconcile_first` | `05` 已锁盘项目适配脚本磁盘 `sha256` 与清单/快照不符（防篡改阻断：当次落盘 `fail` + `integrity="dirty"` + 自动吊销） | **是** |
| `EVIDENCE_OUTSIDE_ALLOWED_PATH` | `evidence` | `invalid_input` | `2` | `error` | 是 | `fix_input` | 产物引用越出允许的 `.axq/runs/<run_id>/` 或规范化外部路径安全边界（防路径穿越） | 否 |
| `EVIDENCE_FILE_MISSING` | `evidence` | `not_found` | `3` | `error` | 是 | `retry_step` | 提交或核验引用的磁盘产物路径不存在 | 可选 |
| `EVIDENCE_HASH_MISMATCH` | `evidence` | `gate_failed` | `5` | `error` | 是 | `retry_step` | 服务端复算的磁盘文件 `sha256` 与调用方声明值不一致 | 可选 |
| `JOB_NOT_FOUND` | `job` | `not_found` | `3` | `error` | 否 | `fix_input` | 指定 `job_id` 在当前 run 中不存在 | 否 |
| `JOB_STILL_RUNNING` | `job` | `conflict` | `6` | `error` | 是 | `poll_later` | 对仍处于 `running` 或 `cancelling` 状态的作业调用 `job.sync` | 否 |
| `JOB_ALREADY_TERMINAL` | `job` | `conflict` | `6` | `error` | 否 | `none` | 对已达终态的作业调用 `job.cancel` | 否 |
| `JOB_ALREADY_SYNCED` | `job` | `conflict` | `6` | `error` | 否 | `none` | 对已完成入账的作业重复调用 `job.sync`（未带原 `idempotency_key`） | 否 |
| `JOB_STATUS_UNKNOWN` | `job` | `job_failed` | `8` | `error` | 是 | `human_action` | 进程失联无法确认存活，须携带 `unknown_resolution` 或执行 `run.reconcile` | 是 |
| `JOB_LAUNCH_FAILED` | `job` | `job_failed` | `8` | `error` | 是 | `retry_step` | 后台作业启动失败（命令不存在、权限不足或资源受限） | 是 |
| `JOB_CANCEL_FAILED` | `job` | `job_failed` | `8` | `error` | 是 | `human_action` | 向目标进程组发送终止信号失败 | 否 |
| `ENV_TOOL_MISSING` | `env` | `env_unavailable` | `9` | `error` | 否 | `human_action` | 缺少必需外部命令或 Python 校验器（如 `AXERA_QUANT_SPEC`、`pulsar2`） | 是 |
| `ENV_VERSION_INCOMPATIBLE` | `env` | `env_unavailable` | `9` | `error` | 否 | `human_action` | 关键依赖版本不兼容（如 PyTorch/ONNXRuntime/Pulsar2 版本越界） | 是 |
| `ENV_REPO_NOT_ACCESSIBLE` | `env` | `env_unavailable` | `9` | `error` | 否 | `fix_input` | `target_repo` 路径不可读或不存在 | 否 |
| `REGISTRY_SPEC_INVALID` | `registry` | `invalid_input` | `2` | `fatal` | 否 | `fix_input` | 声明式 `StageSpec` 文件未通过 Pydantic/Schema 校验、依赖环校验或 Additive-Only 超集校验 | 否 |
| `REGISTRY_STAGE_NOT_FOUND` | `registry` | `not_found` | `3` | `error` | 否 | `fix_input` | 请求的 `stage_id` 未在当前 run 注册表中声明 | 否 |
| `REGISTRY_HANDLER_NOT_FOUND` | `registry` | `not_found` | `3` | `fatal` | 否 | `fix_input` | 阶段规格引用的 `handler_id` 未绑定 Python 函数 | 否 |
| `STORAGE_LOCK_TIMEOUT` | `storage` | `storage_error` | `10` | `error` | 是 | `refresh_revision` | 获取 run 目录排他文件锁超时 | 否 |
| `STORAGE_ATOMIC_WRITE_FAILED` | `storage` | `storage_error` | `10` | `fatal` | 否 | `reconcile_first` | 原子写盘或 `fsync` 失败（磁盘满/权限错误） | 否 |
| `STORAGE_CORRUPTED_SSOT` | `storage` | `storage_error` | `10` | `fatal` | 否 | `reconcile_first` | `SFLContext.json` 或 `journal.ndjson` 解析损坏或哈希链断裂 | 否 |
| `KB_UNKNOWN_ERROR_CODE` | `kb` | `invalid_input` | `2` | `error` | 是 | `fix_input` | 本地知识库文档 front-matter 或图谱节点引用了未在本闭集登记的错误码（加载期/CI 失败） | 否 |
| `KB_REQUIRED_DOC_MISSING` | `kb` | `not_found` | `3` | `error` | 否 | `human_action` | `StageSpec.required_doc_ids` 声明的必读文档缺失、非 `active` 或校验损坏，阻断 `stage.enter` / `stage.refresh` | 否 |
| `KB_CORPUS_UNAVAILABLE` | `kb` | `storage_error` | `10` | `error` | 否 | `human_action` | 本地知识库目录缺失或不可读（入段阶段必需快照无法生成） | 否 |
| `KB_CORPUS_LOAD_ERROR` | `kb` | `storage_error` | `10` | `error` | 否 | `human_action` | 知识库文档 Schema、图谱节点边引用或模板变量绑定加载校验失败（fail-fast） | 否 |
| `KB_CORPUS_INTEGRITY_ERROR` | `kb` | `storage_error` | `10` | `fatal` | 否 | `human_action` | 知识库 `manifest.yaml` 内容指纹或 Prompt 不可变验收区（Section 4）完整性哈希校验不符 | 否 |
| `INTERNAL_UNEXPECTED_ERROR` | `internal` | `internal_error` | `11` | `fatal` | 否 | `none` | 未分类内部异常；对外隐藏敏感栈路径并在 `details.request_id` 提供定位号 | 否 |

> 严重度统一说明：`ErrorDetail.severity` 在全系统仅允许 `error` 与 `fatal` 两值，不引入其他严重度字面量；所有 `01` / `04` / `05` 产生的结构化错误在对外封装时均须严格落入上述闭集。

### 4.3 与 `04` 知识库（`kb_refs` / `error_codes`）及 `05` 规则体系（`rule_id`）的对接约定

1. **`04` 文档 front-matter `error_codes` 严格引用 §4.2 闭集**：`04` 中每篇本地 Markdown 知识文档的 YAML front-matter `error_codes` 字段必须直接填写 §4.2 中的精确 `ErrorCode` 字符串（例如 `["GATE_SYNTACTIC_FAILED", "GATE_ADAPTED_RULE_UNAPPROVED", "ENV_VERSION_INCOMPATIBLE"]`），加载器发现未登记码时立即触发 `KB_UNKNOWN_ERROR_CODE`。
2. **`ErrorDetail.kb_refs[]` 锚点与 `doc_id` 承载格式（严格对齐 `04`）**：
   - `doc_id`：由 `04` 定义的点分逻辑标识，正则 **`^[a-z0-9][a-z0-9._-]{2,79}$`**（禁止 `/` 路径分隔符，推荐 `kb.<category>.<slug>`，例如 `kb.qat.calib_eval_isolation`、`kb.qat.regional_module_types`、`kb.qat.axera_quant_spec_errors`）；
   - `anchor`：**不带前导 `#` 的全小写 ASCII `kebab-case` slug**（正则 `^[a-z0-9]+(?:-[a-z0-9]+)*$`，长度 `3`–`64`，例如 `disjoint-split-checklist`、`supported-module-type-list`、`zero-point-range`；引用整篇文档固定填 `"top"`）；在人读文本或 URI 中渲染时统一拼装为 `kb://<doc_id>#<anchor>`；
   - `title`：面向 Agent 与人的简短条目标题；
   - `advisory`：常量 `true`，由 `KbRef` 模型强约束，明确该链接仅用于辅助定位，绝不改变 `GateVerdict` 真值。
3. **`ErrorDetail.rule_id` 对接 `05` 与 `03` 统一命名空间**：
   - 全文与接口层严格采用 `05` 定义的四类 `rule_id` 命名空间：
     - 通用内置语法规则：`syn.builtin.<name>`（如 `syn.builtin.evidence_exists_and_hash`、`syn.builtin.quant_observer_and_module_type`、`syn.builtin.calib_eval_disjoint`、`syn.builtin.axera_quant_spec_verify`）；
     - 项目适配语法脚本：`syn.adapted.<stage_id>.<rule_slug>`（如 `syn.adapted.qdq_compliance.yolo26_attn_s8`）；
     - 通用内置语义规则：`sem.builtin.<name>`（如 `sem.builtin.eval_protocol_consistency`、`sem.builtin.qdq_warning_disposition`、`sem.builtin.accuracy_target_acceptance`）；
     - 阶段专属语义规则：`sem.stage.<stage_id>.<name>`（如 `sem.stage.ptq_baseline.calib_split_audit`）。
   - **校准/评估集隔离双层口径**：机器可确定的样本清单/路径零交集核验归属语法级 **`syn.builtin.calib_eval_disjoint`**，完整评估协议与预处理/后处理口径一致性人工复核归属语义级 **`sem.builtin.eval_protocol_consistency`**，两者分层互补、互不替代。
   - 当 `stage.submit_step` 发生多条单步语法错误时，`ErrorDetail.rule_id` 承载主阻断规则 ID，完整逐条失败明细写入 `ErrorDetail.details.failed_checks[]`（每项包含 `rule_id`, `detail`, `kb_refs[]`），同时顶层 `blocked_by[]` 展开全部阻断项。

---

## 5. `CLI (ax_qat)` 命令行接口规范

### 5.1 全局选项与配置优先级

CLI 入口命令为 `ax_qat`，所有子命令共享以下全局选项（优先级：**命令行显式参数 > 环境变量 > `.axq/index.json` 默认值**）：

| 全局选项 | 短参 | 环境变量 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `--workspace` | `-w` | `AXQ_WORKSPACE` | `path` | 当前工作目录 | 包含 `.axq/` 的工作区根目录 |
| `--run` | - | `AXQ_RUN_ID` | `str` | active run | 指定目标 `run_id`；省略时读取 `.axq/index.json` 的活跃指针 |
| `--json` | - | `AXQ_JSON` | `flag` | `false` | 向 `stdout` 输出单一标准 `ServiceResponse` JSON（无 ANSI 颜色） |
| `--strict` | - | `AXQ_STRICT` | `flag` | `false` | 请求级严格模式开关，透传至 `BaseToolRequest.strict` 与 `CallContext.strict`（只读命令仅回显不拦截） |
| `--dry-run` | - | - | `flag` | `false` | 只读预演模式；原生支持于 `resume` 与 `reconcile`，用于其余不支持该选项的写命令时返回 `INPUT_VALIDATION_ERROR` |
| `--expected-revision` | `-r` | - | `int` | - | 写命令（含非 `--dry-run` 的 `resume` / `reconcile`）乐观并发版本号；非交互终端/CI 下必传，避免 TOCTOU 竞争 |
| `--idempotency-key` | - | - | `str` | `null` | 写命令幂等键（`init` 与 CI 重试脚本强烈建议传入） |
| `--actor` | - | `AXQ_ACTOR` | `str` | `human:<user>` | 覆写默认调用者标识 |
| `--verbose` / `--quiet` | `-v` / `-q` | - | `flag` | `false` | 调整诊断日志级别（仅输出至 `stderr`，绝不污染 `stdout`） |

> 交互式终端体验与并发安全平衡：`Python Service API` 对必写工具及非 `dry_run` 的 `run.resume`/`run.reconcile` 始终强制要求 `expected_revision`。CLI 在非 TTY 或 `--json` 模式下要求显式传入 `--expected-revision`；在交互式人工终端中，仅当用户显式附加 `--use-current-revision` 时才允许 CLI 先只读获取当前 `revision` 并在确认后提交，绝不静默跳过并发检查。

### 5.2 子命令完整映射表（23 个工具 + 2 个运维扩展）

与 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md) §3.2 严格一一对应，另提供两个不占业务工具号的 CLI 运维子命令（`mcp serve`、`schema export`）：

| CLI 子命令 | 映射工具 | 关键专属参数 | `--strict` / `--dry-run` | 典型用法示例 |
| --- | --- | --- | --- | --- |
| `ax_qat doctor` | `env.doctor` | `--repo <path>`、`--chip <chip>`、`--probe <name>...` | 回显 / 不适用 | `ax_qat doctor --repo /path/to/repo --chip AX650N --json` |
| `ax_qat init` | `run.init` | `--project`、`--repo`、`--model`、`--domain`、`--chip`、`--eval-spec <json\|@file>`、`--profile`、`--run-id`、`--idempotency-key` | 回显 / 不适用 | `ax_qat init --project yolo26n --repo . --model yolo26n --domain detection --chip AX650N --eval-spec @eval.json --idempotency-key init-yolo26n-01` |
| `ax_qat status` | `run.status` | `--stages` / `--no-stages`、`--jobs`、`--evidence` | 回显 / 不适用 | `ax_qat status --run run_20261127_yolo26n --evidence --json` |
| `ax_qat export` | `run.export` | `--format json\|bundle_tar_gz\|markdown_summary`、`-o/--out <path>`、`--include-journal` | 回显 / 不适用 | `ax_qat export --run run_20261127_yolo26n --format bundle_tar_gz -o handoff.tar.gz` |
| `ax_qat resume` | `run.resume` | `--run <id>`（必填）、`--reconcile/--no-reconcile`、`-r <rev>`（非 `--dry-run` 必填） | 回显 / **原生支持** | `ax_qat resume --run run_20261127_yolo26n -r 25 --json` |
| `ax_qat reconcile` | `run.reconcile` | `--stage <stage_id>`、`--verify-hashes/--no-verify-hashes`、`--probe-jobs/--no-probe-jobs`、`-r <rev>`（非 `--dry-run` 必填） | 回显 / **原生支持** | `ax_qat reconcile --run run_20261127_yolo26n --dry-run --json` |
| `ax_qat stage enter` | `stage.enter` | `--stage <stage_id>`、`--execution-mode local\|external_intake`、`--refresh-kb`、`-r <rev>` | **生效** / 不适用 | `ax_qat stage enter --stage pulsar2_compile --execution-mode external_intake -r 28 --strict` |
| `ax_qat stage next` | `stage.next` | `--stage <stage_id>`、`--max-kb <n>` | 回显 / 不适用 | `ax_qat stage next --json` |
| `ax_qat stage refresh` | `stage.refresh` | `--stage <stage_id>`、`--attempt <aNN>`、`--task-group <tg>`、`--force`、`-r <rev>` | 回显 / 不适用 | `ax_qat stage refresh --stage quant_config_design --attempt a01 -r 8 --json` |
| `ax_qat stage submit` | `stage.submit_step` | `--stage`、`--attempt`、`--step`、`--artifacts <json\|@file>`、`--metrics <json\|@file>`、`--summary`、`--replace-accepted`、`-r <rev>` | 回显 / 不适用 | `ax_qat stage submit --stage quant_config_design --attempt a01 --step author_quant_config --artifacts @arts.json --summary "init regional config" -r 7` |
| `ax_qat stage check` | `stage.check` | `--stage`、`--attempt`、`--checkpoint`、`--recompute-hashes/--no-recompute-hashes`、`-r <rev>` | 回显 / 不适用 | `ax_qat stage check --stage ptq_baseline --attempt a01 -r 11 --json` |
| `ax_qat stage confirm` | `stage.confirm` | `--stage`、`--attempt`、`--signer`、`--decisions <json\|@file>`、`--evidence-refs <json\|@file>`、`--rule-set-version <rsv1:...>`、`-r <rev>` | 回显 / 不适用 | `ax_qat stage confirm --stage ptq_baseline --attempt a01 --signer human:alice --decisions @dec.json --evidence-refs @pins.json --rule-set-version rsv1:7a3c9e12b40f81d2 -r 12` |
| `ax_qat stage update` | `stage.update` | `--stage`、`--action advance\|retry\|rollback\|finalize_core`、`--target <stage_id>`、`--reason`、`-r <rev>` | **生效（`advance`）** / 不适用 | `ax_qat stage update --stage compile_config --action finalize_core --reason "All 8 core stages passed; defer external board eval" -r 28` |
| `ax_qat stage waive` | `stage.waive` | `--stage`、`--attempt`、`--waiver-kind skip_stage\|advance_with_defect\|override_undetermined`、`--target`、`--signer`、`--reason`、`--evidence-refs <json\|@file>`、`--env-probe-ref <json\|@file>`、`-r <rev>` | 回显 / 不适用 | `ax_qat stage waive --stage pulsar2_compile --waiver-kind skip_stage --signer human:alice --reason "No local Pulsar2 toolchain on dev host; core delivery only" --env-probe-ref @env_probe.json -r 28` |
| `ax_qat job status` | `job.status` | `--job <job_id>`、`--tail <lines>` | 回显 / 不适用 | `ax_qat job status --job job_20261127_0042 --tail 50 --json` |
| `ax_qat job sync` | `job.sync` | `--job <job_id>`、`--unknown-resolution mark_failed\|reprobe`、`-r <rev>` | 回显 / 不适用 | `ax_qat job sync --job job_20261127_0042 -r 17 --idempotency-key sync-job-0042` |
| `ax_qat job cancel` | `job.cancel` | `--job <job_id>`、`--reason`、`--force`、`-r <rev>` | 回显 / 不适用 | `ax_qat job cancel --job job_20261127_0042 --reason "diverged loss" -r 17` |
| `ax_qat rule list` | `rule.list` | `--stage <stage_id>`、`--origin builtin\|project_adapted`、`--status <status>...`、`--include-inactive` | 回显 / 不适用 | `ax_qat rule list --stage qdq_compliance --origin project_adapted --json` |
| `ax_qat rule register` | `rule.register` | `--rule-id`、`--stage`、`--scope step\|stage`、`--step-id <id>...`、`--version <N>`、`--script-path`、`--script-sha256`、`--rationale`、`--input-kinds <k>...`、`--params <json\|@file>`、`-r <rev>` | 回显 / 不适用 | `ax_qat rule register --rule-id syn.adapted.qdq_compliance.yolo26_attn_s8 --stage qdq_compliance --version 1 --script-path runs/run_20261127_yolo26n/rules/adapted/qdq_compliance/yolo26_attn_s8.v1.py --script-sha256 <sha256> --rationale "Verify 4 Attention MatMul S8 domain" --input-kinds onnx_model -r 20` |
| `ax_qat rule validate` | `rule.validate` | `--rule-id`、`--version <N>`、`--sample-evidence <json\|@file>`、`--timeout <sec>`、`-r <rev>` | 回显 / 不适用 | `ax_qat rule validate --rule-id syn.adapted.qdq_compliance.yolo26_attn_s8 --version 1 -r 21 --json` |
| `ax_qat rule approve` | `rule.approve` | `--rule-id`、`--version <N>`、`--script-sha256 <hex>`、`--signer <human:id>`、`--comment <text>`、`-r <rev>` | 回显 / 不适用 | `ax_qat rule approve --rule-id syn.adapted.qdq_compliance.yolo26_attn_s8 --version 1 --script-sha256 <sha256> --signer human:alice --comment "Reviewed AST and S8 assertion" -r 22 --json` |
| `ax_qat rule revoke` | `rule.revoke` | `--rule-id`、`--version <N>`、`--signer <human:id>`、`--reason <text>`、`-r <rev>` | 回显 / 不适用 | `ax_qat rule revoke --rule-id syn.adapted.qdq_compliance.yolo26_attn_s8 --version 1 --signer human:alice --reason "Replaced by v2 with head check" -r 29 --json` |
| `ax_qat kb search` | `kb.search`（可选） | `--query`、`--stage`、`--chip`、`--domain`、`--error-code`、`--rule-id`、`--top-k` | 回显 / 不适用 | `ax_qat kb search --error-code GATE_SYNTACTIC_FAILED --chip AX650N --json` |
| `ax_qat mcp serve` | *CLI 运维扩展* | `--transport stdio`、`--allow-mcp-delegated-confirm` | - | `ax_qat mcp serve --workspace /path/to/ws` |
| `ax_qat schema export` | *CLI 运维扩展* | `--tool <name\|all>`、`-o/--out <dir>`、`--inline-defs` | - | `ax_qat schema export --tool all -o ./schemas/` |

> 参数文件约定：凡接受 JSON 对象/数组的 CLI 选项（如 `--eval-spec`、`--artifacts`、`--decisions`、`--evidence-refs`、`--env-probe-ref`、`--params`）均统一支持 `@path/to/file.json` 语法从本地文件加载，也支持 `@-` 从 `stdin` 读取，避免在 Shell 中编写复杂嵌套引号。

### 5.3 `stdout` / `stderr` 分离与格式化规则

为确保 CI 流水线（如 `ax_qat status --json | jq .result.delivery`）与脚本消费完全确定：

1. **`--json` 模式（机器可读）**：
   - `stdout` **只输出一个合法 UTF-8 JSON 对象**（完整 `ServiceResponse`，以单个 `\n` 结尾），绝不混入进度条、横幅、ANSI 颜色转义符或 Python 日志；
   - 无论 `ok` 为 `true` 还是 `false`，均将完整 `ServiceResponse` JSON 输出到 `stdout`，同时进程按 §5.4 退出码表返回对应状态码；
   - 进程内调用外部校验库或底层工具时，CLI 适配层隔离其标准输出至内部捕获缓冲区，防止第三方 `print()` 污染 `stdout`。
2. **默认模式（人读摘要）**：
   - `stdout` 输出简洁结构化表格与要点：当前 `run_id` / `revision` / `stage_id` / `delivery`、校验结论明细、`blocked_by` 原因以及可直接复制执行的 `next_actions` 命令；
   - 仅当 `stdout.isatty()` 为真且未设置 `NO_COLOR` 时启用轻度终端配色。
3. **`stderr`（诊断与交互通道）**：
   - 承载 `-v` 调试日志、警告堆栈、长耗时探测提示以及交互式确认提示；`-q` 静默模式下仅在 `internal_error` 时向 `stderr` 输出简短错误摘要。

### 5.4 CLI 退出码表

| 退出码 | 枚举名 | 对应 `ResponseCode` | 含义与 CI 处置建议 |
| --- | --- | --- | --- |
| `0` | `EXIT_OK` | `ok` | 命令执行成功（`ok=true`） |
| `2` | `EXIT_INVALID_INPUT` | `invalid_input` | 参数解析失败、JSON 语法错误、Pydantic 校验失败、路径越界或知识库引用未登记错误码 |
| `3` | `EXIT_NOT_FOUND` | `not_found` | 指定的 run、stage、job、磁盘证据文件或必读知识文档不存在 |
| `4` | `EXIT_BLOCKED` | `blocked` | `--strict` 门禁拦截、必选步骤未完成、缺人工确认/脚本锁盘/豁免或 `dirty` 完整性阻塞（CI 门禁典型拦截码） |
| `5` | `EXIT_GATE_FAILED` | `gate_failed` | 单步语法校验失败、哈希不符、规则超时/协议冲突、沙箱写越权或脚本哈希篡改 |
| `6` | `EXIT_CONFLICT` | `conflict` | `revision` 并发冲突、幂等负载冲突、快照过期（`STATE_SNAPSHOT_STALE`）、重提缺 `replace_accepted` 或作业未终态 |
| `7` | `EXIT_FORBIDDEN` | `forbidden` | 通道越权拦截（如 MCP 调 `stage.waive` / `rule.approve` / `rule.revoke`）或非法 `signer` 格式 |
| `8` | `EXIT_JOB_FAILED` | `job_failed` | 异步作业启动、取消失败或失联状态 `unknown` |
| `9` | `EXIT_ENV_UNAVAILABLE` | `env_unavailable` | 必需工具链/依赖缺失、版本不兼容或目标仓库不可访问 |
| `10` | `EXIT_STORAGE_ERROR` | `storage_error` | 文件锁超时、原子写失败、SSOT 损坏或知识库加载/完整性校验失败 |
| `11` | `EXIT_INTERNAL_ERROR` | `internal_error` | 未预期内部错误 |
| `130` | `EXIT_SIGINT` | - | 用户 `Ctrl-C` 中断（标准 `128 + 2`） |

> CI 门禁推荐用法：在流水线中依次执行 `ax_qat stage check --stage <id> -r <N> --json` 落盘 `GateVerdict`，随后执行 `ax_qat stage update --stage <id> --action advance -r <N+1> --strict --json`；若未通过门禁且无有效人工 `Waiver`，进程确定性以退出码 `4`（`EXIT_BLOCKED`）中止流水线，且不改变 `revision`（保持 `N+1`），便于人工直接基于 `expected_revision = N+1` 执行 `stage.confirm` 或 `stage.waive`。

---

## 6. 端到端贯通运行场景接口示例

以下五组示例完整贯通 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md) §5.5 的四类核心场景与 `05` 适配脚本治理闭环，以 `yolo26n` 目标检测模型接入 `AX650N` 为例，统一使用 `01` `StageState` 枚举、`05` `rule_id` 命名空间、`rsv1:<16hex>` 规则集版本、点分 `doc_id`、无 `#` `kebab-case` 锚点、对象化 `evidence_refs`/`confirmations` 与 `dict` 形态 `RuleResult.detail`（示例中的 `sha256`、`verdict_id`、`job_id` 为符合格式约束的示意值）。

### 6.1 场景一：缺证 / 待人审（`undetermined`）、`--strict` 拦截、MCP 调 `stage.waive` 拦截与 CLI `confirm` / `waive`

**背景**：阶段 `S3`（`ptq_baseline`，`attempt_id: "a01"`）当前 `revision = 11`，生效 `rule_set_version = "rsv1:7a3c9e12b40f81d2"`。校准/评估集隔离采用双层规则：语法级 `syn.builtin.calib_eval_disjoint` 已验证样本清单交集为空，但语义级 `sem.builtin.eval_protocol_consistency`（复核预处理/后处理与评估口径一致性）尚待人工确认。

#### 1) Agent 发起 `stage.check`（MCP 通道）→ 原子落盘 `undetermined`（`rev: 11 → 12`）

请求（MCP `stage.check`）：

```json
{
  "run_id": "run_20261127_yolo26n",
  "stage_id": "ptq_baseline",
  "attempt_id": "a01",
  "expected_revision": 11,
  "idempotency_key": "chk-s3-a01-01"
}
```

响应（`ServiceResponse[StageCheckResult]`）：

```json
{
  "ok": true,
  "code": "ok",
  "message": "Stage check committed with verdict 'undetermined'; 1 semantic rule requires human confirmation.",
  "error": null,
  "run_id": "run_20261127_yolo26n",
  "revision": 12,
  "run_state": "active",
  "stage_id": "ptq_baseline",
  "stage_state": "awaiting_confirm",
  "result": {
    "verdict": {
      "verdict_id": "vrd_s3_a01_001",
      "stage_id": "ptq_baseline",
      "checkpoint_id": "ptq_baseline",
      "attempt_id": "a01",
      "verdict": "undetermined",
      "rule_set_version": "rsv1:7a3c9e12b40f81d2",
      "checks": [
        {
          "rule_id": "syn.builtin.calib_eval_disjoint",
          "rule_level": "syntactic",
          "rule_origin": "builtin",
          "result": "pass",
          "detail": {
            "summary": "Calibration manifest (256 images) and evaluation split (5000 images) have zero overlap.",
            "overlap_count": 0,
            "ptq_map50_95": 37.83,
            "fp32_map50_95": 40.24
          }
        },
        {
          "rule_id": "sem.builtin.eval_protocol_consistency",
          "rule_level": "semantic",
          "rule_origin": "builtin",
          "result": "undetermined",
          "detail": {
            "summary": "Awaiting human confirmation that preprocessing, postprocessing, and evaluation protocol match FP32 baseline.",
            "confirmation_policy": "always_human",
            "rubric_id": "rubric.eval_protocol_consistency.v1"
          }
        }
      ],
      "evidence_refs": [
        {
          "evidence_id": "ev_s3_a01_ptq_report",
          "stage_id": "ptq_baseline",
          "attempt_id": "a01",
          "path": "stages/ptq_baseline/a01/artifacts/ptq_eval_report.json",
          "sha256": "a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0",
          "bytes": 4820,
          "kind": "eval_report",
          "storage_mode": "inline",
          "produced_by": "agent:claude-code",
          "binding_id": null,
          "freshness": "verified"
        }
      ],
      "judge": "mcp",
      "confirmations": [],
      "waiver_ref": null,
      "at": "2026-11-27T04:10:00Z"
    },
    "is_historical_recheck": false,
    "promoted_staged_evidence_ids": [],
    "failed_rules": [],
    "unapproved_adapted_rules": [],
    "pending_semantic_rules": [
      {
        "rule_id": "sem.builtin.eval_protocol_consistency",
        "rule_level": "semantic",
        "rule_origin": "builtin",
        "result": "undetermined",
        "detail": {
          "summary": "Pending human semantic confirmation.",
          "rubric_id": "rubric.eval_protocol_consistency.v1"
        }
      }
    ],
    "missing_evidence_ids": [],
    "recommended_route": "confirm",
    "recommended_rollback_target": null
  },
  "next_actions": [
    {
      "tool": "stage.confirm",
      "channel_hint": "cli",
      "priority": "human_required",
      "reason": "Human must confirm evaluation protocol consistency under current rule_set_version.",
      "params_hint": {
        "run_id": "run_20261127_yolo26n",
        "stage_id": "ptq_baseline",
        "attempt_id": "a01",
        "rule_set_version": "rsv1:7a3c9e12b40f81d2",
        "expected_revision": 12
      },
      "cli_command": "ax_qat stage confirm --run run_20261127_yolo26n --stage ptq_baseline --attempt a01 --signer human:<your_id> --rule-set-version rsv1:7a3c9e12b40f81d2 -r 12 --decisions @decisions.json --evidence-refs @pins.json"
    }
  ],
  "blocked_by": [
    {
      "blocker_type": "human_confirm",
      "summary": "Semantic rule 'sem.builtin.eval_protocol_consistency' has not been confirmed by a human.",
      "stage_id": "ptq_baseline",
      "rule_id": "sem.builtin.eval_protocol_consistency",
      "evidence_id": "ev_s3_a01_ptq_report",
      "kb_refs": [
        {
          "doc_id": "kb.qat.calib_eval_isolation",
          "anchor": "disjoint-split-checklist",
          "title": "Calibration and Evaluation Split Isolation Checklist",
          "advisory": true
        }
      ]
    }
  ],
  "evidence": [
    {
      "evidence_id": "ev_s3_a01_ptq_report",
      "stage_id": "ptq_baseline",
      "attempt_id": "a01",
      "path": "stages/ptq_baseline/a01/artifacts/ptq_eval_report.json",
      "sha256": "a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0",
      "bytes": 4820,
      "kind": "eval_report",
      "storage_mode": "inline",
      "produced_by": "agent:claude-code",
      "binding_id": null,
      "freshness": "verified"
    }
  ],
  "warnings": [],
  "meta": {
    "schema_version": "0.1",
    "tool": "stage.check",
    "channel": "mcp",
    "strict": false,
    "dry_run": false,
    "idempotent_replay": false,
    "request_id": "req_01JXYZ001",
    "timestamp": "2026-11-27T04:10:00Z"
  }
}
```

#### 2) Agent 尝试 `--strict` 推进被阻断，随后尝试通过 MCP 调用 `stage.waive` 被硬拦截（`rev` 均保持 `12`）

当 Agent 调用 `stage.update(stage_id="ptq_baseline", action="advance", strict=true, expected_revision=12)` 时，严格拦截返回 **`ok=false`、`code="blocked"`、`error.code="GATE_STRICT_BLOCKED"`、`run_state="active"`、`revision=12`（不修改权威状态、不递增 `revision`）**。若 Agent 试图直接经 MCP 调用 `stage.waive` 绕过门禁：

响应（MCP 调用 `stage.waive` 拦截结果）：

```json
{
  "ok": false,
  "code": "forbidden",
  "message": "Tool 'stage.waive' is restricted to CLI/Human channels and is unconditionally forbidden over MCP.",
  "error": {
    "code": "AUTH_WAIVE_CHANNEL_FORBIDDEN",
    "domain": "auth",
    "severity": "error",
    "message": "MCP channel cannot sign waivers; ask a human operator to review and run 'ax_qat stage waive' via CLI.",
    "rule_id": null,
    "kb_refs": [],
    "retryable": false,
    "retry_strategy": "human_action",
    "details": {
      "tool": "stage.waive",
      "channel": "mcp",
      "allowed_channels": ["cli", "python"]
    }
  },
  "run_id": "run_20261127_yolo26n",
  "revision": 12,
  "run_state": "active",
  "stage_id": "ptq_baseline",
  "stage_state": "awaiting_confirm",
  "result": null,
  "next_actions": [
    {
      "tool": "stage.confirm",
      "channel_hint": "cli",
      "priority": "primary",
      "reason": "Prefer normal human semantic confirmation over waiver.",
      "params_hint": {
        "stage_id": "ptq_baseline",
        "attempt_id": "a01",
        "rule_set_version": "rsv1:7a3c9e12b40f81d2",
        "expected_revision": 12
      },
      "cli_command": "ax_qat stage confirm --run run_20261127_yolo26n --stage ptq_baseline --attempt a01 --signer human:<your_id> --rule-set-version rsv1:7a3c9e12b40f81d2 -r 12 --decisions @decisions.json --evidence-refs @pins.json"
    },
    {
      "tool": "stage.waive",
      "channel_hint": "cli",
      "priority": "human_required",
      "reason": "If proceeding with an unconfirmed risk, human must sign an override_undetermined waiver via CLI.",
      "params_hint": {
        "stage_id": "ptq_baseline",
        "attempt_id": "a01",
        "waiver_kind": "override_undetermined",
        "expected_revision": 12
      },
      "cli_command": "ax_qat stage waive --run run_20261127_yolo26n --stage ptq_baseline --attempt a01 --waiver-kind override_undetermined --signer human:<your_id> --reason \"<reason>\" --evidence-refs @pins.json -r 12"
    }
  ],
  "blocked_by": [],
  "evidence": [],
  "warnings": [],
  "meta": {
    "schema_version": "0.1",
    "tool": "stage.waive",
    "channel": "mcp",
    "strict": false,
    "dry_run": false,
    "idempotent_replay": false,
    "request_id": "req_01JXYZ002",
    "timestamp": "2026-11-27T04:10:15Z"
  }
}
```

#### 3) 正常路径（Human CLI `stage.confirm`）vs 例外路径（Human CLI `stage.waive`）对照

因前述拦截均不递增 `revision`，人工直接基于 `expected_revision = 12` 选择以下两条路径之一：

- **路径 A — 正常人工语义确认（`ax_qat stage confirm`，`rev: 12 → 13`）**：

```sh
ax_qat stage confirm --run run_20261127_yolo26n --stage ptq_baseline --attempt a01 \
  --signer human:alice --rule-set-version rsv1:7a3c9e12b40f81d2 -r 12 --json \
  --decisions '[{"rule_id":"sem.builtin.eval_protocol_consistency","decision":"pass","comment":"Verified 256 calib images sampled from train2017 and letterbox eval matches FP32.","rubric_responses":[{"question_id":"q_protocol_match","answer":"yes","cited_evidence_ids":["ev_s3_a01_ptq_report"]}]}]' \
  --evidence-refs '[{"evidence_id":"ev_s3_a01_ptq_report","sha256":"a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0"}]'
```

核心响应（退出码 `0`；注意 `stage_state="passed"`、`evidence_refs` 与 `confirmations` 均为对象数组、`waiver_ref: null`、`judge: "human:alice"`）：

```json
{
  "ok": true,
  "code": "ok",
  "message": "Human confirmation recorded; GateVerdict recomputed to 'pass'.",
  "error": null,
  "run_id": "run_20261127_yolo26n",
  "revision": 13,
  "run_state": "active",
  "stage_id": "ptq_baseline",
  "stage_state": "passed",
  "result": {
    "confirmation": {
      "confirmation_id": "cfm_s3_a01_001",
      "stage_id": "ptq_baseline",
      "checkpoint_id": "ptq_baseline",
      "attempt_id": "a01",
      "signer": "human:alice",
      "rule_ids": ["sem.builtin.eval_protocol_consistency"],
      "decision": "pass",
      "comment": "Verified 256 calib images sampled from train2017 and letterbox eval matches FP32.",
      "rubric_responses": [
        {
          "question_id": "q_protocol_match",
          "answer": "yes",
          "cited_evidence_ids": ["ev_s3_a01_ptq_report"]
        }
      ],
      "evidence_refs": {
        "ev_s3_a01_ptq_report": "a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0"
      },
      "rule_set_version": "rsv1:7a3c9e12b40f81d2",
      "at": "2026-11-27T04:14:20Z"
    },
    "evidence_pins_verified": true,
    "verdict": {
      "verdict_id": "vrd_s3_a01_002",
      "stage_id": "ptq_baseline",
      "checkpoint_id": "ptq_baseline",
      "attempt_id": "a01",
      "verdict": "pass",
      "rule_set_version": "rsv1:7a3c9e12b40f81d2",
      "checks": [
        {
          "rule_id": "syn.builtin.calib_eval_disjoint",
          "rule_level": "syntactic",
          "rule_origin": "builtin",
          "result": "pass",
          "detail": { "summary": "Zero overlap verified." }
        },
        {
          "rule_id": "sem.builtin.eval_protocol_consistency",
          "rule_level": "semantic",
          "rule_origin": "builtin",
          "result": "pass",
          "detail": { "summary": "Confirmed by human:alice", "confirmation_id": "cfm_s3_a01_001" }
        }
      ],
      "evidence_refs": [
        {
          "evidence_id": "ev_s3_a01_ptq_report",
          "stage_id": "ptq_baseline",
          "attempt_id": "a01",
          "path": "stages/ptq_baseline/a01/artifacts/ptq_eval_report.json",
          "sha256": "a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0",
          "bytes": 4820,
          "kind": "eval_report",
          "storage_mode": "inline",
          "produced_by": "agent:claude-code",
          "binding_id": null,
          "freshness": "verified"
        }
      ],
      "judge": "human:alice",
      "confirmations": [
        {
          "confirmation_id": "cfm_s3_a01_001",
          "stage_id": "ptq_baseline",
          "checkpoint_id": "ptq_baseline",
          "attempt_id": "a01",
          "signer": "human:alice",
          "rule_ids": ["sem.builtin.eval_protocol_consistency"],
          "decision": "pass",
          "comment": "Verified 256 calib images sampled from train2017 and letterbox eval matches FP32.",
          "rubric_responses": [
            {
              "question_id": "q_protocol_match",
              "answer": "yes",
              "cited_evidence_ids": ["ev_s3_a01_ptq_report"]
            }
          ],
          "evidence_refs": {
            "ev_s3_a01_ptq_report": "a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0"
          },
          "rule_set_version": "rsv1:7a3c9e12b40f81d2",
          "at": "2026-11-27T04:14:20Z"
        }
      ],
      "waiver_ref": null,
      "at": "2026-11-27T04:14:20Z"
    }
  },
  "next_actions": [
    {
      "tool": "stage.update",
      "channel_hint": "any",
      "priority": "primary",
      "reason": "Gate verdict is 'pass'; advance to 'qat_training'.",
      "params_hint": { "stage_id": "ptq_baseline", "action": "advance", "expected_revision": 13 },
      "cli_command": "ax_qat stage update --run run_20261127_yolo26n --stage ptq_baseline --action advance -r 13 --strict"
    }
  ],
  "blocked_by": [],
  "evidence": [],
  "warnings": []
}
```

- **路径 B — 例外豁免放行（`ax_qat stage waive`，`rev: 12 → 13`，原不可变 `GateVerdict` 真值与 `waiver_ref: null` 保持不变）**：

```sh
ax_qat stage waive --run run_20261127_yolo26n --stage ptq_baseline --attempt a01 \
  --waiver-kind override_undetermined --signer human:alice -r 12 --json \
  --reason "Proceeding to QAT training with provisional calib split; final independent eval required in S4" \
  --evidence-refs '[{"evidence_id":"ev_s3_a01_ptq_report","sha256":"a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0"}]'
```

核心响应片段（`preserved_verdict` 保持 `"undetermined"` 且 `"waiver_ref": null`，生效豁免单独挂载在 `StageRuntimeState.active_waiver_ref`）：

```json
{
  "ok": true,
  "code": "ok",
  "message": "Waiver 'wav_s3_a01_001' recorded by human:alice; original GateVerdict ('undetermined') preserved unchanged.",
  "error": null,
  "run_id": "run_20261127_yolo26n",
  "revision": 13,
  "run_state": "active",
  "stage_id": "ptq_baseline",
  "stage_state": "awaiting_confirm",
  "result": {
    "waiver_id": "wav_s3_a01_001",
    "stage_id": "ptq_baseline",
    "attempt_id": "a01",
    "waiver_kind": "override_undetermined",
    "target_stage_id": null,
    "signer": "human:alice",
    "reason": "Proceeding to QAT training with provisional calib split; final independent eval required in S4",
    "evidence_refs": [
      { "evidence_id": "ev_s3_a01_ptq_report", "sha256": "a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0" }
    ],
    "env_probe_ref": null,
    "preserved_verdict": {
      "verdict_id": "vrd_s3_a01_001",
      "verdict": "undetermined",
      "rule_set_version": "rsv1:7a3c9e12b40f81d2",
      "waiver_ref": null
    },
    "waiver_path": "waivers/wav_s3_a01_001.json",
    "signed_at": "2026-11-27T04:15:00Z"
  },
  "next_actions": [
    {
      "tool": "stage.update",
      "channel_hint": "any",
      "priority": "primary",
      "reason": "Valid waiver present; advance to 'qat_training' with waiver recorded.",
      "params_hint": { "stage_id": "ptq_baseline", "action": "advance", "expected_revision": 13 },
      "cli_command": "ax_qat stage update --run run_20261127_yolo26n --stage ptq_baseline --action advance -r 13 --strict"
    }
  ],
  "blocked_by": [],
  "evidence": [],
  "warnings": [
    {
      "code": "WAIVER_OVERRIDE_ACTIVE",
      "message": "Stage 'ptq_baseline' carries an active override_undetermined waiver over an 'undetermined' GateVerdict.",
      "stage_id": "ptq_baseline",
      "rule_id": null,
      "kb_refs": []
    }
  ]
}
```

### 6.2 场景二：判定已返回、推进前中断恢复与同 `idempotency_key` 超时重发

**背景**：阶段 `S6`（`qdq_compliance`，`attempt_id: "a01"`）中，Agent A 在 `expected_revision = 24` 调用 `stage.check`（携带 `idempotency_key: "chk-s6-a01-01"`）。服务端完成 `syn.builtin.axera_quant_spec_verify` 合规校验并落盘 `verdict = "fail"`（`revision` 升至 `25`、`stage_state = "failed"`），但响应在传输中丢失。

#### 1) 同 `idempotency_key` 超时重发 → 命中幂等缓存，`revision` 不重复递增

Agent A 原样重发 `expected_revision: 24, idempotency_key: "chk-s6-a01-01"`；因幂等查重先于并发版本比对，服务端返回首次落盘结果（注意 `next_actions` 已补全 `rollback` 必填 `reason` 与可直接运行的 `cli_command`）：

```json
{
  "ok": true,
  "code": "ok",
  "message": "Idempotent replay: returning previously committed stage.check result (verdict='fail').",
  "error": null,
  "run_id": "run_20261127_yolo26n",
  "revision": 25,
  "run_state": "active",
  "stage_id": "qdq_compliance",
  "stage_state": "failed",
  "result": {
    "verdict": {
      "verdict_id": "vrd_s6_a01_001",
      "stage_id": "qdq_compliance",
      "checkpoint_id": "qdq_compliance",
      "attempt_id": "a01",
      "verdict": "fail",
      "rule_set_version": "rsv1:9d4e21a8c60b53f1",
      "checks": [
        {
          "rule_id": "syn.builtin.axera_quant_spec_verify",
          "rule_level": "syntactic",
          "rule_origin": "builtin",
          "result": "fail",
          "detail": {
            "summary": "verify_qat_onnx.py -c reported 2 error(s): zero_point out of signed int8 range on /model.22/cv2.0/Conv_output_0.",
            "error_count": 2,
            "warn_count": 0,
            "exit_code": 1
          }
        }
      ],
      "evidence_refs": [
        {
          "evidence_id": "ev_s6_a01_verify_report",
          "stage_id": "qdq_compliance",
          "attempt_id": "a01",
          "path": "stages/qdq_compliance/a01/artifacts/qdq_verify_report.json",
          "sha256": "3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8091a2b",
          "bytes": 3210,
          "kind": "compliance_report",
          "storage_mode": "inline",
          "produced_by": "op:axq.op.verify_qat_onnx",
          "binding_id": null,
          "freshness": "verified"
        }
      ],
      "judge": "mcp",
      "confirmations": [],
      "waiver_ref": null,
      "at": "2026-11-27T05:30:11Z"
    },
    "is_historical_recheck": false,
    "promoted_staged_evidence_ids": [],
    "failed_rules": [
      {
        "rule_id": "syn.builtin.axera_quant_spec_verify",
        "rule_level": "syntactic",
        "rule_origin": "builtin",
        "result": "fail",
        "detail": {
          "summary": "zero_point out of signed int8 range",
          "error_count": 2
        }
      }
    ],
    "unapproved_adapted_rules": [],
    "pending_semantic_rules": [],
    "missing_evidence_ids": [],
    "recommended_route": "rollback",
    "recommended_rollback_target": "quant_onnx_export"
  },
  "next_actions": [
    {
      "tool": "stage.update",
      "channel_hint": "any",
      "priority": "primary",
      "reason": "Rollback to 'quant_onnx_export' (earliest stage producing QDQ ONNX) to fix export graph.",
      "params_hint": {
        "run_id": "run_20261127_yolo26n",
        "stage_id": "qdq_compliance",
        "action": "rollback",
        "target_stage_id": "quant_onnx_export",
        "reason": "Fix QDQ zero_point range violation in PT2E export pass",
        "expected_revision": 25
      },
      "cli_command": "ax_qat stage update --run run_20261127_yolo26n --stage qdq_compliance --action rollback --target quant_onnx_export --reason \"Fix QDQ zero_point range violation in PT2E export pass\" -r 25"
    }
  ],
  "blocked_by": [
    {
      "blocker_type": "gate_rule",
      "summary": "AXERA_QUANT_SPEC compliance failed on zero_point range.",
      "stage_id": "qdq_compliance",
      "rule_id": "syn.builtin.axera_quant_spec_verify",
      "evidence_id": "ev_s6_a01_verify_report",
      "kb_refs": [
        {
          "doc_id": "kb.qat.axera_quant_spec_errors",
          "anchor": "zero-point-range",
          "title": "Fixing QDQ zero_point Range Violations in PT2E Export",
          "advisory": true
        }
      ]
    }
  ],
  "evidence": [],
  "warnings": [
    {
      "code": "IDEMPOTENT_REPLAY_RETURNED",
      "message": "Matched existing idempotency_key 'chk-s6-a01-01'; no state mutation re-executed.",
      "stage_id": "qdq_compliance",
      "rule_id": null,
      "kb_refs": []
    }
  ],
  "meta": {
    "schema_version": "0.1",
    "tool": "stage.check",
    "channel": "mcp",
    "strict": false,
    "dry_run": false,
    "idempotent_replay": true,
    "request_id": "req_01JXYZ025",
    "timestamp": "2026-11-27T05:30:40Z"
  }
}
```

> 若调用方误用同一 `idempotency_key: "chk-s6-a01-01"` 却修改了参数（如改传 `stage_id: "compile_config"`），服务端立即返回 `ok=false, code="conflict", error.code="CONFLICT_IDEMPOTENCY_PAYLOAD_MISMATCH"`。

#### 2) 会话断开后新 Agent B 零历史恢复

新 Agent B 接入后依次执行三条调用完成恢复与回退：

1. `run.status(run_id="run_20261127_yolo26n")`（严格只读）→ 获知 `revision=25`、`stage_id="qdq_compliance"`、`stage_state="failed"`、`latest_verdict="fail"`；
2. `run.reconcile(run_id="run_20261127_yolo26n", dry_run=true)`（只读预演；若需写回则须带 `expected_revision=25`，且无状态变更时 `revision` 保持 `25`）→ 确认 `new_integrity="clean"`、磁盘 QuantONNX 与校验报告哈希未偏移；
3. `stage.update(stage_id="qdq_compliance", action="rollback", target_stage_id="quant_onnx_export", reason="Fix QDQ zero_point range violation in PT2E export pass", expected_revision=25)` → `revision` 推进至 `26`，`quant_onnx_export` 与 `qdq_compliance` 标 `stale`，`next_actions` 引导调用 `stage.enter(stage_id="quant_onnx_export", expected_revision=26)` 开启 `a02`。

### 6.3 场景三：长作业跨会话接手（`job.status` 只读轮询 + 终态 `job.sync` 入账）

**背景**：阶段 `S4`（`qat_training`，`attempt_id: "a01"`）由 Agent A 在 `revision = 17` 启动异步 QAT 训练作业 `job_20261127_0042` 后退出会话。数小时后，新 Agent B（或人工终端）接手。注意 `stage_state` 严格使用 `01` 枚举（`awaiting_job` → `awaiting_check`），大文件权重使用规范化外部引用路径 `ext://target_repo/...`。

#### 1) 新会话调用 `job.status`（严格只读，`revision` 仍为 `17`）

```json
{
  "ok": true,
  "code": "ok",
  "message": "Job 'job_20261127_0042' finished with status 'succeeded'; call 'job.sync' to verify artifacts and commit state.",
  "error": null,
  "run_id": "run_20261127_yolo26n",
  "revision": 17,
  "run_state": "active",
  "stage_id": "qat_training",
  "stage_state": "awaiting_job",
  "result": {
    "job_id": "job_20261127_0042",
    "stage_id": "qat_training",
    "attempt_id": "a01",
    "step_id": "run_qat_training",
    "persisted_status": "running",
    "live_status": "succeeded",
    "synced": false,
    "sync_required": true,
    "pid": 41892,
    "exit_code": 0,
    "started_at": "2026-11-27T06:00:00Z",
    "ended_at": "2026-11-27T09:12:44Z",
    "elapsed_seconds": 11564,
    "progress": { "epoch": 20, "total_epochs": 20, "best_map50_95": 39.61 },
    "log_path": "jobs/job_20261127_0042/stdout.log",
    "log_tail": ["[Epoch 20/20] best_qat.pt saved; val mAP50-95=39.61"]
  },
  "next_actions": [
    {
      "tool": "job.sync",
      "channel_hint": "any",
      "priority": "primary",
      "reason": "Job reached terminal state 'succeeded'; ingest artifacts and advance stage.",
      "params_hint": {
        "run_id": "run_20261127_yolo26n",
        "job_id": "job_20261127_0042",
        "expected_revision": 17
      },
      "cli_command": "ax_qat job sync --run run_20261127_yolo26n --job job_20261127_0042 -r 17"
    }
  ],
  "blocked_by": [],
  "evidence": [],
  "warnings": [],
  "meta": {
    "schema_version": "0.1",
    "tool": "job.status",
    "channel": "mcp",
    "strict": false,
    "dry_run": false,
    "idempotent_replay": false,
    "request_id": "req_01JXYZ041",
    "timestamp": "2026-11-27T09:15:00Z"
  }
}
```

#### 2) 调用 `job.sync` 入账并推进至下一阻塞点（`rev: 17 → 18`）

请求：`{"run_id": "run_20261127_yolo26n", "job_id": "job_20261127_0042", "expected_revision": 17, "idempotency_key": "sync-job-0042"}`

响应（`ServiceResponse[JobSyncResult]`）：

```json
{
  "ok": true,
  "code": "ok",
  "message": "Job 'job_20261127_0042' synced, checkpoint hash verified, and trailing op completed; stage ready for check.",
  "error": null,
  "run_id": "run_20261127_yolo26n",
  "revision": 18,
  "run_state": "active",
  "stage_id": "qat_training",
  "stage_state": "awaiting_check",
  "result": {
    "job_id": "job_20261127_0042",
    "stage_id": "qat_training",
    "attempt_id": "a01",
    "step_id": "run_qat_training",
    "final_status": "succeeded",
    "exit_code": 0,
    "verified_evidence": [
      {
        "evidence_id": "ev_s4_a01_best_ckpt",
        "stage_id": "qat_training",
        "attempt_id": "a01",
        "path": "ext://target_repo/runs/qat/weights/best_qat.pt",
        "sha256": "9f8e7d6c5b4a3928171605f4e3d2c1b0a9f8e7d6c5b4a3928171605f4e3d2c1b",
        "bytes": 11482910,
        "kind": "qat_checkpoint",
        "storage_mode": "external_ref",
        "produced_by": "job:job_20261127_0042",
        "binding_id": null,
        "freshness": "verified"
      }
    ],
    "syntactic_checks": [
      {
        "rule_id": "syn.builtin.evidence_exists_and_hash",
        "rule_level": "syntactic",
        "rule_origin": "builtin",
        "result": "pass",
        "detail": {
          "summary": "best_qat.pt exists and sha256 matches job manifest.",
          "evidence_id": "ev_s4_a01_best_ckpt",
          "bytes": 11482910
        }
      }
    ],
    "executed_ops": [
      {
        "step_id": "summarize_qat_metrics",
        "handler_id": "op_summarize_qat_metrics",
        "status": "succeeded",
        "duration_ms": 142,
        "produced_evidence_ids": ["ev_s4_a01_metrics_summary"]
      }
    ],
    "started_next_job": null,
    "stage_ready_for_check": true
  },
  "next_actions": [
    {
      "tool": "stage.check",
      "channel_hint": "any",
      "priority": "primary",
      "reason": "All subflow steps in 'qat_training' are complete; run stage-end gate check.",
      "params_hint": {
        "run_id": "run_20261127_yolo26n",
        "stage_id": "qat_training",
        "attempt_id": "a01",
        "expected_revision": 18
      },
      "cli_command": "ax_qat stage check --run run_20261127_yolo26n --stage qat_training --attempt a01 -r 18 --json"
    }
  ],
  "blocked_by": [],
  "evidence": [
    {
      "evidence_id": "ev_s4_a01_best_ckpt",
      "stage_id": "qat_training",
      "attempt_id": "a01",
      "path": "ext://target_repo/runs/qat/weights/best_qat.pt",
      "sha256": "9f8e7d6c5b4a3928171605f4e3d2c1b0a9f8e7d6c5b4a3928171605f4e3d2c1b",
      "bytes": 11482910,
      "kind": "qat_checkpoint",
      "storage_mode": "external_ref",
      "produced_by": "job:job_20261127_0042",
      "binding_id": null,
      "freshness": "verified"
    }
  ],
  "warnings": []
}
```

### 6.4 场景四：单步语法失败就地重试、同段 `stage.refresh` 原地重装配 vs 跨段回退失效传播

**背景**：阶段 `S2`（`quant_config_design`，`attempt_id: "a01"`，当前 `revision = 7`），Agent 编写的量化配置 `stages/quant_config_design/a01/artifacts/config_yolo26n.json` 在 `regional_configs` 中误填了 `QAT.axera` 不支持的 `module_type: "layernorm"`。

#### 1) `stage.submit_step` 单步语法拒收 → 返回 `ErrorDetail(rule_id, kb_refs)`，`revision` 保持 `7`

```json
{
  "ok": false,
  "code": "gate_failed",
  "message": "Step 'author_quant_config' rejected by syntactic rule 'syn.builtin.quant_observer_and_module_type'; fix artifact locally and resubmit in attempt 'a01'.",
  "error": {
    "code": "GATE_SYNTACTIC_FAILED",
    "domain": "gate",
    "severity": "error",
    "message": "regional_configs[1].module_type='layernorm' is not in allowed AXQuantizer.OPS set.",
    "rule_id": "syn.builtin.quant_observer_and_module_type",
    "kb_refs": [
      {
        "doc_id": "kb.qat.regional_module_types",
        "anchor": "supported-module-type-list",
        "title": "AXQuantizer Regional Config Supported module_type Reference",
        "advisory": true
      }
    ],
    "retryable": true,
    "retry_strategy": "retry_step",
    "details": {
      "step_id": "author_quant_config",
      "evidence_id": "ev_s2_a01_quant_config",
      "json_pointer": "/regional_configs/1/module_type",
      "rejected_value": "layernorm"
    }
  },
  "run_id": "run_20261127_yolo26n",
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
      "reason": "Consult advisory kb_refs, fix config_yolo26n.json locally, recompute sha256, and resubmit on attempt 'a01'.",
      "params_hint": {
        "run_id": "run_20261127_yolo26n",
        "stage_id": "quant_config_design",
        "attempt_id": "a01",
        "step_id": "author_quant_config",
        "expected_revision": 7
      },
      "cli_command": "ax_qat stage submit --run run_20261127_yolo26n --stage quant_config_design --attempt a01 --step author_quant_config --artifacts @arts.json --summary \"Fix regional module_type\" -r 7"
    }
  ],
  "blocked_by": [
    {
      "blocker_type": "gate_rule",
      "summary": "Unsupported regional module_type 'layernorm'.",
      "stage_id": "quant_config_design",
      "rule_id": "syn.builtin.quant_observer_and_module_type",
      "evidence_id": null,
      "kb_refs": [
        {
          "doc_id": "kb.qat.regional_module_types",
          "anchor": "supported-module-type-list",
          "title": "AXQuantizer Regional Config Supported module_type Reference",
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

#### 2) 同段 `open` attempt 快照过期拦截（`STATE_SNAPSHOT_STALE`）与 `stage.refresh` 原地重装配

若在 `a01` 仍打开期间，已接纳步骤经 `replace_accepted=true` 覆写或知识模板升级导致 `deps_fingerprint` 变化，Agent 调用只读 `stage.next` 时不会拿到过期 `TaskPack`，而是收到 `conflict` + `STATE_SNAPSHOT_STALE` 并被引导调用 `stage.refresh` 原地重装配（不新开 `a02`、保留已完成步骤与有效证据）：

```json
{
  "ok": false,
  "code": "conflict",
  "message": "Active prompt/knowledge snapshot for 'quant_config_design/a01' is stale; call 'stage.refresh' to reassemble in place.",
  "error": {
    "code": "STATE_SNAPSHOT_STALE",
    "domain": "state",
    "severity": "error",
    "message": "Snapshot deps_fingerprint mismatch detected during read-only stage.next.",
    "rule_id": null,
    "kb_refs": [],
    "retryable": true,
    "retry_strategy": "refresh_snapshot",
    "details": {
      "attempt_id": "a01",
      "stale_reasons": [
        "template_changed:tmpl.quant_config_design.v1",
        "upstream_evidence_changed:quant_config_design:ev_s2_a01_quant_config"
      ]
    }
  },
  "run_id": "run_20261127_yolo26n",
  "revision": 8,
  "run_state": "active",
  "stage_id": "quant_config_design",
  "stage_state": "active",
  "result": null,
  "next_actions": [
    {
      "tool": "stage.refresh",
      "channel_hint": "any",
      "priority": "primary",
      "reason": "Reassemble fresh prompt and knowledge snapshots in open attempt 'a01' without opening a new attempt.",
      "params_hint": {
        "run_id": "run_20261127_yolo26n",
        "stage_id": "quant_config_design",
        "attempt_id": "a01",
        "expected_revision": 8
      },
      "cli_command": "ax_qat stage refresh --run run_20261127_yolo26n --stage quant_config_design --attempt a01 -r 8 --json"
    }
  ],
  "blocked_by": [
    {
      "blocker_type": "stale_snapshot",
      "summary": "Active prompt/knowledge snapshot is stale and must be refreshed before fetching TaskPack.",
      "stage_id": "quant_config_design",
      "rule_id": null,
      "evidence_id": null,
      "kb_refs": []
    }
  ],
  "evidence": [],
  "warnings": []
}
```

#### 3) 跨段回退 `stale` 传播对比

- **单步就地修复**：Agent 查阅 `kb_refs` 修正 `config_yolo26n.json` 后沿用 `a01` 与 `expected_revision: 7` 重提 `stage.submit_step` → 原子提交 `revision: 8`，不触发下游 `stale`。
- **同段原地刷新**：执行 `stage.refresh(stage_id="quant_config_design", attempt_id="a01", expected_revision=8)` → 追加新 `SnapshotRef(freshness="fresh")`、`revision: 9`、`attempt_id` 仍为 `"a01"`，已完成步骤与有效证据不受影响。
- **上游变更跨段回退**：若流程已推进至 `S4`（`qat_training`，`revision = 19`），因 QAT 精度不达标需要调整 `S2` 量化区域配置，调用 `stage.update(stage_id="qat_training", action="rollback", target_stage_id="quant_config_design", reason="Adjust cls head to U16 regional config", expected_revision=19)` → 原子提交 `revision: 20`，返回 `marked_stale_stages: ["quant_config_design", "ptq_baseline", "qat_training"]`、`pending_enter_stage_id: "quant_config_design"`，并引导调用 `stage.enter(stage_id="quant_config_design", expected_revision=20)` 唯一开启 `S2` 的 `a02`。

### 6.5 场景五：适配脚本登记 → 自检 → Human `rule.approve` → 重跑 `stage.check` → `stage.confirm`

**背景**：阶段 `S6`（`qdq_compliance`，`attempt_id: "a01"`），当前 `revision = 20`，初始 `rule_set_version = "rsv1:9d4e21a8c60b53f1"`。`syn.builtin.axera_quant_spec_verify` 已检查 `error=0, warn=2`（命中 `sem.builtin.qdq_warning_disposition` 需人工确认）。现 Agent 为 YOLO26 编写了项目适配脚本 `yolo26_attn_s8.v1.py`，按 `05` 治理规范完成首次锁盘与语义确认闭环：

1. **Agent（MCP）登记 `draft`（`rule.register`，`rev: 20 → 21`，`rule_set_version` 不变）**：

```json
{
  "run_id": "run_20261127_yolo26n",
  "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
  "stage_id": "qdq_compliance",
  "scope": "stage",
  "required": true,
  "version": 1,
  "script_path": "runs/run_20261127_yolo26n/rules/adapted/qdq_compliance/yolo26_attn_s8.v1.py",
  "script_sha256": "8c2f4b1d90e7a13524c6b7e9a01f2d3c4b5a69788796a5b4c3d2e1f0a9b8c7d6",
  "rationale": "Verify YOLO26 attention 4 MatMul nodes use S8 inputs and S8x2/U8x2 outputs.",
  "input_evidence_kinds": ["onnx_model"],
  "params": { "expected_matmul_count": 4 },
  "expected_revision": 20,
  "idempotency_key": "reg-yolo26-attn-s8-v1"
}
```

2. **Agent（MCP）触发 AST 与协议自检（`rule.validate`，`rev: 21 → 22`）**：

```json
{
  "run_id": "run_20261127_yolo26n",
  "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
  "version": 1,
  "expected_revision": 21,
  "idempotency_key": "val-yolo26-attn-s8-v1"
}
```

自检通过后状态由 `draft` 升为 `validated`；若此时 Agent 试图经 MCP 调用 `rule.approve`，接口层直接返回 `ok=false`、`code="forbidden"`、`error.code="AUTH_RULE_APPROVE_FORBIDDEN"`（`revision` 保持 `22`）。

3. **Human（CLI）审阅脚本 diff 并锁盘审批（`ax_qat rule approve`，`rev: 22 → 23`，`rule_set_version` 升级）**：

```sh
ax_qat rule approve --run run_20261127_yolo26n \
  --rule-id syn.adapted.qdq_compliance.yolo26_attn_s8 --version 1 \
  --script-sha256 8c2f4b1d90e7a13524c6b7e9a01f2d3c4b5a69788796a5b4c3d2e1f0a9b8c7d6 \
  --signer human:alice --comment "Reviewed AST report and verified 4 Attention MatMul S8 assertions" \
  -r 22 --json
```

核心响应（`new_rule_set_version` 变为 `"rsv1:c3b80f54e29a76d0"`，仅标 `qdq_compliance` 的 verdict/快照 `stale`，不标未变动的物理 ONNX/报告证据为 `stale`）：

```json
{
  "ok": true,
  "code": "ok",
  "message": "Adapted rule 'syn.adapted.qdq_compliance.yolo26_attn_s8' v1 approved and locked; rerun stage.check under new rule_set_version.",
  "error": null,
  "run_id": "run_20261127_yolo26n",
  "revision": 23,
  "run_state": "active",
  "stage_id": "qdq_compliance",
  "stage_state": "stale",
  "result": {
    "approval_id": "appr_20261127_001",
    "rule_id": "syn.adapted.qdq_compliance.yolo26_attn_s8",
    "stage_id": "qdq_compliance",
    "version": 1,
    "script_sha256": "8c2f4b1d90e7a13524c6b7e9a01f2d3c4b5a69788796a5b4c3d2e1f0a9b8c7d6",
    "approval_status": "approved",
    "superseded_version": null,
    "previous_rule_set_version": "rsv1:9d4e21a8c60b53f1",
    "new_rule_set_version": "rsv1:c3b80f54e29a76d0",
    "marked_verdict_stale_stages": ["qdq_compliance"],
    "marked_stale_snapshots": ["snap_prompt_s6_a01_001"],
    "approval_path": "rules/approvals/appr_20261127_001.json",
    "approved_by": "human:alice",
    "approved_at": "2026-11-27T05:15:30Z"
  },
  "next_actions": [
    {
      "tool": "stage.check",
      "channel_hint": "any",
      "priority": "primary",
      "reason": "Rule set upgraded to rsv1:c3b80f54e29a76d0; rerun stage.check on frozen evidence before human semantic confirmation.",
      "params_hint": {
        "run_id": "run_20261127_yolo26n",
        "stage_id": "qdq_compliance",
        "attempt_id": "a01",
        "expected_revision": 23
      },
      "cli_command": "ax_qat stage check --run run_20261127_yolo26n --stage qdq_compliance --attempt a01 -r 23 --json"
    }
  ],
  "blocked_by": [],
  "evidence": [],
  "warnings": []
}
```

4. **重跑 `stage.check`（`rev: 23 → 24`）生成绑定新 `rsv1:c3b80f54e29a76d0` 的 `GateVerdict`**：
   - 调用 `stage.check(stage_id="qdq_compliance", attempt_id="a01", expected_revision=23)`；
   - `syn.builtin.axera_quant_spec_verify`（`pass`, `warn=2`）与 `syn.adapted.qdq_compliance.yolo26_attn_s8`（`approved`, `pass`）均通过语法验收，仅 `sem.builtin.qdq_warning_disposition` 待人审，落盘 `GateVerdict(verdict="undetermined", rule_set_version="rsv1:c3b80f54e29a76d0")`、`stage_state="awaiting_confirm"`、`revision=24`（同时复位 `active_verdict_stale=false`）。

5. **Human（CLI）提交 `stage.confirm`（`rev: 24 → 25`）完成验收**：

```sh
ax_qat stage confirm --run run_20261127_yolo26n --stage qdq_compliance --attempt a01 \
  --signer human:alice --rule-set-version rsv1:c3b80f54e29a76d0 -r 24 --json \
  --decisions '[{"rule_id":"sem.builtin.qdq_warning_disposition","decision":"pass","comment":"Both warn items are benign split/reshape scale warnings verified against AX650N spec.","rubric_responses":[{"question_id":"q_warn_disposition","answer":"accepted","cited_evidence_ids":["ev_s6_a01_verify_report"]}]}]' \
  --evidence-refs '[{"evidence_id":"ev_s6_a01_verify_report","sha256":"3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8091a2b"}]'
```

服务端确认 `rule_set_version == "rsv1:c3b80f54e29a76d0"` 同时等于当前生效规则集与最新 `GateVerdict.rule_set_version`，并实时复算磁盘 `ev_s6_a01_verify_report` 哈希通过后，原子提交 `GateVerdict(verdict="pass", judge="human:alice", waiver_ref=null)`、`stage_state="passed"`、`revision=25`，随后即可安全执行 `stage.update(action="advance", strict=true, expected_revision=25)`。

---

## 7. 跨专题接口契约核对

| 协作专题 | 双向接口接缝 | `02` 保证的边界 | 依赖对方提供的权威定义 |
| --- | --- | --- | --- |
| `01` 编排引擎与存储底座 | `QatService → SFL Flow Engine` 委托、乐观锁与幂等表、单事务落盘 | 按 §2.2 顺序注入 `CallContext`（`mcp\|cli\|python`）、`strict`、`idempotency_key` 与 `expected_revision`；不直写 `.axq/`；非 `dry_run` 的 `resume`/`reconcile` 强制版本校验 | `SFLContext` 精确内部模型、`StageState`/`JobStatus`/`WaiverKind` 完整枚举与流转表、幂等收据持久化、`stage.refresh` 与历史 `stage.check` 事务语义、`reconcile` 核验算法 |
| `03` AXERA QAT 10 段规格 | `stage_id` 参数、`execution_mode`、产物引用与 `on_fail` 回退建议透传 | 强制校验 `stage_id` 为 `snake_case`，透传 `alias`、`execution_mode` 与按 `priority` 选出的 `recommended_rollback_target` | 10 段默认规格、每段 `step_id`/`evidence_id`/`rule_id`（`05` 命名空间）与 `on_fail` 回退目标映射 |
| `04` 知识库与 Prompt 装配 | `TaskPack` 透传、`stage.refresh`、`kb.search` 接口、`ErrorDetail.kb_refs[]` | 冻结 `KbRef`（点分 `doc_id`、无 `#` `kebab-case` `anchor`、`advisory: true`）；维护 §4.2 唯一权威 `ErrorCode` 闭集供 `04` front-matter 引用 | `doc_id` / `anchor` 命名空间、图遍历检索实现、6 维 `deps_fingerprint` 唯一算法与 `TaskPack` 内容装配 |
| `05` Gate 规则与适配脚本 | `rule.*`（5 个治理工具）、`stage.submit_step`/`stage.check`/`stage.confirm`、`ErrorDetail.rule_id` | 透传 `05` 命名空间 `rule_id`、`script_sha256`、`rsv1:<16hex>` `rule_set_version`；硬拦截 MCP 调 `stage.waive`、`rule.approve`、`rule.revoke` 与防自我 `confirm` | 两级规则执行协议、受控项目适配脚本 AST/沙箱校验、效力封顶规则、防篡改处置与语义 rubric 结构 |

---

## 未验证项

1. **设计提议未实现与未实测**：本文档定义的全部 Pydantic v2 模型、23 个 `<resource>.<action>` 工具协议（22 核心 + 1 可选）、权威 `ErrorCode` 闭集、通道权限拦截逻辑（含 `stage.waive` / `rule.approve` / `rule.revoke`）及 `ax_qat` CLI 退出码均为设计提议，远端主机 `devhost:~/workspace/axera-qat-mcp` 尚未建仓实现，未执行单元测试、并发冲突压测、幂等重放崩溃恢复测试或端到端联调。
2. **MCP SDK 形态与客户端兼容性未验证**：`structuredContent` 与 `content[0].text` 双写方案、JSON Schema Draft 2020-12 `$defs` 在不同 MCP 宿主客户端（如 Claude Code、Codex、Cursor、Antigravity）中的解析兼容性，以及 `stdio` 模式下隔离第三方依赖标准输出的稳定性，均需在实现期实测验证。
3. **CLI 框架选型与交互细节待实测**：`ax_qat` 底层命令行框架（`click` / `typer` / `argparse`）尚未在远端环境选定并验证 `@file.json` / `@-` 读入、信号处理（`SIGINT` 退出码 `130`）与 `NO_COLOR` 行为。
4. **跨专题合稿静态联调复核**：本文档已按 `00_axera-qat-mcp_overview.md`（v1 合稿冻结基线）与 `cache/design-details-review_20261127/review-summary.md` 完成 `StageState`/`JobStatus`/`WaiverKind`、`rule.*`/`stage.refresh`、权威 `ErrorCode` 闭集、`rule_id` 命名空间、`rsv1:<16hex>`、`KbRef` 及 `GateVerdict` 结构对齐；待 `01`/`03`/`04`/`05` 同步合稿完成后，仍需对五篇正文执行一次自动化交叉枚举与错误码一致性校验。
5. **离线 HTML 渲染与 Mermaid 图表版面待人工目检**：本文档重新渲染后的同名离线 HTML 及两张内嵌 Mermaid 流程图，需在浏览器中人工复核目录跳转、搜索、缩放与打印视图效果。

### 2026-11-30 实施复核

已用真实 stdio MCP 和 CLI 分别验证通道权限、严格模式、人审通过和驳回。公开接口错误模块位于 `src/axera_qat_mcp/api/errors.py`。现行工具清单与本轮交付版本以设计审查的协议实测记录为准。[设计符合性与实测证据](../../analysis/01_axera-qat-mcp_design-conformance.md)
