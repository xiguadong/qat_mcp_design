# axera-qat-mcp 项目与文档约定

本文件适用于本仓库及其全部子目录，规定工作位置、文档目录、命名与编号、文档路由、内容规范，以及可选的 HTML 阅读版、远端 cache 与远端操作。本地是文档工作区，源码开发在远端主机；文档正文根目录为 `docs/`，文档总路由见 [docs/README.md](docs/README.md)，仓库简介见 [README.md](README.md)。

## 1. 约定文件与分工

| 文件 | 职责 |
| --- | --- |
| `AGENTS.md` | 本文件：规则正本，适用于全部子目录，不逐篇登记文档 |
| `README.md` | 仓库简介与入口链接；不登记单篇文档，不承担路由 |
| `docs/README.md` | 文档总路由：唯一逐篇登记入口，按主题列出文档用途、状态与链接 |
| `docs/design/README.md`、`docs/design/details/README.md`、`docs/process/README.md`、`docs/analysis/README.md` | 主题分路由：登记本目录文档，供就近查阅 |
| `scripts/audit_docs.py` | 编号、路由登记、链接与 HTML 同步检查（只读，有 error 时退出码 1） |

## 2. 工作位置与边界

- 本地目录 `~/orca/projects/axera-qat-mcp` 是 SSH 入口、项目指引入口和文档工作区；本地维护本文件、根 `README.md`、`scripts/` 与 `docs/` 下的设计、模型结构和分析说明。
- 实际开发主机是 SSH 别名 `devhost`，项目根目录为 `~/workspace/axera-qat-mcp`。
- In the remote source repository, maintain the built-in corpus in `assets/knowledge/` and the prompt templates in `assets/prompt_templates/`, both at the project root. Wheels ship this tree under `axera_qat_mcp/assets/`.
- 项目源码通过 SSH 在远端阅读和修改；依赖安装、测试、代码格式化、构建及源码仓库的 Git 操作均在远端项目内完成。不要将远端仓库克隆、同步或复制到本地开发。
- 本地允许创建、编辑和管理文档及其 Git 变更；不保存独立的项目源码、执行脚本、补丁、模型权重、原始运行日志或开发临时文件。文档可包含解释所需的少量代码片段及结果摘要。
- 本地文档修改前检查本地工作区状态；远端写入前检查远端适用的 `AGENTS.md` 及工作区状态，保留用户已有修改，源码仓库建立后检查其 Git 状态及相关目录指引。

## 3. 目录结构

```text
axera-qat-mcp/
├── AGENTS.md
├── README.md
├── scripts/
│   └── audit_docs.py           # 编号与路由检查（只读）
└── docs/
    ├── README.md               # 文档总路由
    ├── design/                 # 需求、方案与设计决策
    │   ├── README.md           # 本主题分路由
    │   ├── 00_axera-qat-mcp_requirements.md
    │   ├── 01_axera-qat-mcp_architecture.md
    │   ├── 01_axera-qat-mcp_architecture.html
    │   ├── assets/
    │   │   └── 01_axera-qat-mcp_architecture/   # ViewSpec、SVG、生成清单
    │   └── details/            # 详细设计总览与各模块专题详设
    │       ├── README.md       # 本子目录分路由
    │       ├── 00_axera-qat-mcp_overview.md
    │       ├── 00_axera-qat-mcp_overview.html
    │       ├── 01_axera-qat-mcp_sfl-engine.md
    │       ├── 01_axera-qat-mcp_sfl-engine.html
    │       ├── 02_axera-qat-mcp_interface-spec.md
    │       ├── 02_axera-qat-mcp_interface-spec.html
    │       ├── 03_axera-qat-mcp_qat-stages.md
    │       ├── 03_axera-qat-mcp_qat-stages.html
    │       ├── 04_axera-qat-mcp_knowledge-prompt.md
    │       ├── 04_axera-qat-mcp_knowledge-prompt.html
    │       ├── 05_axera-qat-mcp_gate-rules.md
    │       ├── 05_axera-qat-mcp_gate-rules.html
    │       └── assets/
    │           └── 00_axera-qat-mcp_overview/   # C4 L3 / Sequence / OPM 资产
    ├── process/                # 项目推进计划、里程碑边界与验收目标
    │   ├── README.md           # 本主题分路由
    │   ├── 00_axera-qat-mcp_plan.md
    │   └── 01_axera-qat-mcp_acceptance.md
    ├── analysis/               # 调研、兼容性、性能与实验分析
    │   ├── README.md           # 本主题分路由
    │   ├── 00_axera-qat_repository-survey.md
    │   ├── 00_axera-qat_repository-survey.html
    │   ├── 01_axera-qat-mcp_design-conformance.md
    │   ├── 01_axera-qat-mcp_design-conformance.html
    │   └── assets/
    │       └── 00_axera-qat_repository-survey/   # ViewSpec、SVG、生成清单
    ├── models/                 # 预留：模型结构、组件、权重与数据流
    └── templates/              # 预留：可复用文档骨架
```

目录树必须与真实树一致；不建空目录凑结构。`models/`、`templates/` 是已有预留位，当前只放 `.gitkeep`，尚无文档，新增文档时再补对应 `README.md` 分路由。

## 4. 主题目录

- `docs/design/`：接口约定、模块交互、需求、实现方案和设计决策。
- `docs/process/`：项目推进计划、MVP 裁剪决策、里程碑边界与阶段验收目标。
- `docs/analysis/`：调研、评审、兼容性 / 性能分析、问题定位、验收记录与状态快照。
- `docs/models/`：模型结构、组件职责、权重、张量形状、数据流和推理流程。
- `docs/templates/`：可复用文档骨架，只放结构，不记录具体模型或实验结论；`00` 留给最常用的骨架。
- 每个已有文档的主题目录必须有 `README.md` 作为分路由，登记文档用途、阅读场景、状态与 Markdown / HTML 链接；新增主题时创建分路由并在 `docs/README.md` 登记。
- 跨主题共用的文档放到主要归属的主题，不设顶层 `shared/`。
- 子目录按职责划分：`design/`、`process/`、`analysis/`、`models/`、`templates/`；图表资源放所属主题的 `assets/<文档名>/`，例如 `docs/analysis/assets/00_axera-qat_repository-survey/`，保存可复现的 ViewSpec / DSL、最终 SVG 与必要的生成清单，图内文本用英文。

## 5. 文档命名与编号

普通文档采用 `NN_topic_subtopic.md`：

- `NN` 为两位十进制编号，从 `00` 开始，超过 `99` 后继续使用 `100`、`101`。编号以文档直接所在的目录为作用域，`docs/design/`、`docs/process/`、`docs/analysis/`、`docs/models/`、`docs/templates/` 各自独立编号，同一目录内不重复。
- 新建文档取该目录已使用的最大编号加一（含已删除的编号），不重排、不回填、不复用；编号一经使用保持稳定。
- `topic` 用主题或组件名，`subtopic` 用内容（如 `plan`、`requirements`、`sfl-notes`）；主题或次主题内部用连字符，不使用空格、额外下划线或斜杠；扩展名统一为 `.md`。
- 不参与编号：`AGENTS.md`、`README.md`、`.gitkeep`、`assets/` 下的资源与 `artifacts/` 下的文件。
- 同一主题与次主题已有文档时优先更新原文，不新建重复文档。

当前占用：`docs/design/` 为 `00`、`01`（原 `03` 于 2026-11-26 重排为 `01`；`02` 已删除，编号不复用），`docs/design/details/` 为 `00`–`05`，`docs/process/` 为 `00`、`01`，`docs/analysis/` 为 `00`、`01`。新增文档从各自目录的 max+1 起排。

## 6. 文档路由

- `docs/README.md` 是文档总路由，也是唯一逐篇登记入口；每个主题的 `README.md` 是分路由；`AGENTS.md` 只说明规则，不登记单篇文档。
- 路由表至少登记：编号、标题、用途或阅读场景、当前状态、Markdown 链接；已有同名 HTML 时在同一条目补 HTML 链接。
- 新增、删除、移动或重命名文档后，在同一次改动中更新对应分路由、总路由与相对链接，不保留失效条目。
- 路由以实际路径为准；文件尚未落盘时不提前登记，落盘后再补链接。
- 引用源码时写远端仓库相对路径、符号名、行号与 commit；远端仓库尚未建立时写"待远端建仓后补充"，不编造路径与提交号。

## 7. 内容规范

- All project design documents must be written in English, including requirements, architecture, detailed specifications, design decisions, headings, tables, examples, and diagrams. Apply this rule when creating or revising a design document, including documents under `docs/design/`.
- Write all source-code comments and docstrings in English, including inline comments, block comments, and comments in tests, examples, scripts, and configuration files. Apply this rule in the local documentation repository and the remote source repository.
- Markdown 是正文来源。过程记录、实验报告等非设计文档可使用中文。解释所需的少量代码片段与 Mermaid / dgraph 图直接写入文档。
- 图内节点、连线、分组标题和注释统一用英文；算子用标准名称（`Add`、`Mul`、`Linear`、`Conv2d`、`LayerNorm`、`RMSNorm`、`RoPE` 等），保留实际模块名与张量名，详细解释写在图外正文。
- 明确区分三类内容：已在源码或实验中确认的事实、设计提议、待验证推断；不确定处标注证据等级与来源。
- 实验记录写明运行环境、commit、实际参数和结果摘要；分析实现时写源文件路径、符号名、行号和代码版本。
- 引用原始数据、日志和脚本时指向远端项目 `cache/` 下的路径，正文只保留结论和摘要。
- 历史结论保留原记录；结论被取代时在原文追加状态说明，不删除原始记录。

## 8. HTML 阅读版

- Markdown 是正文来源；同目录保存同名 `.html` 生成副本，例如 `00_axera-qat_repository-survey.md` 对应 `00_axera-qat_repository-survey.html`。两者共用编号，HTML 不单独占号、不单独维护正文。
- 约定文件（`AGENTS.md`、`README.md`）只维护 Markdown，不生成 HTML。
- HTML 是单文件离线阅读版：内嵌样式、图形与交互代码，双击即读，不依赖在线 CDN；仓库内不保存渲染脚本、库副本或渲染缓存。
- 用本地个人 `model-analysis` 技能的 `scripts/render_html.py`（本机路径 `~/.codex/skills/model-analysis/scripts/render_html.py`）或等价的 `render-html` 技能渲染，默认输出同目录同名 HTML。示例：

  ```sh
  python3 ~/.codex/skills/model-analysis/scripts/render_html.py docs/analysis/00_axera-qat_repository-survey.md
  ```

- 页面记录来源文件名与正文 SHA-256；正文改动后重新渲染，页面 SHA-256 与当前 Markdown 一致，`python3 scripts/audit_docs.py .` 会核对。
- 渲染后核对：章节目录、搜索、折叠、本地 SVG 内嵌与缩放、打印视图；语法失败先修 Markdown 再重渲染，不交付失败占位。
- 引用本地 SVG 用相对路径，例如调研文档中的 `assets/00_axera-qat_repository-survey/diagram.svg`；图更新后同步重新生成 HTML。
- 被替换的旧 HTML 由 Git 历史保留，不另存副本；确需留档时放远端 `cache/stale_html_<YYYYMMDD>/`，确认新版可打开后再删除。

## 9. 远端 cache 与临时文件

- 远端所有写入限定在 `~/workspace/axera-qat-mcp` 内。不要向项目外的绝对路径写入，包括 `/tmp`、`/var/tmp`、`/root` 和用户主目录下的缓存或工具配置。
- 临时脚本、补丁、日志、下载、模型缓存、测试产物和构建临时文件统一放在项目的 `cache/` 下，按用途分子目录，新目录按 `cache/<topic>_<YYYYMMDD>/` 命名，例如 `cache/qat-audit-20261106/`。不要使用默认的 `/tmp` 或未指定目录的 `mktemp`。
- 执行可能产生文件的命令前，先创建项目缓存目录并设置缓存环境变量。例如：

  ```sh
  ssh devhost '
    cd ~/workspace/axera-qat-mcp || exit 1
    mkdir -p cache/tmp cache/xdg cache/pycache
    export TMPDIR="$PWD/cache/tmp"
    export TMP="$TMPDIR" TEMP="$TMPDIR"
    export XDG_CACHE_HOME="$PWD/cache/xdg"
    export PYTHONPYCACHEPREFIX="$PWD/cache/pycache"
    export PIP_CACHE_DIR="$PWD/cache/pip"
    export UV_CACHE_DIR="$PWD/cache/uv"
    export HF_HOME="$PWD/cache/huggingface"
    export TORCH_HOME="$PWD/cache/torch"
    export TRITON_CACHE_DIR="$PWD/cache/triton"
    export CUDA_CACHE_PATH="$PWD/cache/cuda"
    # 在这里执行具体的远端项目命令。
  '
  ```

- 环境变量只对当前 shell 及其子进程生效，每次新的 SSH 命令都需要重新设置。新增工具须检查其缓存、配置及输出路径，不能只依赖 `TMPDIR`。
- 优先使用已确认的项目运行环境；需要新建虚拟环境时放在 `cache/venv/`。不要执行全局安装、`pip install --user` 或修改远端 shell 启动文件。
- `cache/` 不进文档路由，可以作为复现证据链接；可以整体删除，删除前先把结论与关键哈希归档到对应文档。
- 源码仓库建立后，将 `cache/` 纳入该仓库的忽略规则；不要提交其内容。提交前检查远端 Git 状态及暂存内容。

## 10. 远端操作与验证

- 每次远端操作都先显式切换到项目根目录，失败立即停止；不要依赖 SSH 登录后的默认目录。留意 shell 重定向的位置，避免将远端输出保存成本地文件。
- 只读查看示例：`ssh devhost 'cd ~/workspace/axera-qat-mcp || exit 1; git log --oneline -5'`。本机不做源码修改、构建、运行或设备操作。
- 验证命令优先采用项目实际提供的检查入口，小范围修改先执行相关检查；需要模型加载、编译或设备命令时通过 `devhost` 完成。
- 报告实际执行的检查、结果和未验证项；区分静态阅读、模拟测试、设备运行和端到端验证，不将其中一种结果视为其他验证已通过。
- 历史探测（2026-11-06，2026-11-24 复核）发现远端项目目录仅有 `cache/`，当时尚未建仓。2026-11-30 在该目录建立源码仓，`main` 的首个候选提交为 `5abb019de92a`。建仓前已复核项目及上级目录中的指引。
- 远端实现位于 `src/axera_qat_mcp/`，命令入口为 `ax_qat`，依赖与安装说明见远端 `pyproject.toml`、`requirements-m0.txt` 和 `README.md`。在项目根目录执行 `. cache/project-env.sh` 后可运行 `ax_qat doctor`、`ax_qat mcp serve` 和 `python -m pytest -q`。详细检查级别、版本与证据路径见[阶段验收记录](docs/process/01_axera-qat-mcp_acceptance.md)。
- 2026-11-30 已核实 YOLO26n 权重、COCO8 数据与两个 QAT 参考仓的只读路径，见[验收靶子与证据基线](docs/process/01_axera-qat-mcp_acceptance.md#2-验收靶子与证据基线)。模型、数据和设备使用前核实实际路径；已有模型和数据按只读资源使用，缺失时先报告，不自动改为在线下载，缓存和输出放在项目的 `cache/` 下。

## 11. 子代理分发与可见性

本节的"主代理"指与用户对话并直接分发本次任务的根协调代理。受托的 `dsh-tui`、Kimi 等代理自主安排其内部工作，不因本节而承担向内部子代理追加控制要求的义务。

- 主代理直接启动的代理任务，包括 `dsh-tui` 调研和 Kimi 润色，在当前项目的 Orca 可见终端标签页或分屏中运行。
- 使用 `orca terminal create`、`orca terminal split` 等 Orca CLI 管理终端，指定当前项目工作区；终端标题写明任务和实际模型，方便用户查看任务进展。
- 本项目的 QAT 仓库调研交给 `dsh-tui` 的 `axera/deepseek-flash`；论文式润色使用 Kimi 的 `kimi-code/k3`。优先在可见终端启动交互式 `dsh-tui`，核对状态栏中的实际模型后再下发调研。润色按论文格式组织摘要、关键词、引言、方法、分析与讨论、结论和参考文献，保留事实依据与未验证项。
- `dsh-tui` 及其他代理均按各自默认方式自主工作，包括任务拆分、工具使用、子代理分发和内部协作；不自行增加行为限制或改变其预设。
- 代理自行分发的子代理完全由该代理按其默认机制管理。主代理不要求这些内部子代理逐个在 Orca 建立终端，不替它们指定模型、权限、工具配置或工作路径，也不向下追加行为约束。主代理验收直接代理交付的最终产物。
- 分发提示词保持简洁，只说明任务目标、必要背景和产物位置；不塞入自设的禁止项、工具限制、协作限制或冗长的行为控制提示词。不要把本节对主代理直接分发任务的要求，再扩展成约束代理内部子代理的提示词。
- 即使使用无界面 CLI 模式，也要在 Orca 终端中显示任务命令、进展和结果。分发后检查终端实际输出，不能将进程启动视为任务完成。
- 主代理保留终端句柄，持续跟进完成状态和产物；任务完成后保持终端可见，不自动关闭或清理，便于用户复核。
- 交付文档的编辑记录注明实际使用的调研与润色工具、模型及检查范围；主代理负责核对证据、引用、产物路径和未验证项，不把子代理的完成声明直接当作验收结果。
- 主代理及其直接代理交付的项目文件按本文件的本地文档与远端开发约定管理；不向代理自行分发的内部子代理追加路径控制提示词。
- 文档绘图统一使用 `dgraph` MCP。主代理直接分发包含绘图的任务前，检查直接代理是否已安装并接入 `dgraph` MCP；缺少时先安装或配置，并验证工具可调用。代理内部如何安排绘图与协作，由其自行决定。
- 图表保留可复现的 ViewSpec / DSL、最终 SVG 及必要的生成清单，作为文档资产放在 `docs/` 对应主题的 `assets/` 下；图内文本使用英文。工具源码、安装环境及运行缓存仍遵守上述远端边界。
