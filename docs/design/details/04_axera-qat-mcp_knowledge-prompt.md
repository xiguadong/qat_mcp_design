# axera-qat-mcp 知识库路由与 Prompt 装配详细设计

> 本文档位于 `docs/design/details/`，归属 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md)（共享对象约定 v1 合稿冻结）中的 **`04` 专题详细设计**，上承 [00_axera-qat-mcp_requirements.md](../00_axera-qat-mcp_requirements.md) 与 [01_axera-qat-mcp_architecture.md](../01_axera-qat-mcp_architecture.md)，负责定义 `axera-qat-mcp` 的 **Harness 风格本地双形态知识库**、**`Knowledge Router` 确定性检索与路由引擎**、**`Prompt Assembler` 与 `TaskPack` 装配规范**，以及 **不可变快照留痕（`SnapshotRef`）与基于唯一 6 维 `deps_fingerprint` 的 `stale` 失效重装配机制**。
>
> **内容性质说明**：本文档中引用的 AXERA QAT 仓库结构、量化配置模式与排障案例事实，来自已完成取证的 [00_axera-qat_repository-survey.md](../../analysis/00_axera-qat_repository-survey.md)（按 `S1`–`S4` 证据等级标明来源）；全部 Schema、索引结构、路由算法、模板协议与指纹规范均属于**设计提议**，源码路径与实现提交号待远端建仓后补充，未验证项统一汇总于文末。

---

## 1. 模块边界、核心不变量与总体架构

### 1.1 组件职责与四条硬边界

本专题对应总览 C4 Level 3 架构中的 **`Prompt Assembler` / `Knowledge Router`** 组件与只读本地语料库（`Local KB: Markdown + YAML/JSON Graph` + `Prompt Templates`）。其工程职责严格收口在以下边界内：

| 维度 | `04` 明确承担 | `04` 明确不承担（严禁越界） |
| --- | --- | --- |
| 知识库存储与索引 | 维护本地双形态知识库规范（front-matter Markdown 文档层 + 轻量化 YAML/JSON 图谱层）、`corpus_version` 聚合计算、加载期完整性校验与内存只读索引 | 不引入外部图数据库/向量库；不承担 `Stage & Subflow Registry` 加载与覆盖管理（归 `01` 框架 / `03` 规格） |
| 知识检索与路由 | 提供确定性多维过滤 + 有界图谱多跳遍历、双时机检索（阶段预取 + 报错/主动查询）、`no_match` 显式回报、`kb_refs` 锚点生成与证据等级隔离 | **绝不参与或改变任何 `GateVerdict` 真值**；不替 Agent 或人做精度验收或规则放行 |
| Prompt 与任务包装配 | 仅基于 `SFLContext` 元数据、静态阶段模板、上游 `EvidenceRef` 元数据/哈希及路由知识结果，装配 `TaskPack` 与固定结构化 Prompt 内容 | **绝不访问 `User Target Repo` 业务源码**，不执行代码理解、模型修改或训练/导出脚本（均为容器外 AI Agents 职责） |
| 快照与失效管理 | 生成不可变快照负载（`prompt` 与 `knowledge_route`）、计算 `deps_fingerprint`、执行 `stale` 比对判定并返回失效诊断 | **绝不直接写盘或修改 `.axq/` 下的 SSOT 状态**；严格遵循单一事务提交者约定，全部快照内容交由 `SFL Flow Engine`（`01`）经 `Run Store` 单事务原子落盘 |

四条不可违背的架构不变量：

1. **只读纯计算与单一事务提交**：`Knowledge Router` 与 `Prompt Assembler` 在运行期对知识库、模板库与 `SFLContext` 仅做只读访问；生成的快照内容（`SnapshotPayload`）通过返回值交给 `SFL Flow Engine`（`01`），由其经 `Run Store` 同步落盘到 `prompts/<stage_id>/<snapshot_id>.md`（含配套 `.meta.json`）与 `knowledge/<snapshot_id>.json`、递增 `SFLContext.revision`、追加 `state/journal.ndjson` 并刷新 `STATE.md`。
2. **零业务源码接触**：`Prompt Assembler` 没有任何读取 `User Target Repo` 源码正文的文件 I/O 能力。它只消费 `SFLContext` 归一化元数据与上游 `EvidenceRef` 的路径/哈希清单，确保 MCP 侧无 LLM 推理、无源码耦合、行为 100% 确定性。
3. **知识仅作执行参考（`advisory: true`）**：所有知识条目均强制绑定 `advisory: true` 与 `evidence_level`；`Gate & Reconcile Engine` 不导入、不消费任何知识路由产物，避免参考文档以任何形式污染、放宽或覆盖确定性校验规则与语义人审结论。
4. **严格只读接口不写盘**：`stage.next` 与 `kb.search` 均为严格只读操作，绝不隐式写盘或递增 `revision`；当 `stage.next` 检测到已有快照 `stale` 时，返回 `ok=false` 与 `STATE_SNAPSHOT_STALE` 及结构化失效诊断，并在 `next_actions` 中引导调用正式写动作 `stage.refresh`（CLI `ax_qat stage refresh`）在当前 `open` attempt 原地重装配原子落盘，绝不静默返回过期任务包。

### 1.2 模块内部组件与交互架构

下图展示 `04` 内部各子组件如何从本地只读资产构建内存索引、响应 `SFL Flow Engine` 与 `Python Service API` 的调用，并严格隔离于 `User Target Repo` 与 `Gate & Reconcile Engine`：

```mermaid
flowchart LR
    subgraph ReadOnlyAssets["Local Read-Only Assets (Git Versioned)"]
        Docs["Markdown Corpus<br/>(YAML Front-Matter + Anchors)"]
        Graph["Lightweight Graph<br/>(YAML/JSON Nodes & Edges)"]
        Tmpl["Static Prompt Templates<br/>(Declarative YAML + Safe Vars)"]
    end

    subgraph Mod04["Module 04: Knowledge Router & Prompt Assembler"]
        Loader["Corpus Loader & Validator<br/>(Schema / Integrity / corpus_version)"]
        Index["Immutable In-Memory Index<br/>(Inverted Maps + Adjacency Lists)"]
        Router["Knowledge Router<br/>(Filter + Bounded BFS + Det. Ranker)"]
        Assembler["Prompt Assembler<br/>(6-Section Guarded Builder)"]
        FpCalc["Deps Fingerprint & Stale Evaluator<br/>(Sole 6-Dim Canonical SHA-256)"]
    end

    subgraph Neighbors["Collaborating Modules (Strictly Decoupled)"]
        Engine["SFL Flow Engine (01)<br/>Single Transaction Committer"]
        Store["Run Store SSOT (01)<br/>prompts/ & knowledge/"]
        API["Python Service API (02)<br/>ErrorDetail / kb.search"]
        Gate["Gate & Reconcile Engine (01/05)<br/>Zero Input from Module 04"]
        TargetRepo["User Target Repo<br/>(Forbidden to Module 04)"]
    end

    Docs --> Loader
    Graph --> Loader
    Loader -->|"Validates & Freezes"| Index
    Index --> Router

    Engine -->|"stage.enter / stage.refresh /<br/>submit_step / job.sync<br/>(SFLContext + StageSpec + EvidenceRef)"| Router
    Engine -->|"Assemble TaskPack<br/>& SnapshotPayload"| Assembler
    Tmpl --> Assembler
    Router -->|"KnowledgeRouteResult<br/>(advisory: true)"| Assembler
    FpCalc -->|"deps_fingerprint<br/>& freshness"| Assembler
    Engine -->|"Check Freshness<br/>on stage.next / reconcile"| FpCalc

    Assembler -->|"TaskPack +<br/>SnapshotPayload"| Engine
    Engine -->|"Single Atomic Tx<br/>(rev + 1)"| Store

    API -->|"kb.search (Read-Only)<br/>or Error kb_refs lookup"| Router
    Router -->|"ErrorDetail.kb_refs[]<br/>(advisory: true)"| API

    Gate -.->|"RuleSpec / rule_set_version (rsv1)<br/>metadata only (for Section 4)"| FpCalc
    TargetRepo x--x|"NO ACCESS"| Assembler
```

### 1.3 跨专题接口契约与共享对象对齐（v1 合稿冻结）

本专题与总览 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md#L158-L171) 冻结的 7 个共享对象及相邻详设的对齐关系如下：

| 共享对象 / 协作面 | 对接专题 | `04` 的角色 | 冻结字段与约束对齐 |
| --- | --- | --- | --- |
| `StageSpec` / `StepSpec` | `01` 定义加载、`03` 填充 | **只读消费** | 读取 `stage_id`（`snake_case`）、`alias`、`stage_kind`、`spec_version`、`required_doc_ids[]`、`subflows[]`、`task_groups[]`、`artifacts[]`、`rules[]`（`rule_id` 统一采用 `05` 命名空间：`syn.builtin.*` / `syn.adapted.<stage_id>.*` / `sem.builtin.*` / `sem.stage.<stage_id>.*`）、`prompt_template_ref`（逻辑模板 ID `tmpl.<stage_id>.v1`） |
| `TaskPack` | `01` 迭代定位与权威模型、`02` 透传 | **内容装配** | 完整对齐 14 个冻结字段（`extra="forbid"`）：`run_id`, `stage_id`, `attempt_id`, `task_group_id`, `goal`, `shared_constraints`, `steps[]`（`step_id`, `title`, `status: StepStatus`, `acceptance_criteria`）, `prompt_snapshot_ref: SnapshotRef`, `knowledge_snapshot_ref: SnapshotRef`, `rendered_prompt`, `upstream_evidence_refs[]`, `knowledge_refs[]`（`advisory: true`）, `knowledge_match_status`, `section4_integrity_sha256` |
| `EvidenceRef` | `01` 定义核验、`03` 声明 | **只读消费元数据** | 仅读取 `evidence_id`, `stage_id`, `attempt_id`, `path`, `sha256`, `bytes`, `kind`, `storage_mode`, `produced_by`, `binding_id?`, `freshness`；用于指纹计算与清单展示，不读目标仓业务源码 |
| `ErrorDetail` | `02` 定义信封与错误码闭集、`03/05` 提供 `rule_id` | **提供 `kb_refs` 格式与查询** | `code` 严格取自 `02` 错误码闭集、`severity` 统一为 `error\|fatal`；`kb_refs[]` 严格输出 `{doc_id, anchor, title, advisory: true}`，其中 `doc_id` 为点分格式 `^[a-z0-9][a-z0-9._-]{2,79}$`、`anchor` 为无 `#` 的小写 `kebab-case` slug（整篇 `top`，拼装 URI 时再加 `#`） |
| `SnapshotRef` | `01` 落盘与指纹追踪 | **生成元数据、内容与唯一指纹** | 严格遵循 11 个冻结字段：`snapshot_id`, `kind`（`prompt\|knowledge_route`）, `stage_id`, `attempt_id`, `task_group_id`, `path`（`prompts/<stage_id>/<snapshot_id>.md` + `.meta.json` / `knowledge/<snapshot_id>.json`）, `sha256`, `deps_fingerprint`（`PromptAssembler.compute_deps_fingerprint()` 唯一 6 维公式，含 `template_sha256` 与 `baseline_files_sha256`，剔除裸 `git HEAD` 与 `user_notes`）, `corpus_version`, `freshness`（`fresh\|stale`）, `created_at` |
| `RuleSpec` / `rule_set_version` | `05` 规范两级规则与适配脚本 | **只读投影与依赖追踪** | 将 `StageSpec.rules[]` 只读投影到 Prompt 不可变验收区；消费 `05` 唯一内容寻址 `rule_set_version`（`rsv1:<16hex>`，已覆盖 `script_sha256`/`approval_status`/`params_sha256`/`rubric_sha256`）纳入 `deps_fingerprint`，自动感知规则变更与锁盘状态变化并触发 `stale` |

---

## 2. Harness 风格本地双形态知识库架构与版本管理

### 2.1 双形态设计与零外部依赖取舍

AXERA QAT 接入的痛点在于经验高度分散且版本敏感（例如 `QAT.axera` 的 PT2E `AXQuantizer` 配置约束、`QAT.Ultralytics` 的检测头 per-scale 拆分与 `share_qparam`、`AXERA_QUANT_SPEC` 的 QDQ 边合规规则，见调研文档 §3.2–§4.1）。为使 AI Agent 在受控工程脚手架（Harness）下获得确定、可复核、低噪声的操作指引，知识库采用 **本地双形态架构**：

- **文档层（Markdown + YAML Front-Matter）**：面向人机双读，承载完整的背景条件、模型/算子级排查步骤、命令示例、注意事项与原始来源引用；以显式章节锚点支持精准切片引用。
- **图谱层（轻量 YAML/JSON 节点与边）**：面向结构化因果路由，表达 `operator` / `symptom` / `error_code` / `rule_id` → `root_cause` → `strategy` → `document` 的确定性关系网，使单步报错或段内风险可以经由有界多跳直接定位到对应文档的精确章节锚点。

明确排除外部图数据库（如 Neo4j）与向量数据库（如 Milvus/Qdrant/Embedding 检索）的设计理由：

1. **零外部运维依赖**：`axera-qat-mcp` 是单进程本地 Python 工具，需在无外网或离线算力机上开箱即用。
2. **完全确定性与可审计性**：向量相似度检索受模型版本、切块策略与浮点近似影响，难以保证“同输入必得同引用”；规则化元数据过滤 + 图谱多跳遍历保证结果可逐跳回溯（`trace_path`）且字节级可复现。
3. **Git 原生版本化与评审**：文档与图谱均为纯文本（Markdown / YAML / JSON），可直接通过 Git 提交历史追踪知识演进、关联提交哈希，并计算精确的 `corpus_version`。

### 2.2 Project-root assets and read-only overlays

The source repository tracks the built-in knowledge corpus and prompt templates in the top-level `assets/` directory beside `pyproject.toml`. Contributors edit these files there. The source CLI and editable installations read this directory directly. The wheel includes the same files under `axera_qat_mcp/assets/` so that an installed CLI can query the corpus offline.

```text
<project_root>/assets/                    # Tracked source for the files shipped in the wheel
├── knowledge/
│   ├── manifest.yaml                     # Schema version, corpus version and integrity check
│   ├── docs/                             # Topic groups for documents covered by the corpus hash
│   │   ├── stages/                       # Playbooks for the ten core and external stages
│   │   │   ├── float_baseline.md
│   │   │   ├── quantizability_audit.md
│   │   │   ├── quant_config_design.md
│   │   │   ├── ptq_baseline.md
│   │   │   ├── qat_training.md
│   │   │   ├── quant_onnx_export.md
│   │   │   ├── qdq_compliance.md
│   │   │   ├── compile_config.md
│   │   │   ├── pulsar2_compile.md
│   │   │   └── board_eval.md
│   │   ├── pitfalls/                     # Accuracy regressions, export errors and toolchain issues
│   │   │   ├── detect_head_concat_scale.md
│   │   │   ├── qdq_requant_and_bn.md
│   │   │   └── int4_export_dtype_fix.md
│   │   ├── operators/                    # Operator and fusion patterns and regional configurations
│   │   │   ├── silu_u16_and_attn_s8.md
│   │   │   └── conv_bn_padding_overload.md
│   │   └── chips/                        # Chip constraints with explicit evidence levels
│   │       ├── ax650_constraints.md
│   │       └── ax620e_4bit_notes.md
│   └── graph/                            # Nodes and edges grouped by semantic role
│       ├── nodes/
│       │   ├── operators.yaml
│       │   ├── symptoms.yaml
│       │   ├── error_codes.yaml
│       │   ├── rule_ids.yaml
│       │   ├── root_causes.yaml
│       │   ├── strategies.yaml
│       │   └── documents.yaml
│       └── edges/
│           ├── diagnosis_edges.yaml      # error_code/rule_id/operator/symptom -> root_cause
│           ├── mitigation_edges.yaml     # root_cause -> strategy -> document
│           └── relation_edges.yaml       # PRECEDES / CONFLICTS_WITH / INVOLVES_OP
└── prompt_templates/
    ├── base_layout.yaml                  # Shared six-section layout and delimiters
    └── stages/                           # tmpl.<stage_id>.v1 resolves to <stage_id>.yaml
        ├── float_baseline.yaml
        ├── quantizability_audit.yaml
        ├── quant_config_design.yaml
        ├── ptq_baseline.yaml
        ├── qat_training.yaml
        ├── quant_onnx_export.yaml
        ├── qdq_compliance.yaml
        ├── compile_config.yaml
        ├── pulsar2_compile.yaml
        └── board_eval.yaml
```

**Read-only overlays**

Projects can configure a read-only overlay for model-specific troubleshooting guidance. It supplies advisory knowledge. The Stage & Subflow Registry and gate evaluation keep their existing inputs.

1. Load the built-in base, then the overlay if the caller supplied one.
2. Merge documents by `doc_id`, graph nodes by `node_id` and edges by `edge_id`. An overlay record replaces a base record with the same key. A new key adds a record.
3. When an overlay replaces a document, revalidate every reference to its `doc_id#anchor`. Report a missing anchor during loading.
4. Compute `corpus_version` over the effective merged records. The runtime manifest records whether an overlay was enabled and its content hash.

### 2.3 `manifest.yaml` 与 `corpus_version` 确定性计算规则

为防止“改了文档忘记手动递增版本号”导致 `deps_fingerprint` 漏检，`corpus_version` 采用**语义基线 + 规范化内容指纹**的复合确定性格式：

```text
corpus_version := "<corpus_semver>+sha256:<16_hex_digest>"
示例: "kb-1.0.0+sha256:9a4f2c10e7b83d51"
若叠加了只读 overlay:
"kb-1.0.0+overlay+sha256:3c81d4a90f126e44"
```

**确定性聚合算法（`compute_corpus_version`）**：

1. 收集最终生效语料中的全部规范化逻辑条目（跳过隐藏文件、临时交换文件与非 `.md`/`.yaml`/`.yml`/`.json` 文件）：
   - 文档层：按 `doc_id` 升序排列，取每份文档经 UTF-8 编码、统一换行符为 `\n` 后的原始字节 SHA-256；
   - 图谱层：将合并后的 `nodes` 按 `node_id` 升序、`edges` 按 `edge_id` 升序序列化为 RFC 8785 风格的 Canonical JSON（`sort_keys=True, separators=(",", ":"), ensure_ascii=False`），计算其 SHA-256；
   - Schema 版本：纳入 `kb_schema_version`（如 `"1"`）字符串。
2. 构造规范化清单文本（每行固定格式 `<kind>\t<key>\t<sha256>\n`）：
   ```text
   schema	kb_schema_version	1
   doc	kb.chip.ax650-constraints	<64-hex>
   doc	kb.qat.detect-head-scale-conflict	<64-hex>
   ...
   graph	nodes_canonical	<64-hex>
   graph	edges_canonical	<64-hex>
   ```
3. 对该清单文本的 UTF-8 字节计算 `SHA-256`，取前 16 位小写十六进制拼接语义版本号，构成全局 `corpus_version`。

`manifest.yaml` 结构示例（用于包构建期校验与冷启动自检）：

```yaml
kb_schema_version: "1"
corpus_semver: "kb-1.0.0"
declared_error_code_contract: "02_interface_spec:v1"
declared_stage_contract: "00_overview:v1"
files:
  docs_glob: "docs/**/*.md"
  graph_nodes_glob: "graph/nodes/*.{yaml,yml,json}"
  graph_edges_glob: "graph/edges/*.{yaml,yml,json}"
expected_content_sha256: "9a4f2c10e7b83d51..."   # 可选：发布包完整性核验；开发态允许显式忽略
```

> **设计说明**：`corpus_version` 不依赖操作系统文件路径分隔符、文件修改时间戳（`mtime`）或 Git `.git` 目录是否存在，因此无论源码态还是打包后的 wheel 安装态，只要有效知识内容不变，计算结果完全一致；任意一条文档正文、front-matter 字段或图谱权重发生单字节变动，都会立即产生新的 `corpus_version` 并向上穿透到 `deps_fingerprint`。

---

## 3. 文档层规范：Markdown Front-Matter 与章节锚点

### 3.1 YAML Front-Matter 精确 Schema（Pydantic v2）

每篇知识库 Markdown 文件必须以标准 `---` 包裹的 YAML front-matter 开头，并在加载期由以下 Pydantic v2 模型严格校验（`extra="forbid"`，禁止静默忽略拼写错误的字段）：

```python
import re
from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DEFAULT_STAGE_IDS: frozenset[str] = frozenset(
    {
        "float_baseline",
        "quantizability_audit",
        "quant_config_design",
        "ptq_baseline",
        "qat_training",
        "quant_onnx_export",
        "qdq_compliance",
        "compile_config",
        "pulsar2_compile",
        "board_eval",
    }
)

# 与 01_sfl-engine 的 SnakeCaseId 正则严格一致（接受默认 10 段及任意合法 snake_case 自定义阶段）
SNAKE_CASE_STAGE_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")

# 与 05_gate-rules 四大命名空间严格一致（允许文档 front-matter 使用受控通配后缀 '*'）
RULE_ID_PATTERN_RE = re.compile(
    r"^(?:"
    r"syn\.builtin\.(?:[a-z0-9_]+|\*)|"
    r"syn\.adapted\.(?:[a-z][a-z0-9_]*\.(?:[a-z0-9_]+|\*)|\*)|"
    r"sem\.builtin\.(?:[a-z0-9_]+|\*)|"
    r"sem\.stage\.(?:[a-z][a-z0-9_]*\.(?:[a-z0-9_]+|\*)|\*)"
    r")$"
)

EvidenceLevel = Literal[
    "S1_source_verified",     # 直接在仓库源码与符号中确认
    "S2_repo_doc_verified",   # 仓库 README / 设计文档明确写出
    "S3_cross_repo_ref",      # 跨仓 vendor 记录或集成文档引用确认
    "S4_unverified_claim",    # 二手描述、未复现精度表或待实测推断
]

DocType = Literal[
    "playbook",
    "pitfall",
    "operator_note",
    "chip_constraint",
    "spec_guide",
    "workflow_recipe",
]

DocStatus = Literal["active", "deprecated", "superseded"]


class KnowledgeSourceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repo: str = Field(..., min_length=1, description="来源仓库或规范名，如 AXERA-TECH/QAT.Ultralytics")
    commit_or_ref: str = Field(..., min_length=1, description="固定 commit 短/全哈希或树哈希，禁止填 main/latest")
    path: str = Field(..., min_length=1, description="仓内相对路径，可附行号如 MODEL_CHANGES.md#L1-L40")
    note: str = Field(default="", max_length=240)


class KnowledgeDocFrontMatter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str = Field(
        ...,
        pattern=r"^[a-z0-9][a-z0-9._-]{2,79}$",
        description="全局唯一点分文档 ID（禁 '/'），建议采用 kb.<category>.<slug>",
    )
    title: str = Field(..., min_length=2, max_length=160)
    doc_type: DocType
    stage_id: list[str] = Field(
        ...,
        min_length=1,
        description="适用阶段列表：接受默认 10 段 snake_case、'*' 以及任意合法 snake_case 自定义阶段（无需特定前缀）",
    )
    chip: list[str] = Field(
        default_factory=lambda: ["*"],
        min_length=1,
        description="适用芯片小写标识列表，如 ['ax650', 'ax650n'] 或 ['*']",
    )
    model_domain: list[str] = Field(
        default_factory=lambda: ["*"],
        min_length=1,
        description="适用模型领域，如 ['detection', 'segmentation', 'ocr', 'classification', 'general', '*']",
    )
    framework_route: list[Literal["pt2e", "onnx_qdq", "pulsar2", "eager_legacy", "*"]] = Field(
        default_factory=lambda: ["pt2e"]
    )
    error_codes: list[str] = Field(
        default_factory=list,
        description="关联接口错误码列表，必须全部属于 02_interface-spec 冻结错误码闭集",
    )
    rule_ids: list[str] = Field(
        default_factory=list,
        description="关联 Gate 规则 ID 列表，严格遵循 05 命名空间（syn.builtin.* / syn.adapted.<stage_id>.* / sem.builtin.* / sem.stage.<stage_id>.*）",
    )
    operators: list[str] = Field(
        default_factory=list,
        description="涉及的标准算子或融合模式名，如 Conv2d、SiLU、Concat、MatMul、BatchNorm、QDQ",
    )
    evidence_level: EvidenceLevel
    sources: list[KnowledgeSourceRef] = Field(
        default_factory=list,
        description="S1/S2/S3 等级文档必须至少提供 1 条可溯源引用",
    )
    version: str = Field(..., pattern=r"^\d+\.\d+\.\d+$", description="单文档语义版本号")
    updated_at: date
    status: DocStatus = "active"
    superseded_by: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9._-]{2,79}$")
    summary: str = Field(..., min_length=10, max_length=320, description="用于无锚点回退时的单段精简摘要")

    @field_validator("stage_id")
    @classmethod
    def validate_stage_ids(cls, values: list[str]) -> list[str]:
        for v in values:
            if v != "*" and not SNAKE_CASE_STAGE_RE.match(v):
                raise ValueError(
                    f"invalid stage_id '{v}': must be canonical snake_case stage (^[a-z][a-z0-9_]{{1,63}}$) or '*'"
                )
        return values

    @field_validator("rule_ids")
    @classmethod
    def validate_rule_ids(cls, values: list[str]) -> list[str]:
        for rid in values:
            if not RULE_ID_PATTERN_RE.match(rid):
                raise ValueError(
                    f"invalid rule_id '{rid}': must follow 05 namespace "
                    "(syn.builtin.*, syn.adapted.<stage_id>.*, sem.builtin.*, sem.stage.<stage_id>.*)"
                )
        return values

    @model_validator(mode="after")
    def validate_cross_fields(self) -> "KnowledgeDocFrontMatter":
        if self.evidence_level in ("S1_source_verified", "S2_repo_doc_verified", "S3_cross_repo_ref") and not self.sources:
            raise ValueError("S1/S2/S3 documents must declare at least one verifiable source in 'sources'")
        if self.status == "superseded" and not self.superseded_by:
            raise ValueError("status='superseded' requires 'superseded_by'")
        if self.status != "superseded" and self.superseded_by is not None:
            raise ValueError("'superseded_by' is only valid when status='superseded'")
        return self
```

关键字段约束说明：

| 字段 | 跨模块约束来源 | 校验规则与运行语义 |
| --- | --- | --- |
| `stage_id` | 总览 §5.3 & `01` `SnakeCaseId` | 接受默认 10 段 `snake_case`、`["*"]` 以及任意合法 `snake_case` 自定义阶段（`^[a-z][a-z0-9_]{1,63}$`，**不再强制任何特定前缀**）；仍禁止 `S0`–`S9` 大写简写或旧版八段名；当语料或运行查询引用当前 `StageRegistry` 未登记的合法 `snake_case` 阶段时，**不中断加载/检索，按 `"*"` 回退并记录结构化告警** |
| `error_codes` | `02_interface-spec` 错误码闭集 | 加载器从共享常量模块读取 `02` 导出的合法 `ErrorCode` 全集（含 `KB_CORPUS_UNAVAILABLE` 及新增登记的 `KB_REQUIRED_DOC_MISSING`/`KB_CORPUS_LOAD_ERROR`/`KB_CORPUS_INTEGRITY_ERROR`/`KB_UNKNOWN_ERROR_CODE`），发现未定义枚举直接报加载错误（`KB_UNKNOWN_ERROR_CODE`） |
| `rule_ids` | `03_qat-stages` / `05_gate-rules` | 严格匹配 `05` 四大命名空间（`syn.builtin.*`、`syn.adapted.<stage_id>.*`、`sem.builtin.*`、`sem.stage.<stage_id>.*`，front-matter 允许受控通配后缀 `*`）；静态内置 `rule_id` 须在已注册规则集中校验存在性 |
| `chip` | 小写芯片标识 | 统一归一化为小写（如 `ax650`、`ax650n`、`ax620e`、`ax615`、`ax637`）；支持层级匹配（查询 `ax650n` 可匹配精确 `ax650n`、家族 `ax650` 与通配 `*`，按特化度区分排序） |
| `evidence_level` | 对齐调研文档 §2.4 | 强制区分 `S1`–`S4`；`S1`/`S2`/`S3` 必须附带 `sources[]`（带固定提交号/路径），杜绝无证据断言 |
| `status` | 生命周期维护 | 仅 `active` 文档参与默认检索；`deprecated` / `superseded` 文档保留在索引中仅供历史快照引用解析，不被新查询命中（若旧快照仍引用 `superseded` 文档，展示时附带重定向提示） |

### 3.2 章节锚点约定、标识符口径与摘要切片规则

不同 Markdown 渲染器（GitHub、Python-Markdown、CommonMark）对含中文与标点的标题生成的隐式 slug 存在差异，直接引用标题文本会导致链接脆弱。因此本规范制定与 `00` §5.1、`01`、`02` 完全对齐的**显式稳定锚点与标识符协议**：

1. **统一标识符与 `stage_id` 白名单放宽口径**：
   - **`doc_id`**：坚持全局点分格式 `^[a-z0-9][a-z0-9._-]{2,79}$`（不含 `/` 与 `.md` 后缀，如 `kb.pitfall.detect-head-concat-scale`），与 `02` `KbRef.doc_id` 保持一致；
   - **`anchor`**：坚持**无 `#` 前缀**的小写 ASCII `kebab-case` slug（正则 `^[a-z0-9]+(?:-[a-z0-9]+)*$`，长度 3–64 字符；整篇文档固定填 `"top"`）；`#` 仅在拼装规范字符串 URI `kb://<doc_id>#<anchor>` 或图谱文档节点 ID `doc:<doc_id>#<anchor>` 时附加；
   - **`stage_id` 白名单**：与 `01` `SnakeCaseId` 对齐，放宽为接受默认 10 段、`*` 以及任意合法 `snake_case` 自定义阶段（`^[a-z][a-z0-9_]{1,63}$`，例如 `npu_extra_eval`，无需任何固定前缀）；遇到当前 run 未登记的合法 `snake_case` 阶段时按 `"*"` 回退并记录告警，不阻断语料加载或任务包路由。
2. **锚点语法**：凡需被图谱 `DOCUMENTED_IN` 边或 `ErrorDetail.kb_refs` 精确引用的章节（通常为 `##` 或 `###` 标题），必须在其紧上方一行放置标准 HTML 锚点标签：
   ```markdown
   <a id="fix-per-scale-concat"></a>
   ### 3.1 检测头改为训练期 per-scale 输出并在推理期 Concat
   ```
   - 同一篇文档内所有 `id` 必须唯一；文档发布后不得随意修改或删除已被图谱引用的既有锚点；
   - 引用整篇文档时 `anchor` 固定为 `"top"`（由加载器自动注册）。
3. **推荐正文四段结构**：
   - `## 触发条件与症状`（`<a id="symptom"></a>`）
   - `## 根因分析`（`<a id="root-cause"></a>`）
   - `## 排查与处置步骤`（`<a id="remediation"></a>`，可细分多个子锚点）
   - `## 适用边界与证据说明`（`<a id="evidence-boundary"></a>`）
4. **锚点精确切片（Anchor Slicing）与预算控制**：
   - 加载器按 Markdown AST/标题层级解析每个显式 `<a id="..."></a>` 对应的标题级别 `L`，将其到下一个同级或更高级标题（level `<= L`）之间的正文登记为 `AnchorSlice`。
   - 注入 `TaskPack` 时，优先提取命中锚点对应的 `AnchorSlice`，并按字符预算（默认单条 ≤ 800 字符，总知识区 ≤ 3200 字符，均按段落/行边界截断并附加 `... [truncated; see kb://<doc_id>#<anchor>]`）裁剪，防止知识全文撑爆 Agent 上下文。

### 3.3 文档层标准样例

以下样例基于 [00_axera-qat_repository-survey.md](../../analysis/00_axera-qat_repository-survey.md#L182) 已核实的 `QAT.Ultralytics@4c9f2a9` 源码与文档事实编写（设计样例格式，非正式语料正文）：

```markdown
---
doc_id: kb.pitfall.detect-head-concat-scale
title: 检测头多尺度 Concat 量化范围冲突与分尺度输出改造
doc_type: pitfall
stage_id:
  - quantizability_audit
  - quant_config_design
  - qat_training
chip:
  - ax650
  - ax650n
  - "*"
model_domain:
  - detection
framework_route:
  - pt2e
  - onnx_qdq
error_codes:
  - GATE_SYNTACTIC_FAILED
  - GATE_FAILED
rule_ids:
  - syn.adapted.quant_config_design.regional_head_coverage
  - syn.builtin.onnx_qdq_structure
operators:
  - Concat
  - Conv2d
  - QuantizeLinear
  - DequantizeLinear
evidence_level: S1_source_verified
sources:
  - repo: AXERA-TECH/QAT.Ultralytics
    commit_or_ref: 4c9f2a9413cf
    path: MODEL_CHANGES.md
    note: 记录检测头三尺度 Concat 存在约 4.9x scale 冲突及 per-scale list 输出改造
  - repo: AXERA-TECH/QAT.Ultralytics
    commit_or_ref: 4c9f2a9413cf
    path: axera-npu/quantizer_configuration.md
    note: 记录 share_qparam 与 regional 输出 qspec 配置能力
version: "1.0.0"
updated_at: 2026-11-27
status: active
summary: 多尺度检测头在量化前直接 Concat 不同动态范围分支易引入严重量化误差或额外 requant，应审计尺度差异并在必要时改为分尺度输出或显式配置 share_qparam。
---

<a id="symptom"></a>
## 触发条件与症状

在目标检测模型执行 `quantizability_audit` 或 `ptq_baseline` 时，若检测头将多尺度特征（或回归/分类分支）直接拼接后做统一 per-tensor 量化，常见现象包括：
- 不同尺度分支的激活值域差异悬殊（如调研记录的 4.9x scale 冲突），低幅值分支（如分类/置信度通道）精度被压塌；
- 导出后的 QuantONNX 在 Concat 附近出现非预期连续 `DQ -> Q` 重排或多余 requant。

<a id="root-cause"></a>
## 根因分析

当多条不同分布的特征张量汇聚到单一 `Concat` 且未在结构或量化配置层面解耦时，单组 per-tensor scale 必须覆盖所有分支的极值，导致窄分布通道有效量化位宽急剧萎缩。

<a id="fix-per-scale-concat"></a>
## 排查与处置步骤

1. 在 `quantizability_audit` 阶段由 Agent 检查目标仓库检测头 `forward` 结构，识别是否存在跨尺度/跨语义直接 `Concat`；
2. 若为结构级冲突，参考 `QAT.Ultralytics` 做法将 `Detect.forward` 调整为训练/导出期 per-scale list 输出，或分离分类与回归分支（须在 `quantizability_audit` 记录结构变更证据）；
3. 若结构已合理但仍出现 Concat 周边多余 requant，在 `quant_config_design` 阶段核对 regional 配置中的 `share_qparam` 与输出 qspec 设置。

<a id="evidence-boundary"></a>
## 适用边界与证据说明

本条目中 4.9x 冲突与 `Detect.forward` 改造方案来自 `QAT.Ultralytics@4c9f2a9`（S1/S2）；是否适用于非 YOLO 检测头须由 Agent 在目标模型浮点激活统计中实测确认，本条目仅作参考（`advisory: true`），不构成自动豁免或自动放行依据。
```

---

## 4. 图谱层规范：轻量化 YAML/JSON 知识图谱与内存索引

### 4.1 七类节点精确 Schema

图谱层全部节点采用统一公共基类 + 7 类强类型区分（`node_type`），严格覆盖 **`operator`、`symptom`、`error_code`、`rule_id`、`root_cause`、`strategy`、`document`** 七种语义实体：

| `node_type` | ID 前缀约定 | 语义职责 | 专有字段 |
| --- | --- | --- | --- |
| `operator` | `op:<canonical_name>` | 算子或典型融合模式（如 `op:Concat`、`op:SiLU`、`op:Conv2d_BN_Act`、`op:QDQ_Edge`） | `canonical_op`, `aliases[]`（如 `aten.conv2d.padding`、`Swish`）, `is_fusion_pattern: bool` |
| `symptom` | `sym:<kebab_slug>` | 可观测的量化/导出/编译现象（如 `sym:extra_requant_inserted`、`sym:cls_channel_collapsed`） | `severity_hint`（`high\|medium\|low`）, `observable_signals[]` |
| `error_code` | `err:<ERROR_CODE>` | 严格 1:1 对应 `02_interface-spec` 错误码闭集的路由入口节点（如 `err:GATE_SYNTACTIC_FAILED`） | `error_code`（须存在于 `02` 错误码闭集）, `domain`（如 `stage` / `gate` / `job` / `kb`） |
| `rule_id` | `rule:<rule_id>` | 严格 1:1 对应 `05` 四大命名空间（`syn.builtin.*` / `syn.adapted.<stage_id>.*` / `sem.builtin.*` / `sem.stage.<stage_id>.*`）的路由入口节点 | `rule_id`（须通过 `RULE_ID_PATTERN_RE` 校验）, `rule_level`（`syntactic\|semantic`）, `rule_origin`（`builtin\|project_adapted`） |
| `root_cause` | `rc:<kebab_slug>` | 导致症状或校验失败的技术根因（如 `rc:unfolded_bn_in_quant_onnx`） | `category`（`model_structure\|quant_config\|export_pipeline\|toolchain_compat\|eval_protocol`）, `evidence_level` |
| `strategy` | `str:<kebab_slug>` | 可执行的排查或处置策略（如 `str:apply_regional_silu_u16`、`str:run_bn_folding_before_export`） | `action_kind`（`model_refactor\|config_adjust\|export_fix\|re_evaluate\|env_check`）, `suggested_rollback_stage`（仅作参考提示，不覆盖 `StageSpec.on_fail`）, `evidence_level` |
| `document` | `doc:<doc_id>` 或 `doc:<doc_id>#<anchor>` | 图谱通向文档层精确章节锚点的终节点 | `doc_id`（点分格式）, `anchor`（无 `#` 小写 `kebab-case`，默认 `"top"`）, `evidence_level`（加载期强制校验与对应文档 front-matter 一致） |

通用节点基类与上下文限定字段（Pydantic v2 概要）：

```python
class GraphNodeBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str = Field(..., pattern=r"^(op|sym|err|rule|rc|str|doc):[A-Za-z0-9._#:-]{2,120}$")
    node_type: Literal[
        "operator", "symptom", "error_code", "rule_id", "root_cause", "strategy", "document"
    ]
    label: str = Field(..., min_length=2, max_length=160)
    stage_ids: list[str] = Field(default_factory=lambda: ["*"])
    chips: list[str] = Field(default_factory=lambda: ["*"])
    model_domains: list[str] = Field(default_factory=lambda: ["*"])
    status: Literal["active", "deprecated"] = "active"

    @field_validator("stage_ids")
    @classmethod
    def validate_node_stage_ids(cls, values: list[str]) -> list[str]:
        for v in values:
            if v != "*" and not SNAKE_CASE_STAGE_RE.match(v):
                raise ValueError(f"invalid stage_id '{v}' in graph node")
        return values
```

### 4.2 边类型 Schema 与合法连接矩阵

图谱层采用有向带权边，每条边声明唯一 `edge_id`、关系类型 `edge_type`、源/目标节点、优先级权重 `weight`（`0.1`–`1.0`，用于同跳数下的确定性排序，非概率推理）以及可选上下文过滤条件：

```python
EdgeType = Literal[
    "MANIFESTS_AS",     # operator / error_code / rule_id -> symptom
    "INDICATES",        # error_code / rule_id / symptom -> root_cause
    "INVOLVES_OP",      # symptom / root_cause -> operator
    "MITIGATED_BY",     # root_cause -> strategy
    "DOCUMENTED_IN",    # strategy / root_cause / operator / rule_id / error_code -> document
    "PRECEDES",         # strategy -> strategy（前置依赖提示，如先折叠 BN 再做 4bit dtype 改写）
    "CONFLICTS_WITH",   # strategy -> strategy（策略互斥警示）
]


class GraphEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edge_id: str = Field(..., pattern=r"^edge:[a-z0-9._:-]{3,120}$")
    edge_type: EdgeType
    src: str
    dst: str
    weight: float = Field(default=0.8, ge=0.1, le=1.0)
    stage_ids: list[str] = Field(default_factory=lambda: ["*"])
    chips: list[str] = Field(default_factory=lambda: ["*"])
    model_domains: list[str] = Field(default_factory=lambda: ["*"])
    rationale: str = Field(default="", max_length=240)
```

**合法连接矩阵（加载期强制校验）**：

| `edge_type` | 允许的 `src.node_type` | 允许的 `dst.node_type` | 路由遍历语义 |
| --- | --- | --- | --- |
| `MANIFESTS_AS` | `operator`, `error_code`, `rule_id` | `symptom` | 从错误/规则/算子展开到可观测症状 |
| `INDICATES` | `error_code`, `rule_id`, `symptom` | `root_cause` | 确定性归因到技术根因 |
| `INVOLVES_OP` | `symptom`, `root_cause` | `operator` | 补充关联算子约束（可选反向展开时限 1 跳，避免语义漂移） |
| `MITIGATED_BY` | `root_cause` | `strategy` | 从根因路由到候选处置策略 |
| `DOCUMENTED_IN` | `strategy`, `root_cause`, `operator`, `rule_id`, `error_code` | `document` | 终结跳：定位到带精确锚点的 Markdown 知识文档 |
| `PRECEDES` | `strategy` | `strategy` | 附带顺序提醒（不作为主终点路径，附加在命中策略说明中） |
| `CONFLICTS_WITH` | `strategy` | `strategy` | 附带互斥警示（避免同时推荐互相冲突的配置方案） |

### 4.3 知识图谱推理模型（Schema 拓扑）

```mermaid
flowchart LR
    OP["operator<br/>(op:Concat, op:SiLU)"]
    ERR["error_code<br/>(err:GATE_SYNTACTIC_FAILED)"]
    RULE["rule_id<br/>(rule:syn.builtin.onnx_qdq_structure)"]
    SYM["symptom<br/>(sym:extra_requant)"]
    RC["root_cause<br/>(rc:scale_conflict)"]
    STR["strategy<br/>(str:split_detect_head)"]
    DOC["document<br/>(doc:kb.pitfall.example#anchor)"]

    OP -->|"MANIFESTS_AS"| SYM
    ERR -->|"MANIFESTS_AS"| SYM
    RULE -->|"MANIFESTS_AS"| SYM
    ERR -->|"INDICATES"| RC
    RULE -->|"INDICATES"| RC
    SYM -->|"INDICATES"| RC
    SYM -.->|"INVOLVES_OP"| OP
    RC -.->|"INVOLVES_OP"| OP
    RC -->|"MITIGATED_BY"| STR
    STR -->|"DOCUMENTED_IN"| DOC
    RC -->|"DOCUMENTED_IN"| DOC
    RULE -->|"DOCUMENTED_IN"| DOC
    ERR -->|"DOCUMENTED_IN"| DOC
    OP -->|"DOCUMENTED_IN"| DOC
    STR -.->|"PRECEDES / CONFLICTS_WITH"| STR
```

### 4.4 YAML 图谱片段样例

以下片段展示“检测头多尺度 Concat 冲突”与“导出 QuantONNX 残留未折叠 BN”两条完整因果链在轻量 YAML 文件中的表达（基于调研事实构造的设计样例）：

```yaml
# graph/nodes/sample_subset.yaml
nodes:
  - node_id: "rule:syn.builtin.onnx_qdq_structure"
    node_type: "rule_id"
    label: "QuantONNX QDQ structure check (including zero unfused BatchNormalization nodes)"
    rule_id: "syn.builtin.onnx_qdq_structure"
    rule_level: "syntactic"
    rule_origin: "builtin"
    stage_ids: ["quant_onnx_export", "qdq_compliance"]

  - node_id: "rc:unfolded_bn_in_quant_onnx"
    node_type: "root_cause"
    label: "BatchNormalization remains unfused before QuantONNX export"
    category: "export_pipeline"
    evidence_level: "S2_repo_doc_verified"
    stage_ids: ["quant_onnx_export", "qdq_compliance"]

  - node_id: "str:fold_bn_before_export"
    node_type: "strategy"
    label: "Run Conv-BN folding / eval mode conversion before dynamo_export"
    action_kind: "export_fix"
    suggested_rollback_stage: "quant_onnx_export"
    evidence_level: "S2_repo_doc_verified"
    stage_ids: ["quant_onnx_export", "qdq_compliance"]

  - node_id: "doc:kb.pitfall.qdq-requant-and-bn#fold-bn"
    node_type: "document"
    label: "QuantONNX unfused BN & requant checklist"
    doc_id: "kb.pitfall.qdq-requant-and-bn"
    anchor: "fold-bn"
    evidence_level: "S2_repo_doc_verified"
    stage_ids: ["quant_onnx_export", "qdq_compliance"]

  - node_id: "op:Concat"
    node_type: "operator"
    label: "Concat operator"
    canonical_op: "Concat"
    aliases: ["torch.cat", "aten.cat.default"]
    is_fusion_pattern: false
    stage_ids: ["quantizability_audit", "quant_config_design", "qdq_compliance"]

  - node_id: "sym:detect_head_scale_conflict"
    node_type: "symptom"
    label: "Multi-scale detection head activation scale conflict after Concat"
    severity_hint: "high"
    observable_signals: ["cls_channel_collapsed", "extra_requant_near_concat"]
    stage_ids: ["quantizability_audit", "ptq_baseline", "qat_training"]
    model_domains: ["detection"]

  - node_id: "rc:multi_scale_concat_range_gap"
    node_type: "root_cause"
    label: "Disparate tensor dynamic ranges concatenated under one per-tensor qparam"
    category: "model_structure"
    evidence_level: "S1_source_verified"
    stage_ids: ["quantizability_audit", "quant_config_design"]
    model_domains: ["detection"]

  - node_id: "str:split_detect_head_per_scale"
    node_type: "strategy"
    label: "Refactor detection head to per-scale list outputs during training/export"
    action_kind: "model_refactor"
    suggested_rollback_stage: "quantizability_audit"
    evidence_level: "S1_source_verified"
    stage_ids: ["quantizability_audit", "quant_config_design", "qat_training"]
    model_domains: ["detection"]

  - node_id: "doc:kb.pitfall.detect-head-concat-scale#fix-per-scale-concat"
    node_type: "document"
    label: "Detection head per-scale Concat remediation guide"
    doc_id: "kb.pitfall.detect-head-concat-scale"
    anchor: "fix-per-scale-concat"
    evidence_level: "S1_source_verified"
    stage_ids: ["quantizability_audit", "quant_config_design", "qat_training"]
    model_domains: ["detection"]
```

```yaml
# graph/edges/sample_subset.yaml
edges:
  - edge_id: "edge:rule_onnx_qdq_structure_indicates_unfolded_bn"
    edge_type: "INDICATES"
    src: "rule:syn.builtin.onnx_qdq_structure"
    dst: "rc:unfolded_bn_in_quant_onnx"
    weight: 1.0
    stage_ids: ["quant_onnx_export", "qdq_compliance"]
    rationale: "Verified in QAT.Ultralytics qat_deployment.md (validate_onnx requires BN=0)"

  - edge_id: "edge:rc_unfolded_bn_mitigated_by_fold"
    edge_type: "MITIGATED_BY"
    src: "rc:unfolded_bn_in_quant_onnx"
    dst: "str:fold_bn_before_export"
    weight: 0.95
    stage_ids: ["quant_onnx_export", "qdq_compliance"]

  - edge_id: "edge:str_fold_bn_documented_in_pitfall"
    edge_type: "DOCUMENTED_IN"
    src: "str:fold_bn_before_export"
    dst: "doc:kb.pitfall.qdq-requant-and-bn#fold-bn"
    weight: 1.0

  - edge_id: "edge:op_concat_manifests_scale_conflict"
    edge_type: "MANIFESTS_AS"
    src: "op:Concat"
    dst: "sym:detect_head_scale_conflict"
    weight: 0.9
    model_domains: ["detection"]
    rationale: "Verified in QAT.Ultralytics MODEL_CHANGES.md (4.9x scale gap)"

  - edge_id: "edge:sym_scale_conflict_indicates_range_gap"
    edge_type: "INDICATES"
    src: "sym:detect_head_scale_conflict"
    dst: "rc:multi_scale_concat_range_gap"
    weight: 0.95
    model_domains: ["detection"]

  - edge_id: "edge:rc_range_gap_mitigated_by_per_scale"
    edge_type: "MITIGATED_BY"
    src: "rc:multi_scale_concat_range_gap"
    dst: "str:split_detect_head_per_scale"
    weight: 0.95
    model_domains: ["detection"]

  - edge_id: "edge:str_per_scale_documented_in_pitfall"
    edge_type: "DOCUMENTED_IN"
    src: "str:split_detect_head_per_scale"
    dst: "doc:kb.pitfall.detect-head-concat-scale#fix-per-scale-concat"
    weight: 1.0
```

### 4.5 加载校验规则与内存索引结构

**启动期（及包测试期）6 项强制校验规则**：

1. **Schema 严格校验**：全部 Markdown front-matter、图谱节点、图谱边与 `manifest.yaml` 通过 Pydantic v2 校验（`extra="forbid"`）。
2. **主键唯一性校验**：全局 `doc_id`、单文档内 `anchor`、全局 `node_id` 与 `edge_id` 不允许重复（仅允许 overlay 显式覆盖 base，不允许同层内重复）。
3. **跨层引用完整性校验**：
   - 每条 `GraphEdge` 的 `src`、`dst` 必须指向已加载节点；
   - 每个 `document` 节点的 `(doc_id, anchor)` 必须在文档层实际存在（`doc_id` 符合点分格式、`anchor` 为无 `#` 的小写 `kebab-case` slug 或 `"top"`），且其 `evidence_level` 与文档 front-matter 严格一致；
   - 所有文档 `error_codes` 与 `error_code` 类型节点必须属于 `02_interface-spec` 导出的合法错误码闭集（否则直接报 `KB_UNKNOWN_ERROR_CODE`）；所有 `rule_ids` 与 `rule_id` 类型节点必须符合 `05` 四大命名空间（`syn.builtin.*` / `syn.adapted.<stage_id>.*` / `sem.builtin.*` / `sem.stage.<stage_id>.*`）；
   - `stage_id` / `stage_ids` 接受默认 10 段、`*` 以及任意合法 `snake_case` 自定义阶段；遇到当前 run 未登记的合法 `snake_case` 阶段时记告警并在路由匹配时按 `"*"` 回退。
4. **连接矩阵与拓扑合法性校验**：每条边须满足 §4.2 合法 `(src.node_type, dst.node_type)` 对；禁止任何 `src == dst` 自环；禁止 `PRECEDES` 形成有向环；对无法到达任何 `active` `document` 节点的 `root_cause` / `strategy` 产出加载警告（测试门禁下可开启严格失败）。
5. **证据溯源完整性校验**：`S1`–`S3` 文档缺少 `sources[]` 或 `commit_or_ref` 为漂移分支名（`main`/`master`/`HEAD`/`latest`）时直接拒绝加载。
6. **语料指纹一致性校验**：计算全局 `corpus_version`；若 `manifest.yaml` 声明了 `expected_content_sha256` 且未处于开发模式，则校验不一致时拒绝加载并报 `KB_CORPUS_INTEGRITY_ERROR`。

**不可变只读内存索引（`KnowledgeIndex`）**：

加载与校验通过后，在内存中构建冻结只读对象 `KnowledgeIndex`（进程级按 `corpus_version` 单例缓存，支持并发只读访问无锁竞争）：

```python
@dataclass(frozen=True)
class KnowledgeIndex:
    corpus_version: str
    kb_schema_version: str
    # 文档主表与锚点切片表
    docs_by_id: Mapping[str, DocRecord]                      # doc_id -> 解析后的文档与 front-matter
    anchors_by_key: Mapping[tuple[str, str], AnchorSlice]    # (doc_id, anchor) -> 切片正文与标题
    # 多维倒排索引（全小写归一化键，仅索引 status == "active" 文档）
    docs_by_stage: Mapping[str, tuple[str, ...]]             # stage_id / "*" -> sorted doc_ids
    docs_by_chip: Mapping[str, tuple[str, ...]]              # chip / "*" -> sorted doc_ids
    docs_by_domain: Mapping[str, tuple[str, ...]]            # model_domain / "*" -> sorted doc_ids
    docs_by_error_code: Mapping[str, tuple[str, ...]]        # error_code -> sorted doc_ids
    docs_by_rule_id: Mapping[str, tuple[str, ...]]           # rule_id -> sorted doc_ids
    docs_by_operator: Mapping[str, tuple[str, ...]]          # canonical/alias op -> sorted doc_ids
    # 图谱主表与邻接表
    nodes_by_id: Mapping[str, GraphNode]
    out_edges: Mapping[str, tuple[GraphEdge, ...]]           # 按 edge_id 预排序，保证遍历顺序确定
    in_edges: Mapping[str, tuple[GraphEdge, ...]]
    # 快速种子映射表
    node_id_by_error_code: Mapping[str, str]                 # ERROR_CODE -> "err:..."
    node_id_by_rule_id: Mapping[str, str]                    # rule_id -> "rule:..."
    node_ids_by_operator: Mapping[str, tuple[str, ...]]      # canonical/alias op -> ("op:...",)
    node_ids_by_symptom: Mapping[str, tuple[str, ...]]       # signal/label token -> ("sym:...",)
```

> **复杂度与规模边界**：设文档数 $D \le 10^3$、节点数 $V \le 5 \times 10^3$、边数 $E \le 2 \times 10^4$，内存占用在数 MB 量级；单次有界 BFS（`max_hops <= 4`）与倒排集合交并的时间复杂度为 $O(\text{visited\_edges} + |C|\log|C|)$（$C$ 为命中候选集），可在毫秒级内完成确定性路由。

---

## 5. `Knowledge Router` 确定性检索与路由算法

### 5.1 查询与响应契约

```python
# 显式排除 S4 的主结果证据等级下限类型（防止 min_evidence_level 传入 S4 破坏"S4 永不进 items[]"不变量）
MinVerifiedEvidenceLevel = Literal["S1", "S2", "S3"]

EVIDENCE_RANK: dict[EvidenceLevel, int] = {
    "S1_source_verified": 40,
    "S2_repo_doc_verified": 30,
    "S3_cross_repo_ref": 20,
    "S4_unverified_claim": 10,
}

MIN_EVIDENCE_RANK_THRESHOLD: dict[MinVerifiedEvidenceLevel, int] = {
    "S1": 40,
    "S2": 30,
    "S3": 20,
}


class KnowledgeQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trigger: Literal["stage_enter", "stage_refresh", "task_group_slice", "step_error", "gate_error", "kb_search"]
    stage_id: str | None = None
    task_group_id: str | None = None
    chip: str | None = None
    model_domain: str | None = None
    framework_route: str | None = "pt2e"
    error_code: str | None = None
    rule_ids: list[str] = Field(default_factory=list)
    operators: list[str] = Field(default_factory=list)
    symptoms: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    required_doc_ids: list[str] = Field(default_factory=list)
    min_evidence_level: MinVerifiedEvidenceLevel = "S3"
    include_unverified_s4: bool = False
    max_hops: int = Field(default=3, ge=1, le=4)
    top_k: int = Field(default=5, ge=1, le=20)


class GraphTraceStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    src: str
    edge_type: EdgeType
    dst: str
    weight: float


class KnowledgeHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str = Field(..., pattern=r"^[a-z0-9][a-z0-9._-]{2,79}$")
    anchor: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str
    advisory: Literal[True] = True
    uri: str                                           # 规范字符串: "kb://<doc_id>#<anchor>"
    evidence_level: EvidenceLevel
    match_channel: Literal["required_doc", "graph_exact", "doc_exact", "graph_hop", "doc_metadata", "keyword"]
    score_tuple: tuple[int, int, int, int, int]        # 可审计的整数化确定性排序键
    hop_count: int
    trace_path: list[GraphTraceStep] = Field(default_factory=list)
    strategy_notes: list[str] = Field(default_factory=list)  # 附带 PRECEDES / CONFLICTS_WITH 警示
    excerpt: str                                       # 按锚点切片并预算裁剪后的正文摘要


class NoMatchDiagnostics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason_codes: list[Literal[
        "no_seed_found",
        "filtered_by_stage",
        "filtered_by_chip",
        "filtered_by_domain",
        "filtered_by_evidence_level",
        "unknown_error_or_rule_id",
        "empty_query_constraints",
    ]]
    candidates_before_filter: int
    filtered_s4_count: int = 0
    suggested_relaxations: list[str] = Field(default_factory=list)


class KnowledgeRouteResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    corpus_version: str
    match_status: Literal["matched", "partial_match", "no_match"]
    advisory: Literal[True] = True
    items: list[KnowledgeHit] = Field(default_factory=list)
    unverified_items: list[KnowledgeHit] = Field(default_factory=list)  # 仅当 include_unverified_s4=True 时单独隔离输出
    no_match_diagnostics: NoMatchDiagnostics | None = None
    warnings: list[str] = Field(default_factory=list)  # 如未登记自定义 stage_id 按 '*' 回退告警
```

### 5.2 两阶段确定性检索、多跳遍历与稳定排序算法

为保证“同一 `corpus_version` + 同一 `KnowledgeQuery` 必然返回完全相同的条目与顺序”，检索算法完全避免浮点误差歧义与非确定性遍历顺序：

#### 第 1 步：上下文归一化与前置过滤判定函数

定义纯函数 `context_specificity(item_values, query_value) -> int`：
- 若 `query_value` 为 `None`：返回 `1`（不限制，视为通过）；
- 若 `query_value` 精确命中 `item_values`：返回 `3`（精确特化匹配）；
- 若为芯片家族匹配（如查询 `ax650n` 命中 `ax650`）：返回 `2`（家族匹配）；
- 若 `"*"` 在 `item_values` 中：返回 `1`（通用通配匹配）；
- 否则返回 `0`（**硬过滤淘汰**，不允许跨不兼容芯片或无关阶段硬凑结果）。
- **未登记自定义阶段回退**：当 `query.stage_id` 为合法 `snake_case` 自定义阶段且未在当前 run 的 `StageRegistry`（或语料阶段索引）登记专属文档时，路由按 `"*"` 回退匹配通用文档，并在 `KnowledgeRouteResult.warnings` 中追加结构化告警（`stage_id_unregistered_fallback:<stage_id>->*`）。

#### 第 2 步：双路径候选召回（图谱多跳 + 文档倒排）

1. **图谱种子定位与有界多跳 BFS**：
   - 将查询中的 `rule_ids`、`error_code`、`operators`（支持 canonical 名与 `aliases` 小写查表）、`symptoms` 映射为初始 `seed_nodes`（按 `(seed_priority, node_id)` 确定性排序）。
   - 执行有界 BFS（`hop <= query.max_hops`，硬上限 4 跳），仅沿主诊断推进边 `{MANIFESTS_AS, INDICATES, MITIGATED_BY, DOCUMENTED_IN}` 遍历（`INVOLVES_OP` 仅在显式提供 `symptoms` 且无直接 `INDICATES` 命中时允许至多 1 跳扩展）：
     - 沿途每经过一条边 `e` 与节点 `v`，检查其 `stage_ids`、`chips`、`model_domains` 是否对当前 `query` 全部满足 `context_specificity > 0`；不满足则立即剪枝；
     - 采用 `(node_id)` 路径最短优策略防止成环；
     - 到达 `node_type == "document"` 节点时，记录一条候选 `(doc_id, anchor)`、最短跳数 `hop_count`、路径最小边权整数化值 `min_weight_bp = round(min_weight * 1000)` 以及完整 `trace_path`；
     - 若路径经过 `strategy` 节点，额外查询其出边 `PRECEDES` / `CONFLICTS_WITH`，把关联提示写入 `strategy_notes`（不额外计入主跳数）。
2. **文档层多维倒排检索**：
   - 若提供 `required_doc_ids`，直接按 `docs_by_id` 查表；任一 `required_doc_id` 缺失或非 `active` 时，抛出 `KB_REQUIRED_DOC_MISSING`（详见 §5.4）；
   - 若提供 `rule_ids` 或 `error_code`，直接查 `docs_by_rule_id` / `docs_by_error_code`，并结合 `stage_id`、`chip`、`model_domain` 做硬过滤；
   - 在 `stage_enter` 预取或 `kb_search` 场景，按非空查询维度分别构造 `(docs_by_stage[stage_id] ∪ docs_by_stage["*"])`、`(docs_by_chip[chip] ∪ docs_by_chip[chip_family] ∪ docs_by_chip["*"])` 与 `(docs_by_domain[model_domain] ∪ docs_by_domain["*"])` 后求交集，并对 `keywords` 执行大小写不敏感子串精确匹配（仅在标题、`summary`、`operators` 与锚点标题上匹配，按命中词数计分）。
3. **同目标去重合并**：
   - 当图谱路径与文档倒排同时命中同一 `(doc_id, anchor)` 时，保留较高 `match_channel` 优先级与更优 `score_tuple`，并保留完整 `trace_path`。

#### 第 3 步：证据等级隔离与确定性多级排序

每个候选条目生成一个 5 元整数排序键 `score_tuple`（全部采用**降序越大越优**），再以 `(doc_id ASC, anchor ASC)` 作为最终决胜键：

| 排序位次 | 维度名称 | 取值与规则（越大越优先） |
| --- | --- | --- |
| 第 1 位 | `channel_rank` | `required_doc=60` > `graph_exact(经 rule_id/error_code 直达)=50` > `doc_exact(文档 front-matter 精确命中 rule_id/error_code)=45` > `graph_hop(经 operator/symptom 多跳到达)=40` > `doc_metadata(阶段/芯片/领域精确匹配)=30` > `keyword=20` |
| 第 2 位 | `specificity_score` | `stage_spec * 10 + chip_spec * 5 + domain_spec * 5`（具体阶段/芯片/领域严格高于 `*` 通配） |
| 第 3 位 | `path_quality` | 图谱命中：`1000 * (5 - hop_count) + min_weight_bp`（跳数越短、边权越高越优）；纯文档命中：`500 + keyword_hits * 50` |
| 第 4 位 | `evidence_rank` | `S1_source_verified=40` > `S2_repo_doc_verified=30` > `S3_cross_repo_ref=20` > `S4_unverified_claim=10` |
| 第 5 位 | `doc_type_priority` | 报错触发时：`pitfall=30 > operator_note=25 > spec_guide=20 > playbook=15 > chip_constraint=10`；入段预取时：`playbook=30 > spec_guide=25 > pitfall=20 > operator_note=15 > chip_constraint=10` |
| 决胜键 | `tie_breaker` | `(doc_id ASC, anchor ASC)`（全局唯一，消除一切排序不确定性） |

**证据等级隔离分流（哨兵硬排除 `S4`）**：
- **Schema 层硬限定**：`KnowledgeQuery.min_evidence_level` 严格限定为 `Literal["S1", "S2", "S3"]`（默认 `"S3"`），**显式排除 `"S4"`**；若调用方试图传入 `"S4"` 或 `"S4_unverified_claim"`，Pydantic 校验立即拒绝并返回 `INPUT_VALIDATION_ERROR`，从根源消除“`>=` 门槛允许传入 `S4` 与 `S4` 永不进 `items[]` 自相矛盾”的漏洞。
- **主结果区准入**：仅当 `item.evidence_level != "S4_unverified_claim"` 且 `EVIDENCE_RANK[item.evidence_level] >= MIN_EVIDENCE_RANK_THRESHOLD[query.min_evidence_level]` 时，候选方可进入主结果 `items[:top_k]`；
- **独立 `S4` 哨兵隔离**：`item.evidence_level == "S4_unverified_claim"` 候选**永远不进入 `items[]`**；仅当 `include_unverified_s4=True` 时，单独放入 `unverified_items[:3]` 并强制在标题/摘要前附加 `[UNVERIFIED / S4]` 隔离标签；默认关闭，且计入 `no_match_diagnostics.filtered_s4_count` 供调用方知悉。

### 5.3 双检索时机与运行时调用约定

严格落实架构 §3.3 与总览 §3.1 的双检索时机与读写边界：

| 检索时机 | 触发入口 | 调用方 | 检索参数来源 | 持久化与状态影响 |
| --- | --- | --- | --- | --- |
| **时机 1A：入段与原地刷新预取** | `stage.enter` / `stage.refresh`（写动作） | `SFL Flow Engine`（`01`） | `SFLContext`（`chip`, `model_domain`）+ 当前 `StageSpec`（`stage_id`, 关联 `operators`, `rule_ids`, `required_doc_ids`） | 生成阶段级 `knowledge_route` 与当前任务组 `prompt` 不可变快照负载，随写事务原子落盘到 `knowledge/<snapshot_id>.json` 与 `prompts/<stage_id>/<snapshot_id>.md`（含 `.meta.json`），`rev + 1`；`stage.refresh` 在 `open` attempt 原地刷新，**不新开 `aNN`、不影响已完成步骤与证据** |
| **时机 1B：组间推进自动刷新与只读取包** | `stage.submit_step` / `job.sync`（写动作自动刷新）与 `stage.next`（严格只读） | `SFL Flow Engine`（`01`） | 正常 `stage.submit_step` / `job.sync` 推进到下一任务组时，传入含新前置证据哈希的上下文；`stage.next` 只读核验 `deps_fingerprint` 并按 `task_group_id` 投影 | 正常推进到下一任务组时，在**同一次写事务（`rev + 1`）**中自动刷新包含新前置证据的 `prompt` 快照；`stage.next` **严格只读，零写盘，不改 `revision`**，若检测到快照 `stale` 则返回 `ok=false` + `STATE_SNAPSHOT_STALE` 并引导调用 `stage.refresh`（见 §7.3） |
| **时机 2A：报错后精准挂接** | `stage.submit_step`（单步语法拒收，返 `GATE_SYNTACTIC_FAILED`）或 `stage.check`（段末规则失败/缺证，返 `GATE_FAILED` / `undetermined`） | `SFL Flow Engine` / `Service API`（`01`/`02`） | 失败项的 `error_code` + `rule_ids[]` + `SFLContext` 元数据（`top_k=3`, `max_hops=3`） | 不改写入段主快照；仅把命中结果按 `ErrorDetail.kb_refs[]` 规范写入本次错误响应（并可随纯审计失败事件 `mutates_state=false` 记录在 `journal.ndjson`，单步语法拒收不递增 `revision`） |
| **时机 2B：运行期主动检索** | `kb.search` / `ax_qat kb search`（严格只读） | Agent / Human / CI 经 `Service API`（`02`） | 调用方显式传入 `error_code` / `rule_ids` / `operators` / `stage_id` / `keywords` | **严格只读，不落盘，不改 `revision`**；返回完整 `KnowledgeRouteResult` 供排障参考 |

### 5.4 `no_match` 显式回报与必要知识缺失区分

系统明确区分“**辅助经验未命中**”与“**声明式必读知识缺失**”两类截然不同的边界条件（同时落实架构 §3.1 F5 与 §2“未命中显式回报，不编造依据”）：

1. **普通检索 `no_match`（不阻断流程，不凑数）**：
   - 当 `items` 为空时，路由返回 `match_status = "no_match"`、`items = []`，并填充 `no_match_diagnostics`（明确指出是没有种子、被 `chip`/`stage` 硬过滤，还是仅有 `S4` 未验证条目被隔离）；
   - 在 `ErrorDetail` 中 `kb_refs` 返回空数组 `[]`；在 `TaskPack` 的参考知识段落中显式渲染 `NO_MATCH (corpus_version=...)`，**绝不回退到无关文档充数，绝不生成推测性操作建议**。
2. **必要知识缺失 `KB_REQUIRED_DOC_MISSING`（阻断 `stage.enter` / `stage.refresh`）**：
   - `StageSpec.required_doc_ids` 已正式冻结写入 `00`/`01` 的 `StageSpec` 模型。若某 `StageSpec` 显式配置了 `required_doc_ids`（例如 `qdq_compliance` 阶段强制挂载 `AXERA_QUANT_SPEC` 规范导读文档），在 `stage.enter` 或 `stage.refresh` 预取阶段发现对应 `doc_id` 不存在、已废弃或文件校验损坏时，抛出确定性错误 `KB_REQUIRED_DOC_MISSING`（已新增登记至 `02` 错误码闭集），中止写事务提交，不生成半成品快照。

### 5.5 `kb_refs` 锚点格式约定（对齐总览 §5.1 与 `02`）

为确保 `02_interface-spec`、`01_sfl-engine` 与 `04` 之间零字段漂移，锚点引用严格分为**最小冻结信封（`ErrorDetail.kb_refs[]`）**与**任务包扩展超集（`TaskPack.knowledge_refs[]`）**，并统一锁定两条标识符格式红线：

- **`doc_id`**：严格点分格式 `^[a-z0-9][a-z0-9._-]{2,79}$`（不含 `/` 或 `.md` 后缀）；
- **`KbRef.anchor`**：严格为**无 `#` 前缀**的小写 `kebab-case` slug（`^[a-z0-9]+(?:-[a-z0-9]+)*$`，整篇固定填 `"top"`）；`#` 仅在拼装规范 URI `kb://<doc_id>#<anchor>` 时附加。

- **`ErrorDetail.kb_refs[]` 条目精确格式**（严格锁定总览 §5.1 与 `02` `KbRef` 四个字段，禁止缺省或改名）：
  ```json
  {
    "doc_id": "kb.pitfall.detect-head-concat-scale",
    "anchor": "fix-per-scale-concat",
    "title": "检测头多尺度 Concat 量化范围冲突与分尺度输出改造",
    "advisory": true
  }
  ```
- **`TaskPack.knowledge_refs[]` 条目格式**（严格超集兼容上述四字段，补充只读溯源信息）：
  ```json
  {
    "doc_id": "kb.pitfall.detect-head-concat-scale",
    "anchor": "fix-per-scale-concat",
    "title": "检测头多尺度 Concat 量化范围冲突与分尺度输出改造",
    "advisory": true,
    "uri": "kb://kb.pitfall.detect-head-concat-scale#fix-per-scale-concat",
    "evidence_level": "S1_source_verified",
    "match_channel": "graph_exact",
    "corpus_version": "kb-1.0.0+sha256:9a4f2c10e7b83d51",
    "excerpt": "1. 在 quantizability_audit 阶段由 Agent 检查目标仓库检测头 forward 结构..."
  }
  ```
- **统一规范字符串表示**：在日志、`STATE.md` 或 Prompt 内联引用中统一写为 `kb://<doc_id>#<anchor>`（例如 `kb://kb.pitfall.detect-head-concat-scale#fix-per-scale-concat`），与 JSON 字段一一无损转换。

### 5.6 证据等级隔离与 `advisory: true` 防越权硬防线

为确保知识库永远停留在“加速排查与统一经验的只读参考”定位，建立三层硬防线：

| 防线层级 | 实现约束 | 可验证检查点 |
| --- | --- | --- |
| **防线 1：模块依赖物理隔离** | `Gate & Reconcile Engine`（`01`/`05`）代码包禁止 import `KnowledgeRouter`、`KnowledgeIndex` 或读取 `knowledge/` 快照目录；规则函数签名仅接收 `EvidenceRef` 与确定性参数，不接收 `knowledge_refs` | 静态依赖检查 / 单元测试验证 `gate` 模块依赖树不包含 `knowledge` 模块 |
| **防线 2：Pydantic 类型硬锁定** | `ErrorDetailKbRef.advisory`、`TaskPackKnowledgeRef.advisory`、`KnowledgeRouteResult.advisory` 均声明为 `Literal[True] = True`；任何构造或反序列化传入 `false` 直接触发 `ValidationError` | 单元测试验证 `advisory=False` 必抛校验异常 |
| **防线 3：Prompt 结构与证据等级双隔离** | `TaskPack` 将知识全部限制在 `SECTION 6: ADVISORY_KNOWLEDGE_REFERENCES`，且与 `SECTION 4: IMMUTABLE_ACCEPTANCE_CRITERIA` 物理分离；`S4_unverified_claim` 默认不进入主参考区，显式开启时必须放在独立 `[UNVERIFIED_S4_WARNING]` 子区，明确禁止作为确定事实引用 | 装配器后置完整性哈希校验（验证 `SECTION 4` 字节哈希不受知识区内容影响） |

---

## 6. `Prompt Assembler` 与 `TaskPack` 装配规范

### 6.1 输入白名单与“零 `User Target Repo` 源码访问”红线

总览 §2 与架构 §1.2 明确规定：**MCP 不具备 LLM 能力，也不读取、解析或修改目标业务仓库源码**。`Prompt Assembler` 在运行期严格执行**输入白名单协议**，仅允许消费以下四类只读内存对象：

| 允许输入来源 | 消费内容 | 明确禁止行为 |
| --- | --- | --- |
| 1. `SFLContext` 归一化元数据与 `context/baseline.json` | `run_id`, `target_chip`, `model_domain`, `model_meta`（模型名/任务类型等标量元数据）, `dataset`, `precision_target`, `eval_protocol`, `baseline_files_sha256`, `stage_id`, `attempt_id`, `spec_version`, `rule_set_version`（`rsv1:<16hex>`）, `delivery` | 禁止读取目标仓库代码目录、权重文件、数据集或执行任意 shell 命令探测源码；**禁止将目标仓裸 `git HEAD` 或请求级 `user_notes` 纳入 `deps_fingerprint`** |
| 2. `StageSpec` 与静态阶段模板 | `StageSpec` 中的 `required_doc_ids[]`, `task_groups[]`, `subflows[]`, `artifacts[]`, `rules[]`, `on_fail[]`, `prompt_template_ref`（逻辑模板 ID `tmpl.<stage_id>.v1`）及对应模板 YAML 文件 | 禁止模板内调用 Python 函数、文件系统读取器或动态代码求值 |
| 3. 上游与本段 `EvidenceRef` 元数据 | 仅 `evidence_id`, `stage_id`, `attempt_id`, `path`, `sha256`, `bytes`, `kind`, `storage_mode`, `produced_by`, `binding_id?`, `freshness` | **绝不根据 `EvidenceRef.path` 打开并内联业务源码或大文件正文**（Agent 自行在本地读取所需文件） |
| 4. `KnowledgeRouteResult` | `corpus_version`, `match_status`, 经锚点切片并预算裁剪后的 `items[]`（`advisory: true`） | 禁止将知识条目注入到验收规则区或覆写阶段目标 |

### 6.2 静态模板结构、逻辑模板 ID 映射与严格变量绑定

- **逻辑模板 ID 冻结约定**：`StageSpec.prompt_template_ref` 全系统统一采用逻辑模板 ID 格式 **`tmpl.<stage_id>.v<major>`**（默认 `tmpl.<stage_id>.v1`，正则 `^tmpl\.[a-z][a-z0-9_]{1,63}\.v\d+$`），禁止填写裸文件路径（避免 `.md` / `.yaml` 相对路径分歧）。
- **确定性文件映射**：`Prompt Assembler` 将 `tmpl.<stage_id>.v1` 确定性解析到 `prompt_templates/stages/<stage_id>.yaml`（加载优先级与 `StageSpec` 一致：`用户配置 overlay 目录 → 包内默认目录`），并在加载期强制校验 YAML 内的 `template_id == stage_spec.prompt_template_ref` 且 `stage_id == stage_spec.stage_id`；任何模板正文或 `base_layout.yaml` 改动均通过 `template_sha256` 反映到唯一 6 维 `deps_fingerprint`：

```yaml
template_id: "tmpl.quant_config_design.v1"
template_schema_version: "1"
stage_id: "quant_config_design"
required_vars:
  - "ctx.run_id"
  - "ctx.target_chip"
  - "ctx.model_domain"
  - "stage.stage_id"
  - "stage.attempt_id"
  - "group.task_group_id"
optional_vars:
  ctx.precision_target: "unspecified (confirm with upstream float_baseline)"
  ctx.user_notes: ""   # 请求级非受信备注：仅渲染到 Section 2 围栏内，显式剔除出 deps_fingerprint
task_group_templates:
  tg_regional_plan:
    goal_template: "为 {{ ctx.model_domain }} 模型设计面向 {{ ctx.target_chip }} 的 global + regional 量化配置，并确保全部 module_names 与可量化性审计结论一致。"
    shared_constraints_templates:
      - "必须保持两层配置结构（global_config + regional_configs），不得修改上游已锁定的浮点评估口径。"
      - "本任务组内全部产物须写入当前尝试目录 {{ stage.attempt_artifact_dir }}，提交前由执行方计算 sha256。"
    step_guidance:
      draft_quant_config: "结合上游 quantizability_audit 产物路径（见 Section 5 清单），在本地阅读目标模型导出图结构后编写量化配置 JSON。"
      verify_module_names: "核对配置中每个 regional module_names 与当前模型图节点名一致，杜绝历史层名残留。"
```

**安全渲染引擎与严格绑定规则**：

1. **受限占位符语法**：仅允许 `{{ <namespace>.<field> }}` 与只读列表迭代（如受限沙箱模板引擎，禁用属性反射 `__class__`/`__globals__`、禁用自定义过滤器代码执行、禁用 `include`/`import` 文件系统加载）。
2. **严格未定义报错（`StrictUndefined`）**：`required_vars` 中任意变量缺失或值为 `None`，或模板中引用了未声明命名空间的变量，装配立即失败并产出内部装配子码 `PROMPT_TEMPLATE_VAR_MISSING` / `PROMPT_TEMPLATE_RENDER_ERROR`（按 §8.1 归口映射至 `02` 闭集 `KB_CORPUS_LOAD_ERROR` / `INTERNAL_UNEXPECTED_ERROR` 并在 `details.subcode` 保留精确子码），绝不静默渲染出空值或半成品 Prompt。
3. **白名单命名空间**：仅开放 `ctx.*`、`stage.*`、`group.*`、`evidence.*`、`rules.*`、`kb.*` 六个只读字典视图。

### 6.3 固定六段式 Prompt 结构与防污染机制

为防止用户备注、异常消息或知识库自由文本污染验收标准（Prompt Injection 或语义漂移），`Prompt Assembler` 渲染的所有阶段任务包 Prompt 必须严格遵循 `base_layout.yaml` 规定的**六段物理隔离结构**：

| 序号 | 固定段落标记 | 数据来源 | 权限与防污染约束 |
| --- | --- | --- | --- |
| 1 | `<<<SECTION_1:RUN_CONTEXT_HEADER>>>` | `SFLContext` 与版本指纹（`run_id`, `stage_id`, `attempt_id`, `task_group_id`, `target_chip`, `model_domain`, `spec_version`, `rule_set_version`（`rsv1:<16hex>`）, `corpus_version`） | 纯机器键值表，所有字符串值剥离换行与 `<<<`/`>>>` 定界符 |
| 2 | `<<<SECTION_2:GOAL_AND_SHARED_CONSTRAINTS>>>` | 静态模板 `goal_template`、`shared_constraints_templates` + 可选隔离的用户备注槽位 | 落实“按任务组下发防口径漂移”；`ctx.user_notes` 只能落入末尾独立围栏 `[UNTRUSTED_USER_NOTE_BEGIN]...[UNTRUSTED_USER_NOTE_END]`，并做定界符转义与长度上限裁剪（≤ 1000 字符）；**`ctx.user_notes` 不参与 `deps_fingerprint` 计算** |
| 3 | `<<<SECTION_3:STEP_EXECUTION_GUIDANCE>>>` | 当前 `task_group_id` 对应步骤清单（`step_id`, `title`, `exec_mode`, 操作指引, 预期产物路径模板） | 落实“细节披露按需、逐步骤”：仅展开当前任务组内尚未完成的步骤，已完成步骤只列 `step_id + completed` 摘要，不展开历史细节 |
| 4 | `<<<SECTION_4:IMMUTABLE_ACCEPTANCE_CRITERIA>>>` | **仅限** `StageSpec.rules[]`、`StepSpec` 预期产物与 `05` 规则元数据只读投影 | **特权只读区**：严禁在此段插值任何用户自由文本或知识库内容；渲染前单独计算本段预期字节哈希 `expected_section4_sha256`，渲染后复算校验一致，确保零污染；段首固化声明：“以下为本段验收口径只读镜像，实际裁决仅以 `stage.submit_step` / `stage.check` 机器与人审结果为准。” |
| 5 | `<<<SECTION_5:UPSTREAM_EVIDENCE_MANIFEST>>>` | 上游及本段前置有效 `EvidenceRef[]` 元数据表（`evidence_id`, `stage_id`, `attempt_id`, `path`, `sha256`, `freshness`） | 仅列路径与哈希清单供 Agent 在本地读取核对；若存在 `stale` / `missing` 证据则在状态列醒目标注 |
| 6 | `<<<SECTION_6:ADVISORY_KNOWLEDGE_REFERENCES>>>` | `KnowledgeRouteResult`（`corpus_version`, `match_status`, `items[]` 切片摘要） | **隔离参考区**：段首固化声明 `advisory: true — 仅作排查与配置参考，绝不修改或豁免 Section 4 验收规则`；若 `no_match` 则输出显式 `NO_MATCH` 诊断；若开启 `S4` 则单独置于 `[UNVERIFIED_S4_WARNING]` 子区 |

**长度预算与确定性裁剪优先级**（默认总渲染上限 12,000 字符，可配置）：
- `SECTION 1`、`SECTION 4`（不可变验收规则区）、`SECTION 5`（关键上游哈希表）为**不可裁剪受保护区**；
- 超出预算时严格按优先级从低到高裁剪：`SECTION 6` `unverified_items` → `SECTION 6` 后排低分条目摘要 → `SECTION 2` 用户备注槽位 → `SECTION 3` 非当前步描述；任何裁剪均追加显式 `[truncated]` 标记与原始 `kb://` 或证据引用，绝不静默丢弃验收标准。

### 6.4 `TaskPack` 内容装配协议

`TaskPack` 是 `stage.next` 返回给 Agent 的核心工作载荷。按总览 §5.1（v1 合稿冻结）约定：`01` 维护权威模型并定位当前 `attempt_id` 与待执行 `task_group_id`；`04` 装配完整 14 个冻结字段（消除 `extra="forbid"` 冲突）；`02` 将其封装在 `ServiceResponse.result` 中透传。

```python
# 与 01_sfl-engine StepStatus 枚举完全一致（替换旧稿非标准字面量）
StepStatus = Literal["pending", "running", "completed", "failed", "stale"]


class TaskPackStepItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_id: str = Field(..., pattern=r"^[a-z][a-z0-9_]{1,63}$")
    title: str = Field(..., min_length=1)
    status: StepStatus
    acceptance_criteria: list[str] = Field(default_factory=list)  # 直接源自 Section 4 只读规则/产物投影
    expected_artifacts: list[str] = Field(default_factory=list)
    guidance: str | None = None                                   # 按需披露：仅对当前/待执行步骤展开


class TaskPackKnowledgeRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str = Field(..., pattern=r"^[a-z0-9][a-z0-9._-]{2,79}$")
    anchor: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str
    advisory: Literal[True] = True
    uri: str
    evidence_level: EvidenceLevel
    match_channel: str
    corpus_version: str
    excerpt: str


class TaskPack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # 全部 14 个字段严格对齐总览 §5.1（v1 合稿冻结）与 01 权威模型
    run_id: str
    stage_id: str = Field(..., pattern=r"^[a-z][a-z0-9_]{1,63}$")
    attempt_id: str = Field(..., pattern=r"^a\d{2,}$")
    task_group_id: str = Field(..., pattern=r"^[a-z][a-z0-9_]{1,63}$")
    goal: str
    shared_constraints: list[str] = Field(default_factory=list)
    steps: list[TaskPackStepItem]
    prompt_snapshot_ref: SnapshotRef                  # kind == "prompt", task_group_id == <task_group_id>, freshness == "fresh"
    knowledge_snapshot_ref: SnapshotRef               # kind == "knowledge_route", task_group_id == "*", freshness == "fresh"
    rendered_prompt: str                              # 对应 prompt_snapshot_ref 完整六段式文本
    upstream_evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    knowledge_refs: list[TaskPackKnowledgeRef] = Field(default_factory=list)  # 每条强制 advisory: true
    knowledge_match_status: Literal["matched", "partial_match", "no_match"]
    section4_integrity_sha256: str = Field(..., pattern=r"^[a-f0-9]{64}$")    # 不可变验收规则区完整性指纹
```

**完整 `TaskPack` 装配输出示例（以 `quant_config_design` 阶段为例，两组快照的 `deps_fingerprint` 由 §7.2 唯一公式实算生成并按 `task_group_id` 严格区分）**：

```json
{
  "run_id": "run_20261127_yolo26n_ax650",
  "stage_id": "quant_config_design",
  "attempt_id": "a01",
  "task_group_id": "tg_regional_plan",
  "goal": "为 detection 模型设计面向 ax650 的 global + regional 量化配置，并确保全部 module_names 与可量化性审计结论一致。",
  "shared_constraints": [
    "必须保持两层配置结构（global_config + regional_configs），不得修改上游已锁定的浮点评估口径。",
    "本任务组内全部产物须写入当前尝试目录 stages/quant_config_design/a01/artifacts/，提交前由执行方计算 sha256。"
  ],
  "steps": [
    {
      "step_id": "draft_quant_config",
      "title": "编写 global + regional 量化配置",
      "status": "pending",
      "acceptance_criteria": [
        "[syntactic/builtin] syn.builtin.quant_config_schema: 合法 JSON 且符合 global_config + regional_configs 结构",
        "[syntactic/builtin] syn.builtin.quant_dtype_range: 位宽仅允许 U4/S4/U8/S8/U16/S16/FP32 枚举且量化范围合法",
        "[syntactic/project_adapted] syn.adapted.quant_config_design.regional_head_coverage: 全部检测头 regional module_names 命中审计节点清单"
      ],
      "expected_artifacts": ["stages/quant_config_design/a01/artifacts/quant_config.json"],
      "guidance": "结合上游 quantizability_audit 产物路径（见 Section 5 清单），在本地阅读目标模型导出图结构后编写量化配置 JSON。"
    }
  ],
  "prompt_snapshot_ref": {
    "snapshot_id": "snap_prompt_quant_config_design_a01_tg_regional_plan_7c3e91a2",
    "kind": "prompt",
    "stage_id": "quant_config_design",
    "attempt_id": "a01",
    "task_group_id": "tg_regional_plan",
    "path": "prompts/quant_config_design/snap_prompt_quant_config_design_a01_tg_regional_plan_7c3e91a2.md",
    "sha256": "7c3e91a24b11f890d56c2a3e8b71a4c90e12d3f4a5b6c7d8e9f0a1b2c3d4e5f6",
    "deps_fingerprint": "c6ede9d4e5e8e34430a1ba997650768157bdf34ca608210861c98603651983ca",
    "corpus_version": "kb-1.0.0+sha256:9a4f2c10e7b83d51",
    "freshness": "fresh",
    "created_at": "2026-11-27T08:00:00Z"
  },
  "knowledge_snapshot_ref": {
    "snapshot_id": "snap_kb_quant_config_design_a01_4d2a88c1",
    "kind": "knowledge_route",
    "stage_id": "quant_config_design",
    "attempt_id": "a01",
    "task_group_id": "*",
    "path": "knowledge/snap_kb_quant_config_design_a01_4d2a88c1.json",
    "sha256": "4d2a88c19e0f3a2b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a4b",
    "deps_fingerprint": "a334e3245583c309f8adef04f18fe8996ed69eac2d02be683f53f3a99f77ec2a",
    "corpus_version": "kb-1.0.0+sha256:9a4f2c10e7b83d51",
    "freshness": "fresh",
    "created_at": "2026-11-27T08:00:00Z"
  },
  "rendered_prompt": "<<<SECTION_1:RUN_CONTEXT_HEADER>>>\n...",
  "upstream_evidence_refs": [
    {
      "evidence_id": "ev_s1_audit_report",
      "stage_id": "quantizability_audit",
      "attempt_id": "a01",
      "path": "stages/quantizability_audit/a01/artifacts/audit_report.json",
      "sha256": "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90",
      "bytes": 18432,
      "kind": "audit_report",
      "storage_mode": "inline",
      "produced_by": "agent",
      "binding_id": null,
      "freshness": "verified"
    }
  ],
  "knowledge_refs": [
    {
      "doc_id": "kb.pitfall.detect-head-concat-scale",
      "anchor": "fix-per-scale-concat",
      "title": "检测头多尺度 Concat 量化范围冲突与分尺度输出改造",
      "advisory": true,
      "uri": "kb://kb.pitfall.detect-head-concat-scale#fix-per-scale-concat",
      "evidence_level": "S1_source_verified",
      "match_channel": "graph_hop",
      "corpus_version": "kb-1.0.0+sha256:9a4f2c10e7b83d51",
      "excerpt": "3. 若结构已合理但仍出现 Concat 周边多余 requant，在 quant_config_design 阶段核对 regional 配置中的 share_qparam 与输出 qspec 设置。"
    }
  ],
  "knowledge_match_status": "matched",
  "section4_integrity_sha256": "2b8f0c11d4a7e5f9c3b1a8e6d2f0c4b7a9e3d5f1c8b2a6e0d4f8c1b5a9e2d6f0"
}
```

---

## 7. 不可变快照留痕、`deps_fingerprint` 与 `stale` 重装配机制

### 7.1 `SnapshotRef` 规范与不可变磁盘落盘约定

严格遵循架构 §4.1–§4.2 的不可变留痕原则：每次装配生成的 Prompt 文本与知识路由结果均以**只增不改（Append-Only / Immutable）**方式留存，解释“当时 Agent 依据什么约束与知识执行该阶段”。重装配时生成全新的 `snapshot_id` 与文件，旧文件永远保留不删、不覆写，仅在 `SFLContext` 与 `journal.ndjson` 中将旧 `SnapshotRef.freshness` 翻转为 `stale`。

| 快照类型 (`kind`) | run 内相对路径格式（对齐 `01` `Run Store` 布局） | 持久化内容 | 写入执行者 |
| --- | --- | --- | --- |
| `prompt` | `prompts/<stage_id>/<snapshot_id>.md`（配套元数据 `prompts/<stage_id>/<snapshot_id>.meta.json`） | `.md` 存完整六段式 `rendered_prompt`（其 UTF-8 字节哈希即 `ref.sha256`）；`.meta.json` 存序列化 `SnapshotRef`（含 `deps_fingerprint`、`corpus_version`、`created_at` 与 `section4_integrity_sha256`） | `04` 生成内容负载，`SFL Flow Engine`（`01`）经 `Run Store` 单事务原子写 |
| `knowledge_route` | `knowledge/<snapshot_id>.json` | Canonical JSON：完整 `KnowledgeQuery`、`KnowledgeRouteResult`（含 `trace_path`、`score_tuple`、`no_match_diagnostics`、`warnings`）与 `SnapshotRef` 元数据 | 同上 |

`SnapshotRef` 字段精度约定（严格对齐总览 §5.1 v1 与 `01` 权威模型）：

```python
from datetime import datetime


class SnapshotRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(..., pattern=r"^snap_(prompt|kb)_[a-z0-9_]+_[a-f0-9]{8}$")
    kind: Literal["prompt", "knowledge_route"]
    stage_id: str = Field(..., pattern=r"^[a-z][a-z0-9_]{1,63}$")
    attempt_id: str = Field(..., pattern=r"^a\d{2,}$")
    task_group_id: str = Field(
        ...,
        pattern=r"^(\*|[a-z][a-z0-9_]{1,63})$",
        description="Prompt 快照填具体 task_group_id；knowledge_route 快照固定为 '*'",
    )
    path: str = Field(
        ...,
        description="run 工作区相对路径：prompts/<stage_id>/<snapshot_id>.md 或 knowledge/<snapshot_id>.json",
    )
    sha256: str = Field(..., pattern=r"^[a-f0-9]{64}$")
    deps_fingerprint: str = Field(..., pattern=r"^[a-f0-9]{64}$")
    corpus_version: str
    freshness: Literal["fresh", "stale"] = "fresh"
    created_at: datetime

    @model_validator(mode="after")
    def validate_path_and_scope(self) -> "SnapshotRef":
        if self.kind == "knowledge_route":
            if self.task_group_id != "*":
                raise ValueError("knowledge_route SnapshotRef requires task_group_id='*'")
            expected_path = f"knowledge/{self.snapshot_id}.json"
        else:
            if self.task_group_id == "*":
                raise ValueError("prompt SnapshotRef requires a concrete snake_case task_group_id")
            expected_path = f"prompts/{self.stage_id}/{self.snapshot_id}.md"
        if self.path != expected_path:
            raise ValueError(f"SnapshotRef.path '{self.path}' must equal canonical '{expected_path}'")
        return self


class SnapshotPayload(BaseModel):
    """04 返回给 01 (SFL Flow Engine) 落盘的纯内存交付包，04 本身不写盘。"""
    model_config = ConfigDict(extra="forbid")

    ref: SnapshotRef
    content_utf8: str                           # sha256(content_utf8.encode("utf-8")) == ref.sha256
    companion_meta_path: str | None = None      # kind == "prompt" 时为 prompts/<stage_id>/<snapshot_id>.meta.json
```

### 7.2 唯一 6 维 `deps_fingerprint` 计算规范（`PromptAssembler.compute_deps_fingerprint()`）

**全系统唯一计算入口冻结**：`PromptAssembler.compute_deps_fingerprint()` 为全系统唯一合法的依赖指纹计算入口；`01_sfl-engine` 在 `stage.enter`、`stage.refresh`、`stage.submit_step`、`job.sync`、`stage.next` 与 `run.reconcile`（维度 6 快照巡检）中**全部直接调用此函数**，严禁另行维护平行公式，彻底消除跨组件对同一快照新鲜度判定分歧。

对于给定作用域坐标 `(stage_id, task_group_id)`（`prompt` 快照填具体 `task_group_id`，`knowledge_route` 快照固定填 `"*"`），指纹覆盖以下 **6 项确定性依赖维度**并按 Canonical JSON（`sort_keys=True, separators=(",", ":"), ensure_ascii=False`）序列化后计算 `SHA-256`：

1. **`stage_spec_sha256`**：规范化 `StageSpec` 的 SHA-256（覆盖 `stage_id`、`stage_kind`、`spec_version`、`required_doc_ids`、`subflows`、`task_groups`、`checkpoints`、`artifacts`、`rules`、`on_fail`、`prompt_template_ref`）。
2. **`template_sha256`**：`base_layout.yaml` 与映射解析后的 `prompt_templates/stages/<stage_id>.yaml` 合并规范化 SHA-256。
3. **`rule_set_version`**：直接消费 `05`/`01` 冻结的唯一内容寻址版本 `rsv1:<16hex>`（该版本已完整覆盖当前阶段所有规则的 `script_sha256`、`approval_status`、`params_sha256` 与 `rubric_sha256`，无需在指纹内重复展开 `stage_rules` 明细）。
4. **`corpus_version`**：双形态知识库全局内容版本 `<corpus_semver>+sha256:<16hex>`。
5. **`baseline_digest`**：覆盖固定基线参数（`chip`、`model`、`dataset`、`eval_protocol`）与 **`baseline_files_sha256`**（仅覆盖参与判定的固定基线文件，如评估配置、固定校验表）；**明确剔除目标仓裸 `git HEAD` 与请求级 `user_notes`**——Agent 在 QAT 工程中需正常修改目标仓代码并提交 commit，纳入裸 `git HEAD` 会导致每次提交触发无效全局 `stale`；调整临时备注 `user_notes` 也不应使已冻结快照失效。
6. **`upstream_evidence_hashes`**：按键 `"<stage_id>:<evidence_id>"` 升序排列的已接纳证据 64 位 SHA-256 映射（覆盖上游有效阶段证据及同 `aNN` 内本任务组之前的已接纳前置步骤证据）。

```python
import hashlib
import json
from collections.abc import Mapping
from typing import Any


def sha256_canonical_json(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class PromptAssembler:
    @staticmethod
    def compute_baseline_digest(
        *,
        chip: str,
        model: Mapping[str, Any],
        dataset: Mapping[str, Any] | str,
        eval_protocol: Mapping[str, Any] | str,
        baseline_files_sha256: Mapping[str, str],
    ) -> str:
        """计算受控上下文基线摘要：仅覆盖固定基线与参与判定的固定文件哈希；明确剔除裸 git HEAD 与请求级 user_notes。"""
        return sha256_canonical_json(
            {
                "chip": chip.strip().lower(),
                "model": dict(model),
                "dataset": dict(dataset) if isinstance(dataset, Mapping) else dataset,
                "eval_protocol": dict(eval_protocol) if isinstance(eval_protocol, Mapping) else eval_protocol,
                "baseline_files_sha256": dict(sorted(baseline_files_sha256.items())),
            }
        )

    @staticmethod
    def compute_deps_fingerprint(
        *,
        stage_id: str,
        task_group_id: str,
        stage_spec_sha256: str,
        template_sha256: str,
        rule_set_version: str,
        corpus_version: str,
        baseline_digest: str,
        upstream_evidence_hashes: Mapping[str, str],
    ) -> str:
        """全系统唯一 6 维 deps_fingerprint 计算入口（01 reconcile 与 stage.next 统一复用）。"""
        return sha256_canonical_json(
            {
                "fingerprint_schema": "1",
                "stage_id": stage_id,
                "task_group_id": task_group_id,
                "stage_spec_sha256": stage_spec_sha256,
                "template_sha256": template_sha256,
                "rule_set_version": rule_set_version,
                "corpus_version": corpus_version,
                "baseline_digest": baseline_digest,
                "upstream_evidence_hashes": dict(sorted(upstream_evidence_hashes.items())),
            }
        )
```

**可复现 Canonical JSON 负载样例（直接对应 §6.4 `quant_config_design` 示例，实算双指纹严格不同）**：

```json
{
  "fingerprint_schema": "1",
  "stage_id": "quant_config_design",
  "task_group_id": "tg_regional_plan",
  "stage_spec_sha256": "3f8a9c12e4b701d5a6c9e2f0b4d8a1c3e5f7092b4d6a8c0e2f4a6b8c0d2e4f60",
  "template_sha256": "9b2e4d6f8a0c1e3a5b7d9f1c3e5a7b9d0f2c4e6a8b0d2f4e6a8c0e2a4b6d8f01",
  "rule_set_version": "rsv1:7a9c1e3b5d7f9012",
  "corpus_version": "kb-1.0.0+sha256:9a4f2c10e7b83d51",
  "baseline_digest": "523993d67256b108a57c99f76074567e31e5962d41c73270d7b216f2e8c2528f",
  "upstream_evidence_hashes": {
    "quantizability_audit:ev_s1_audit_report": "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90"
  }
}
```

- 上述 `task_group_id = "tg_regional_plan"` 负载的 Canonical JSON SHA-256 为 `c6ede9d4e5e8e34430a1ba997650768157bdf34ca608210861c98603651983ca`（对应 §6.4 `prompt_snapshot_ref.deps_fingerprint`）；
- 将 `task_group_id` 替换为 `"*"` 其余不变时，Canonical JSON SHA-256 为 `a334e3245583c309f8adef04f18fe8996ed69eac2d02be683f53f3a99f77ec2a`（对应 §6.4 `knowledge_snapshot_ref.deps_fingerprint`），两份快照指纹严格区分且可作为单元测试 fixture 逐字节复现。

关键设计要点：

1. **只依赖生效上游与前置步骤证据哈希**：`upstream_evidence_hashes` 仅收录本段所依赖的上游有效阶段证据，以及同 `aNN` 内本任务组之前**已接纳（`verified` / `staged`）**的前置步骤证据；绝不包含语法被拒的失败提交，因此单步提交被拒后重交不会引起 `deps_fingerprint` 抖动。
2. **无缝承接 `05` 规则与审批变更传播**：由于 `rule_set_version`（`rsv1:<16hex>`）已由 `05`/`01` 纳入 `script_sha256`、`approval_status`、`params_sha256` 与 `rubric_sha256`，项目适配脚本更新、首次锁盘（`validated -> approved`）或吊销（`rule.revoke`）都会自动翻转 `rule_set_version` 并立即触发对应阶段 Prompt 快照失效标 `stale`。
3. **跨主机确定性与抗抖动**：所有输入均为规范化字段与内容哈希，不含时间戳、主机名、绝对路径、裸 `git HEAD` 或请求级 `user_notes`。

### 7.3 `stale` 失效判定规则与重装配触发矩阵

任何快照的实时新鲜度由纯函数 `evaluate_snapshot_freshness(snapshot_ref, current_deps_fingerprint)` 判定：

- 若 `snapshot_ref.freshness == "stale"`：保持 `stale`（已由引擎写动作/传播规则显式标记，不可逆回 `fresh`）；
- 若 `snapshot_ref.deps_fingerprint != current_deps_fingerprint`：判定为 `stale`，并产出精确的字段级 `stale_reasons[]`（例如 `upstream_evidence_changed:quant_config_design:ev_s2_quant_config`、`rule_set_version_changed:rsv1:7a9c1e3b5d7f9012->rsv1:9f12c4e8a0b35678`、`corpus_version_changed`、`template_changed`、`stage_spec_changed`、`baseline_digest_changed`）；
- 仅当持久化标记为 `fresh` 且实时 `deps_fingerprint` 完全相等时，才判定为 `fresh`。

**全部变更场景下的失效传播、只读红线与重装配触发矩阵**（对齐总览 §3.1、§3.2 与 §4.2）：

| 触发事件 | `deps_fingerprint` 是否变化 | 是否新开 `aNN` | 受影响快照标记为 `stale` 的时机 | 重装配触发入口与落盘方式 |
| --- | --- | --- | --- | --- |
| **1. 单步提交语法被拒后就地重交**（`stage.submit_step` 失败再交） | **否**（失败尝试未入有效证据） | **否**（沿用当前 `aNN`） | 无快照标 `stale`；`revision` 不递增（纯审计 `mutates_state=false`） | 无需重装配；错误响应经 `Knowledge Router` 附带 `ErrorDetail(code="GATE_SYNTACTIC_FAILED", rule_id, kb_refs)` 指引 Agent 本地修正重提 |
| **2. 正常 `stage.submit_step` / `job.sync` 推进到下一任务组，或已接纳单步重跑覆写**（`replace_accepted=true`） | **是**（新增或更新同段前置步骤的 `EvidenceRef.sha256`） | **否**（沿用当前 `aNN`） | 推进到下一任务组时直接生成包含新前置证据的新快照；重跑覆写时，引擎沿本段步骤依赖图将下游步骤与依赖旧证据的快照标 `stale` | **自动事务内刷新**：正常 `stage.submit_step` / `job.sync` 推进到下一任务组时，在**同一次写事务（`rev + 1`）**内自动调用 `PromptAssembler` 刷新并落盘包含新前置证据的 `prompt` 快照；若因重跑覆写留下过期快照，也可经 `stage.refresh` 在当前 `open` attempt 原地刷新，旧快照保留 |
| **3. 整段换尝试重试**（`stage.update(retry)`） | 视入段前上下文/规则是否变更；且 `attempt_id` 切换 | **是**（`stage.enter` 唯一开启 `aNN+1`） | `stage.update(retry)` 事务内将旧 `aNN` 关联快照统一标 `stale` | 下次 `stage.enter` 写动作内重新执行知识路由 + Prompt 装配，生成 `aNN+1` 的 `fresh` 快照并原子落盘 |
| **4. 跨段回退 / 上游配置变更**（如回退至 `S2` 改动量化配置后重进 `S3`/`S4`） | **是**（`upstream_evidence_hashes` 变化） | **是**（回到 `target` 及重进下游段时由 `stage.enter` 开启新 `aNN`） | `stage.update(rollback, target)` 事务内将 `[target, current]` 区间全部下游快照标 `stale` | 逐段重新 `stage.enter` 时按最新上游 `EvidenceRef.sha256` 重装配并冻结新快照 |
| **5. 外部依赖变更**（`05` 适配脚本经 `rule.approve`/`rule.revoke` 变更 `rule_set_version`，或知识库 `corpus_version` / 模板 `template_sha256` / `baseline_files_sha256` 升级） | **是**（对应维度变化） | **否**（`open` attempt 原地刷新不新开 `aNN`；已结案阶段见下方注） | `rule.approve`/`rule.revoke`、`run.reconcile` 巡检或 `stage.next` 实时指纹比对发现不一致 | **`stage.next` 严格保持只读**：发现 `stale` 时**不写盘、不改 `revision`、不返过期 `TaskPack`**，返回 `ok=false`、`code="blocked"`、`error.code="STATE_SNAPSHOT_STALE"` 与 `stale_reasons[]`，并在 `next_actions` 中引导调用正式冻结写动作 **`stage.refresh`**（CLI `ax_qat stage refresh`）；`stage.refresh` 在当前 `open` attempt 原地生成并原子落盘新不可变快照（`rev + 1`），**不新开 `aNN`、不影响已完成步骤与既有证据**，随后调用 `stage.next` 获取最新 `TaskPack` |

> **关键接缝说明**：
> - 上述第 2、5 行完整闭合了“只读红线 vs 原地刷新”接缝：`stage.next` 严格保持只读，遇到过期返回 `ok=false` + `STATE_SNAPSHOT_STALE` 并引导 `stage.refresh`（CLI `ax_qat stage refresh`）；常规步骤/作业推进到下一任务组时，则由 `stage.submit_step` / `job.sync` 在同一次写事务中自动刷新包含新前置证据的快照，避免每跨一个任务组都额外多发一次 `stage.refresh`。
> - 若规则升级发生在**已结案阶段**（无 `open` attempt，仅 `active_verdict_stale=true`），按总览 §4.2 规定不调用 `stage.refresh`，而是直接对该已结案 attempt 执行原地只读复验 `stage.check` 复用原冻结证据追加新判定；仅当复验失败需要重新产出产物时，才通过 `stage.update(retry|rollback)` + `stage.enter` 开启新 `aNN`。

### 7.4 跨详设场景 #4 贯通：单步就地修正 vs 上游变更与 `stage.refresh` 原地重装配

本节完整贯通总览 §5.5 场景 #4，展示在同一条 `S2 (quant_config_design)` → `S3 (ptq_baseline)` 执行链上，三类变更如何分别触发 `04` 的排障检索、回退重入新 `aNN` 以及 `open` attempt 原地 `stage.refresh`：

```mermaid
sequenceDiagram
    autonumber
    participant Agent as AI Agent (Local Repo)
    participant API as Service API (02)
    participant Engine as SFL Flow Engine (01)
    participant Router as Knowledge Router (04)
    participant Assembler as Prompt Assembler (04)
    participant Store as Run Store SSOT (01)

    Note over Agent,Store: Case A: Single-Step Syntax Reject (No new aNN, rev unchanged, No stale)
    Agent->>API: stage.submit_step(S2, a01, quant_config.json, expected_rev=5)
    API->>Engine: submit_step(...)
    Engine->>Engine: Run syn.builtin.quant_dtype_range -> FAIL
    Engine->>Router: route(trigger="step_error", stage_id="quant_config_design", rule_ids=["syn.builtin.quant_dtype_range"])
    Router-->>Engine: kb_refs[{doc_id, anchor, title, advisory:true}]
    Engine->>Store: Append pure-audit reject event (mutates_state=false, rev stays 5, snapshots fresh)
    Engine-->>API: ok=false, ErrorDetail(code="GATE_SYNTACTIC_FAILED", rule_id=..., kb_refs=[...])
    API-->>Agent: Return ErrorDetail + kb_refs (advisory: true, rev=5)
    Agent->>Agent: Fix dtype in local config per kb_refs & re-hash
    Agent->>API: stage.submit_step(S2, a01, fixed quant_config.json, expected_rev=5)
    API->>Engine: submit_step(...) -> PASS
    Engine->>Assembler: Auto-refresh next task group prompt snapshot with ev_s2_v1 hash
    Engine->>Store: Atomic Tx: commit ev_s2_v1 + refreshed next-group snapshot (rev=6)

    Note over Agent,Store: Case B1: Upstream Config Rollback -> Stale Propagation & New aNN
    Agent->>API: stage.update(action="rollback", target="quant_config_design", expected_rev=12)
    API->>Engine: rollback(S3 -> S2)
    Engine->>Store: Mark S3(a01) evidence & snapshots [prompt, knowledge_route] = stale (rev=13)
    Agent->>API: stage.enter(stage_id="quant_config_design", expected_rev=13)
    Engine->>Router: Pre-fetch KB for S2 (a02)
    Engine->>Assembler: Assemble S2 (a02) TaskPack & new SnapshotPayload
    Engine->>Store: Atomic Tx: open S2 a02, write immutable snapshots (rev=14)
    Note over Agent,Store: Agent updates regional_configs & passes S2(a02) -> ev_s2_v2 (new sha256)
    Agent->>API: stage.enter(stage_id="ptq_baseline", expected_rev=18)
    Engine->>Assembler: PromptAssembler.compute_deps_fingerprint() with ev_s2_v2 + latest rsv1
    Assembler-->>Engine: New deps_fingerprint != S3(a01) -> build fresh S3(a02) snapshots
    Engine->>Store: Atomic Tx: open S3 a02, write prompts/ & knowledge/, keep a01 frozen (rev=19)

    Note over Agent,Store: Case B2: Rule/Template/KB Update on Open Attempt -> stage.refresh In-Place
    Note over Engine,Store: rule.approve updates rsv1 (or template/KB upgraded) while S3(a02) is open (rev=20)
    Agent->>API: stage.next(stage_id="ptq_baseline")
    API->>Engine: Read-only verify PromptAssembler.compute_deps_fingerprint() -> MISMATCH
    Engine-->>API: ok=false, code="blocked", error.code="STATE_SNAPSHOT_STALE", next_actions=[stage.refresh] (rev stays 20)
    API-->>Agent: Return STATE_SNAPSHOT_STALE + stale_reasons[]
    Agent->>API: stage.refresh(stage_id="ptq_baseline", expected_rev=20)
    API->>Engine: refresh(S3, open a02)
    Engine->>Router: Re-route KB if knowledge_route snapshot stale
    Engine->>Assembler: Reassemble prompt snapshot with latest rsv1 / template / corpus_version
    Engine->>Store: Atomic Tx: mark old S3(a02) snapshots stale, write new immutable snapshots (rev=21, same a02)
    Agent->>API: stage.next(stage_id="ptq_baseline")
    API->>Engine: Read-only verify freshness(S3 a02 new snapshot) == fresh
    Engine-->>API: Return fresh TaskPack(S3, a02) with updated Section 4 & advisory knowledge_refs
```

**分支对比核对表（场景 #4 核心状态变化）**：

| 观察项 | 分支 A：单步语法拒收就地修正 | 分支 B1：`S2` 量化配置变更回退重跑 | 分支 B2：`05` 适配脚本锁盘升级 / 模板或语料更新（当前段 `a02` 仍 `open`） |
| --- | --- | --- | --- |
| 触发变化 | `quant_config.json` 含非法位宽被 `syn.builtin.quant_dtype_range` 拦截 | `ev_s2_quant_config.sha256` 变更（`a01` → `a02`） | `rule_set_version`（`rsv1:<16hex>`）、`template_sha256` 或 `corpus_version` 变更 |
| `Attempt` 与 `revision` 变化 | 沿用 `S2/a01`；拒收不递增 `revision`，修正通过后 `rev+1` 并自动刷新下一任务组快照 | `S2` 新开 `a02`，下游 `S3` 重新进入时新开 `a02` | **不新开 `aNN`**：`stage.next` 只读拒返（`rev` 不变）；调用 `stage.refresh`（CLI `ax_qat stage refresh`）在当前 `open` `a02` 原地落盘新快照（`rev+1`），**不影响已完成步骤与既有证据** |
| 旧快照处置 | 保持 `fresh`，不重装配 | `S3/a01` 的 `prompt` 与 `knowledge_route` 快照标 `stale`，磁盘旧文件冻结保留 | 原快照标 `stale`，磁盘旧文件冻结保留，追加新 `snapshot_id` 文件（`prompts/<stage_id>/<snapshot_id>.md` + `.meta.json` / `knowledge/<snapshot_id>.json`） |
| `04` 扮演角色 | `Knowledge Router` 按 `rule_id` 产出 `ErrorDetail(code="GATE_SYNTACTIC_FAILED", kb_refs)` | `S3` `stage.enter` 调用 `PromptAssembler.compute_deps_fingerprint()` 重装配全新 `TaskPack` 与快照 | `stage.next` 调用 `PromptAssembler.compute_deps_fingerprint()` 返回 `STATE_SNAPSHOT_STALE` + `stale_reasons[]`；`stage.refresh` 重装配更新 Section 4 验收口径与知识引用 |

**与其他三类贯通场景（总览 §5.5 #1–#3）的接缝摘要**：

- **场景 #1（缺证/待人审分支）**：`stage.check` 产出 `undetermined` 或 `fail`（`GATE_FAILED`）时，`04` 可按缺失/失败项的 `rule_id` 返回 `ErrorDetail.kb_refs`（如说明如何生成合规证据），但不参与 `stage.confirm` 人审或 Human-only CLI `stage.waive`，也不影响 `--strict` 拦截。
- **场景 #2（判定返回后中断恢复）**：新 Agent 经 `run.status` / `run.reconcile` 恢复时，直接读取 `SFLContext` 中指向的不可变 `prompts/<stage_id>/<snapshot_id>.md` 与 `knowledge/<snapshot_id>.json` 快照及最近一次失败 `ErrorDetail.kb_refs`，无需任何历史对话上下文即可完整还原当前任务约束与已引用知识。
- **场景 #3（长作业跨会话接手）**：长耗时训练/导出作业在 `job.sync` 入账为 `succeeded` 并推进到下一任务组时，同事务自动刷新包含新产物的 `prompt` 快照；若入账为 `failed` 且携带标准 `error_code` / `rule_id`，服务端同步调用 `Knowledge Router` 附带 `kb_refs`，新接手 Agent 亦可直接通过只读 `kb.search` 按错误码和算子排查原因。

---

## 8. 异常分类与跨专题对齐检查表

### 8.1 本模块涉及的错误码契约（严格对齐 `02` 错误码闭集）

全模块所有 `ErrorDetail.severity` 严格限定为 `error | fatal`（与 `02` `ErrorSeverity` 完全一致），所有对外错误码严格对齐 `02_interface-spec` 冻结闭集：

| 错误码（`ErrorCode` / 装配内部子码） | 所属域（`domain`） | `02` 闭集登记状态与 `ResponseCode` | 严重度（`severity`） | 触发时机与处置行为 |
| --- | --- | --- | --- | --- |
| `KB_CORPUS_UNAVAILABLE` | `kb` | `02` 已有枚举（`storage_error`） | `error` | 本地知识库目录缺失或不可读，阻断入段/刷新快照生成 |
| `KB_CORPUS_LOAD_ERROR` | `kb` | `02` 新增登记（`storage_error`） | `error` | 启动期加载文档/图谱 Schema、引用完整性、静态模板 Schema 或合法连接矩阵校验失败；fail-fast 列出具体文件、字段与行/键名 |
| `KB_CORPUS_INTEGRITY_ERROR` | `kb` | `02` 新增登记（`storage_error`） | `error` | `manifest.yaml` 声明指纹与实算内容 SHA-256 不一致，拒绝加载损坏或被篡改的语料包 |
| `KB_UNKNOWN_ERROR_CODE` | `kb` | `02` 新增登记（`invalid_input`） | `error` | 语料文档 `error_codes` 或图谱 `error_code` 节点引用未在 `02` 闭集登记的错误码；加载期/CI 校验期直接失败，防止错误码漂移 |
| `KB_REQUIRED_DOC_MISSING` | `kb` | `02` 新增登记（`not_found`） | `error` | `stage.enter` / `stage.refresh` 预取时 `StageSpec.required_doc_ids` 缺失或非 `active`，阻断写事务提交，不生成半成品快照 |
| `STATE_SNAPSHOT_STALE` | `state` | `02` 已有枚举（`blocked`） | `error` | `stage.next` 严格只读检查发现当前活跃快照已过期或 `deps_fingerprint` 不匹配；返回 `ok=false`、`stale_reasons[]` 并在 `next_actions` 引导调用 `stage.refresh`（不写盘、不改 `revision`） |
| `PROMPT_TEMPLATE_VAR_MISSING`（`details.subcode`） | `kb` / `internal` | 归口映射至 `KB_CORPUS_LOAD_ERROR` / `INTERNAL_UNEXPECTED_ERROR`（不进 KB `error_codes`） | `error` | 静态模板渲染时 `required_vars` 缺失、值为 `None` 或引用非法命名空间；阻断装配并在 `details` 返回缺失变量清单与 `subcode` |
| `PROMPT_SECTION4_TAMPERED`（`details.subcode`） | `internal` | 归口映射至 `INTERNAL_UNEXPECTED_ERROR`（不进 KB `error_codes`） | `fatal` | 渲染后检测到不可变验收规则区（Section 4）字节哈希与 `expected_section4_sha256` 不符；立即中止装配并拒绝交付 `TaskPack` |

> 说明：文档层 `error_codes` 与图谱 `error_code` 节点在描述规则失败或门禁阻断排障经验时，统一引用 `02` 闭集现行错误码（如单步语法拒收用 `GATE_SYNTACTIC_FAILED`、段末门禁失败用 `GATE_FAILED`、快照过期用 `STATE_SNAPSHOT_STALE`），严禁引用未登记的旧名。

### 8.2 与 `01` / `02` / `03` / `05` 接缝对齐核对表（v1 合稿冻结）

| 协作专题 | 对齐项 | 本篇 v1 冻结约定 | 跨专题锁定结果 |
| --- | --- | --- | --- |
| `01_sfl-engine` | 单一事务提交、模型字段、`deps_fingerprint` 与 `stage.refresh` | `04` 仅返回 `SnapshotPayload` 与完整 14 字段 `TaskPack`（`TaskPackStepItem` 含 `title` 与 `StepStatus`）；`SnapshotRef` 含 `stage_id`/`attempt_id`/`task_group_id`/`created_at` 与 `prompts/<stage_id>/<snapshot_id>.md` + `.meta.json` / `knowledge/<snapshot_id>.json`；`PromptAssembler.compute_deps_fingerprint()` 为全系统唯一 6 维入口（`reconcile` 复用） | 已冻结：`stage.refresh`（CLI `ax_qat stage refresh`）负责 `open` attempt 原地刷新；`stage.submit_step` / `job.sync` 跨组自动刷新；`stage_id` 白名单对齐 `01` `SnakeCaseId` |
| `02_interface-spec` | 错误码闭集、`severity`、`KbRef` 锚点与 `kb.search` | `kb_refs[]` 严格使用 `{doc_id, anchor, title, advisory: true}`（`doc_id` 点分格式、`anchor` 无 `#` 小写 `kebab-case`，整篇 `top`）；`severity` 严格 `error\|fatal`；`min_evidence_level` 限定 `Literal["S1", "S2", "S3"]` | 已冻结：新增登记 `KB_REQUIRED_DOC_MISSING`、`KB_CORPUS_LOAD_ERROR`、`KB_CORPUS_INTEGRITY_ERROR`、`KB_UNKNOWN_ERROR_CODE`；统一使用 `GATE_SYNTACTIC_FAILED`、`GATE_FAILED`、`STATE_SNAPSHOT_STALE` |
| `03_qat-stages` | 10 段 `snake_case`、`StageSpec.required_doc_ids` 与逻辑模板 ID | `StageSpec.required_doc_ids` 与 `prompt_template_ref = "tmpl.<stage_id>.v1"`（映射到 `prompt_templates/stages/<stage_id>.yaml`）为只读契约输入 | 已冻结：`StageSpec.required_doc_ids` 已正式写入 `00`/`01` 模型；首批 10 段语料与模板按源码取证产物清单填充 |
| `05_gate-rules` | 规则命名空间、Section 4 只读投影与 `rsv1` 变更传播 | 全篇统一采用 `05` 四大命名空间（`syn.builtin.*` / `syn.adapted.<stage_id>.*` / `sem.builtin.*` / `sem.stage.<stage_id>.*`）；`deps_fingerprint` 直接消费 `05` 唯一内容寻址 `rule_set_version`（`rsv1:<16hex>`）；Gate 与 KB 零输入耦合 | 已冻结：脚本更新、审批锁盘（`validated -> approved`）或吊销均经 `rsv1` 自动触发快照 `stale` 与 `stage.refresh` 引导 |

---

## 未验证项

以下事项属于本详细设计阶段的设计提议或待实证内容，尚未在远端开发主机 `devhost:~/workspace/axera-qat-mcp` 上编码实现与测试验证：

1. **实现与测试尚未落地**：本篇定义的全部 Pydantic v2 模型、双形态语料加载校验器、`KnowledgeIndex` 内存索引、两阶段确定性路由算法（含 `Literal["S1", "S2", "S3"]` 门槛与 `S4` 哨兵隔离）、六段式 Prompt 沙箱渲染器与 `PromptAssembler.compute_deps_fingerprint()` 均为设计提议，尚未建立源码仓库并执行单元测试、fixture 复现校验、性能基准及并发一致性验证。
2. **远端源码级双向集成校验待实现期执行**：虽然五份详设已在 v1 合稿冻结了 `02` 错误码闭集、`05` 四大 `rule_id` 命名空间、`StageSpec.required_doc_ids`、`tmpl.<stage_id>.v1` 与 `stage.refresh` 契约，但跨包导入共享常量、CI 语料完整性门禁与端到端 `stage.next -> STATE_SNAPSHOT_STALE -> stage.refresh` 联调测试尚待远端建仓后执行。
3. **AXERA 首批知识语料内容尚待按源码取证填充**：§3.3 与 §4.4 中的文档与图谱样例仅用于演示 Schema 与结构（虽引用了 `00_axera-qat_repository-survey.md` 已确认的 `QAT.Ultralytics@4c9f2a9` 事实），全量 10 段默认 playbook、完整算子/芯片约束表与 `AXERA_QUANT_SPEC` 规则映射尚未逐仓编写并经实测复核。
4. **上下文预算阈值与排序权重需实测校准**：§3.2/§6.3 中单条知识摘要 800 字符、知识总区 3200 字符、Prompt 总长 12000 字符以及 §5.2 排序权重阶梯为工程经验初值，需结合真实模型（如 YOLO26/11、PP-OCRv6、ResNet50）接入实测后评估 Agent 执行效果并按需调优。
5. **离线 HTML 图表渲染效果待浏览器目检**：本文档三张 Mermaid 图（两张流程图与一张时序图）在通过 `render-html` 生成离线 HTML 后，需在浏览器中人工目检排版与缩放效果。

### 2026-11-30 实施复核

已实测每次进入阶段时封存任务提示和静态知识。原服务退出后重读，任务包内容和哈希一致。封存功能上线前的 attempt 标明重建来源。知识图谱和完整六维自动刷新按计划后置。[设计符合性与实测证据](../../analysis/01_axera-qat-mcp_design-conformance.md)
