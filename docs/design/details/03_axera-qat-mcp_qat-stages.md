# axera-qat-mcp AXERA QAT 10 段业务流程详细设计

> 本文档位于 `docs/design/details/`，上承 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md)（共享对象约定 v1 合稿冻结）与 [00_axera-qat_repository-survey.md](../../analysis/00_axera-qat_repository-survey.md)，负责定义 **AXERA QAT 业务域 10 段默认流程规格**：远端缓存源码取证基线、10 个 `snake_case` 阶段规格（8 `core` + 2 `external`）、每段 `subflow` 与 `task_group` 切分、真实产物与大文件引用/哈希绑定（含 `EvidenceRef.binding_id` 两步精确核验与评估口径一致性）、每段挂载的 `syn.*`/`sem.*` 统一规则清单、100% 兼容 `01` Pydantic `extra="forbid"` 模型的完整声明式 YAML `StageSpec` 样例，以及无二义性的失败路由与依赖失效（`stale`）传播矩阵。
>
> **边界声明**：本篇不越界编写通用引擎状态机 / `Registry` 加载器 / `reconcile` 实现（归 `01_axera-qat-mcp_sfl-engine.md`）、MCP/CLI 信封与错误码枚举（归 `02_axera-qat-mcp_interface-spec.md`）、本地双形态知识库检索与 Prompt 装配（归 `04_axera-qat-mcp_knowledge-prompt.md`），以及两级 Gate 规则执行协议 / LLM 生成项目适配检查脚本治理 / `rule_set_version` 防自我放行机制（归 `05_axera-qat-mcp_gate-rules.md`）。
>
> **内容区分约定**：全文严格区分三类内容——**【源码确认】**（经只读 SSH 在远端缓存源码中直接核实的文件路径、符号、行号与提交/哈希）、**【设计提议】**（本详设提出的阶段规格、产物绑定、规则挂载与回退语义）、**【未验证项】**（尚未实测的 Pulsar2 编译、板端评测与跨芯片位宽行为，集中汇总于文末）。

---

## 1. 远端缓存源码核对与事实基线

### 1.1 四仓版本与只读取证清单【源码确认】

落稿前通过只读 SSH 核对了 `devhost:~/workspace/axera-qat-mcp/cache/qat-survey-20261106/repos/` 下全部 4 个缓存仓库（并对照 `cache/qat-survey-20261106/files/` 中的 `QAT.Ultralytics.YOLOv5` 缓存文件以区分两条 YOLOv5 路线），无任何远端写入：

| 仓库 | 远端缓存路径 | 版本标识（commit / 目录树 SHA-256） | 核对关键文件与哈希（无 `.git` 仓） |
| --- | --- | --- | --- |
| `QAT.axera` | `repos/QAT.axera/` | Git `main` @ `4195cbd6f19f2048e2e59c6fd2a903d88d74a47b`（`4195cbd6f19f`，`add AXERA_QUANT_SPEC as a submodule (#48)`） | `utils/ax_quantizer.py`、`utils/ax_quantizer_utils.py`、`utils/quant_utils.py`、`utils/train_utils.py`、`minimum/minimum_demo.py`、`resnet50/train.py`、`resnet50/test.py`、`resnet50/config*.json`、`CONFIG.md`、`pulsar2/config.json`、`pulsar2/README.md`、`pulsar2/convert_onnx_to_4w8f.py` |
| `QAT.Ultralytics` | `repos/QAT.Ultralytics/` | Git `main` @ `4c9f2a9413cfa0f6323d0ddb05cba11347d11aca`（`4c9f2a9413cf`，`Merge pull request #44 from AXERA-TECH/fix/yolov10-sppf`） | `ultralytics/utils/ax_quantizer.py`、`ultralytics/utils/qat_utils.py`、`config-qat/*.json`（17 份）、`axera-npu/quantizer_configuration.md`、`axera-npu/qat_deployment.md`、`axera-npu/config_*.json`、`axera-npu/run_yolo_detect.py`、`MODEL_CHANGES.md`、`train_qat.py`、`export.py`、`.codex/skills/yolo26-qat-delivery/scripts/validate_onnx.py`、`.codex/skills/axera-quantonnx-config/scripts/generate_axera_config.py` |
| `AXERA_QUANT_SPEC` | `repos/AXERA_QUANT_SPEC/` | 无 `.git`；归档提交 `d84e6ca5ffa9bb77623bc541fc74245024d93ad9`；567 文件目录树聚合 SHA-256：`6cdb80af42a785d2e491dd8c78c91c61b51ed856d120c25a836cf6b30e0cd634` | `src/verify_qat_onnx.py`（`1665280dc15d2e04c9f65745408d4c47b88c4f793a1dc7ec502190898276474a`）、`src/pipeline.py`（`8200d2fcc08eb6a7f2dbf75ffa4c74ef27f689f8b7298ee7b85e383823c61f18`）、`src/scope.py`（`0f185e5a488254e50ef96eb9624bd03e498366f4b32bb2a65ec2d4ade8b53533`）、`src/qdq.py`（`63634f5ebe6587c1fc45e6b63fc7348e09dc0d2353d44fb9aa3bc6d2783f9585`）、`src/patterns.py`（`f7c3fbe05d603d64bb52142131f6f179a1c4f54450b9d2c1e4b088a4414fd28f`）、`src/passive.py`（`97f116a5c710a0c3dd45ff55466be16792e6764f52889b124b3bc7cf1fc6ca0a`）、`src/report.py`（`64aab198f0502e5ed7fbca90548a13a023e81fde0d057c4be9b37e53416c5bc3`）、`ax_quant_rules/ax_quant_spec.md`（`64bd48fd051274b17ffb4781942bce802eb3510c2d1b5790464fcf2ab6474ed7`） |
| `yolov5-qat` | `repos/yolov5-qat/` | 无 `.git`；归档分支 `axera-yolov5-qat` @ `911fb6d11d67`；151 文件目录树聚合 SHA-256：`f4eca7bd369653fbd881061839d98869bd370e8ce82a934aa74f8144a1b3f780` | `README_QAT.md`（`5b163ba17def4dcf8f2663c51ecca8041344da5b4a47a36fa774aab14b62c2e4`）、`export_qat.py`（`17be1650b5cb4a358508b11190fee7b52445e7ea4d77bb9a1439f62a39a7988f`）、`models/yolov5s_qat.yaml`（`ea54fe68ad71806103bad16e8b916d01119cf2a6ecba0dbbcc9968691347199e`）、`train.py`（`4f92b3fefe70dfad8af443570925f5a4edf342e432aa485808be685dfa03755c`）、`val.py`（`7f830257189f2ecc00c15b0987389d6a572afb2982ce4b869c069aaa57fee8df`） |

> 目录树聚合哈希口径：`(cd <repo> && find . -type f | LC_ALL=C sort | xargs sha256sum | sha256sum)`。另查阅 `files/QAT.Ultralytics.YOLOv5__README.md` 与 `files/QAT.Ultralytics.YOLOv5__compile__config.json` 以对照 PT2E 版 YOLOv5 的板端评测与编译配置。

### 1.2 四仓源码核实的关键工程事实【源码确认】

1. **`QAT.axera@4195cbd6f19f`（PT2E 通用参考实现）**：
   - **位宽映射与配置解析**：`utils/ax_quantizer.py` 定义 `tmp_dtype_map`（L53–60：`U4→torch.uint8`、`S4→torch.int8`、`U8→torch.uint8`、`S8→torch.int8`、`U16→torch.uint16`、`S16→torch.int16`），`get_config`（L236–261）支持 `"dtype": "FP32"` 返回空 `QuantConf()` 跳过量化，但未解耦输出位宽（L259 固定 `output_dtype=input_dtype`）。`load_config`（L283–299）读取顶层 `global_config` 与 `regional_configs[]`。
   - **PTQ / QAT 双模式量化器**：`get_quantization_config`（L85–232）在 `is_qat=True` 时使用 `FusedMovingAvgObsFakeQuantize`（激活 `MovingAverageMinMaxObserver`、Conv 权重 `MovingAveragePerChannelMinMaxObserver`、`ch_axis=0`，ConvTranspose 权重 `FakeQuantize` + `ch_axis=1` L177–209）；在 `is_qat=False` 时切换为 `HistogramObserver` + `PerChannelMinMaxObserver`，且 `bias_quantization_spec = None`（L212，由 `annotate_bias` 延迟推导）。
   - **隐式默认区域与算子覆盖缺口**：`AXQuantizer`（L323–463）的 `OPS` 包含 19 个算子键（L354–374：`add`、`avgpool2d`、`concat`、`conv`、`convtranspose`、`layernorm`、`leakyrelu`、`linear`、`matmul`、`mul`、`gelu`、`glu`、`gridsample`、`groupnorm`、`sigmoid`、`silu`、`softmax`、`sub`、`split`）；`__init__`（L376–387）先调用 `init_regional`（L392–424）**硬编码注入** `matmul` 与 `gridsample` 为对称 `S16`（`[-32767, 32767]`），再追加用户 `regional_configs`；`annotate`（L441–460）遇到不在 `self.OPS` 的 `module_type` 时静默 `continue`（L453–454）。核对 `utils/ax_quantizer_utils.py` 发现 `@register_annotator` 注册了 `gru_io_only`（L698）、`sdpa`（L1356）、`mha`（L1405），但三者均未列入 `AXQuantizer.OPS`，说明直接依赖注册表而不核对 `OPS` 列表会导致静默漏标。
   - **PT2E 端到端链与 PTQ→QAT 热启动**：`minimum/minimum_demo.py`（L60–88）与 `resnet50/train.py`（L40–104）执行固定序列：`torch.export.export_for_training(...).module()` → `prepare_qat_pt2e` →（可选 `is_qat=False` 校准 100 batch + `utils/quant_utils.py` `load_ptq_calibration_to_qat` L101–124，该函数断言 PTQ/QAT 图节点数与 `activation_post_process` 名称逐一相等并兼容 `HistogramObserver._non_linear_param_search()`）→ 训练并保存 `state_dict`（`checkpoint_%s.pth` / `last_checkpoint.pth`）→ `convert_pt2e` → `utils/train_utils.py` `dynamo_export`（L262–266：`torch.onnx.export(..., dynamo=True, opset_version=21)` + `onnx_program.optimize()`）→ `simplify_and_fix_4bit_dtype`（`utils/quant_utils.py` L12–98：先解析 `pkg.torch.onnx.fx_node` 识别 `0..15`/`-7..7` 4bit 张量，再用 `onnx_graphsurgeon` `fold_constants` + `pack_bytes_to_4bit` 改写 `INT4`/`UINT4`，再 `onnxslim.slim` 并重刷 `value_info`）。`resnet50/test.py`（L38–52）加载 `last_checkpoint.pth` 后同时运行 `evaluate(quantized_model, ...)` 与 `evaluate_np(ort_sess, ...)` 做同集对照。
   - **配置节点名约束与编译入口**：`CONFIG.md`（L617–628）写明 `regional_configs[].module_names` 取自 FX 图每行首元素 `%node.name`，且“量化配置实际上是以 pattern 为单位，而不是算子”。`pulsar2/config.json`（L1–18）设定 `model_type: "QuantONNX"`、`calibration_dataset: "/path/to/dataset"`、`conv_bias_data_type: "FP32"`、`compiler.check: 2`；`pulsar2/README.md`（L7–45）声明 `pulsar2 >= 3.4`（实测记录 `3.4 / 3dfd5692`）输出 `compiled.axmodel`，4w8f 需经 `onnxslim` + `pulsar2/convert_onnx_to_4w8f.py`（`AxOnnxExporter` L58–100）打包真 `INT4` 后配合 `--target_hardware AX620E` 编译。

2. **`QAT.Ultralytics@4c9f2a9413cf`（工程化任务交付参考）**：
   - **配置 Schema 扩展**：`ultralytics/utils/ax_quantizer.py` 在 `QuantConf`（L71–79）新增 `output_is_symmetric`、`act_observer`（支持 `moving_avg`/`minmax`/`histogram`，L89–114）、`output_act_observer`、`weight_observer`、`share_qparam`；`get_config(..., inherit_output_from_input)`（L279–322）使 `global_config` 缺省 `output` 时向后兼容继承 `input`，而 `regional_configs` 缺省 `output` 时仅覆盖输入、显式给出 `output` 时才强制覆盖输出（`axera-npu/quantizer_configuration.md` L18–100）；`AXQuantizer.OPS`（L419–436）为 16 个算子键（较 `QAT.axera` 移除了 `leakyrelu`/`sigmoid`/`sub`），`init_regional`（L448+）仍默认注入 `matmul`/`gridsample` S16。`ultralytics/utils/qat_utils.py` `prepare_pt2e_qat_model`（L51–90）以 `Dim.AUTO` 导出动态 batch/H/W 图并调用 `allow_exported_model_train_eval`。
   - **为量化改造网络结构**：`MODEL_CHANGES.md`（L12–97）记录两类典型结构改造——① `Detect.forward_head(concat_flag=False)` 取消训练/导出期三尺度 `torch.cat`，消除 4.9× 跨尺度 scale 冲突；② `SPPF.forward` 将生成器表达式改为显式 `for` 循环以兼容 `torch.export.export_for_training`。
   - **训练、导出与 ONNX 图后处理**：`train_qat.py`（L12–65）仅对 YOLO26n 内置 `accuracy`/`throughput` 两个 profile，其他模型强制要求 `--quant-config`；`export.py` 锁定 `REQUIRED_ONNX_OPSET = 21`（L72，注释指出 int16 Q/DQ 在 opset 18 下会被 ORT 拒载），按任务使用独立输出封装器（`DetectOne2OneWrapper` L136、`DetectOne2ManyWrapper` L158、`SegmentOne2OneWrapper` L180、`OBBWrapper` L201、`PoseWrapper` L215、`ClassifyWrapper` L229），在 `export_onnx`（L865–908）中连续运行 `onnxslim.slim`、`ensure_main_opset`、`remove_invalid_graph_outputs`、`_merge_near_equal_requant`（L687）、`_fix_qdq_qdq_mismatch`（L445）、`_split_shared_mul_dequant`（L635）、`_merge_adjacent_dq_q`（L513）及 `--fix-split-reshape-quant` 对应的 `_align_split_reshape_quantization`（L756），生成 `*_slim.onnx` 并运行 `onnx.checker.check_model`。
   - **项目适配 ONNX 验收、Pulsar2 生成与板端评测**：
     - `.codex/skills/yolo26-qat-delivery/scripts/validate_onnx.py`（L19–125）检查 `onnx.checker`、`--ort` 加载、`BatchNormalization == 0`、`requant Identity == 0`、Attention `MatMul` 输入/输出域（`S8x2/U8x2`）与 `Split → Reshape` 量化参数对齐；
     - `.codex/skills/axera-quantonnx-config/scripts/generate_axera_config.py`（L24–237）直接遍历当前 `*_slim.onnx` 发现 Attention 子图并写出 `layer_configs`（L212–217），明确禁止复制历史节点名（`axera-npu/qat_deployment.md` L77、L214），`calibration_dataset: "/path/to/dataset"` 仅为 Pulsar2 必填占位（L65），同时开启 `precision_analysis: true` / `PerLayer` / `NPUBackend` 与 `compiler.check: 2`；
     - `axera-npu/run_yolo_detect.py`（`create_inference_session` L26–51、`parse_args` L476–506）以同一份无 PyTorch 依赖的后处理同时支持 `--runtime onnxruntime` 与 `--runtime axengine`，实现 QuantONNX 与 AXModel 同集同阈值对齐；`qat_deployment.md`（L18–28、L199–219）强调输出契约隔离、固定 `ax_run_model -w 10 -r 100` 测速，并列出了 5 类典型部署故障归因。

3. **`AXERA_QUANT_SPEC@d84e6ca`（合规校验器事实）**：
   - **CLI 参数与退出码语义**：`src/verify_qat_onnx.py` `parse_arguments`（L18–35）提供 `-m/--model`（必填）与 `-c/--check-value`（可选开关，默认关闭）；`main`（L38–61）在模型不存在或 `onnx.load` 子进程失败时返回退出码 **`2`**，在完成检查后根据 `report.py` `print_report`（L87–88：`compliant = counts["error"] == 0`）返回 **`0`（合规）** 或 **`1`（存在 `error`）**。**关键事实：`warn` 与 `info` 不改变退出码 `0`**，若仅看退出码会漏掉数值告警。
   - **六步检查流水线**：`src/pipeline.py` `run_all_checks`（L17–26）按规范章节顺序执行：`check_model_scope`（`scope.py` L13–87）→ `check_qdq`（`qdq.py` L79–267）→ `check_quant_roles`（`qdq.py` L305–470）→ `mark_patterns`（`patterns.py` L106–223）→ `check_operator_rules`（`operator_rules.py` L16）→ `check_passive_subgraphs`（`passive.py` L13–181）。
   - **硬错误（`error`）与 `-c` 数值告警（`warn`）边界**：
     - `error` 覆盖：无归属 QDQ 边（`2.1`）、`onnx.checker` 失败 / 出现 `Constant` 节点 / `-c` 下中间张量缺完整 `value_info`（`2.2`）、非标准域或未覆盖算子（`2.3`）、不支持算子 `AffineGrid`/`GRU`/`LSTM`（`5.17`，`src/ops/categories.py` L44）、FP32 正有限 scale 与显式 `zero_point`（`3.1`）、不支持 ZP 存储类型（`3.2`）、per-channel 缺 `axis` 或权重轴错位（`3.3`）、配对 Q/DQ 结构不一致（`3.4`）、连续不同 QDQ 缺 `requantize Identity`（`3.5`）、量化角色违规（`4`：激活须 per-tensor `U4/U8/S8/U16/S16` 且 `U4` 限 Conv/ConvTranspose/Gemm 且通道偶数，权重须 per-channel `S4/S8` 且 `S4` 输出通道偶数，量化 bias 须 per-channel `S32`）、算子/被动传递子图/Pattern 边界缺 QDQ 或 BN 参数非 FP32 initializer（`5`/`5.1`/`5.10`/`6`/`6.1`/`6.4`）。
     - `warn`（开启 `-c` 时激活）：`3.2` ZP 超存储范围（`verifier.py` L297–314）、`3.4` 配对 Q/DQ scale/ZP 数值不一致（`qdq.py` L232–251）、`4` `bias_scale` 偏离 `input_scale * weight_scale`（`qdq.py` L438–470）、`5.11` `Split` 输出与同类型输入或同类型兄弟输出 QDQ scale/ZP 不一致（`passive.py` L88–181）。

4. **`yolov5-qat@911fb6d`（历史 Eager Mode 原型对照）**：
   - 与 `QAT.axera` / `QAT.Ultralytics` 的核心差异：`yolov5-qat` 走 PyTorch **Eager Mode**（`train.py` L229–243：`QConfig` + `FakeQuantize` + `model.simple(quantizer)` + `torch.quantization.prepare_qat(model, inplace=True)`），仅支持固定 `w8a8`（`quint8` `[0,255]` + `qint8` `[-128,127]`），通过在 `models/yolo.py`（`Detect.dequant0..2` L95–110、`simple()` L365–384）和 `models/common.py`（`QuantStub` L83–263）以及 `models/yolov5s_qat.yaml`（`ConvR`/`ConcatX` L30–46）硬编码插桩表达量化策略；训练在 `epoch == 0` 末即冻结 observer 与 BN 统计量（`train.py` L463–469），保存 `state_dict` 后由 `train.py` 直接调用 `export_qat.run(model=model, include=['onnx'], device='cpu')`（L565–567），采用传统 `torch.onnx.export(..., opset_version=16)`（`export_qat.py` L353–363）加 `onnxsim` 导出。
   - **无编译与板端评测脚本**：核实 `yolov5-qat` 目录树中**不存在** Pulsar2 编译配置或板端评测脚本；作为对照，现行 PT2E 仓 `QAT.Ultralytics.YOLOv5@1132ccc`（见 `files/QAT.Ultralytics.YOLOv5__README.md` 与 `files/QAT.Ultralytics.YOLOv5__compile__config.json`）提供了 `model_type: "QuantONNX"` 编译配置与板端脚本 `compile/val_on_board.py`（固定 `--conf 0.001 --iou 0.6 --num_class 80`）。

### 1.3 源码事实向 10 段流程设计的映射依据【设计提议】

上述源码核对直接决定了本流程的 6 项核心设计约束：

1. **以 PT2E 为默认主线，S1 显式甄别历史 Eager Mode**：`S1 quantizability_audit` 必须先做 `export_for_training` 探测，对 `yolov5-qat` 类 Eager Mode 仓显式标记不适用默认 PT2E 规格（提示改用 `stage_kind: custom` 或先迁移 PT2E）。
2. **`S1` 必先锁定 FX 节点表与算子覆写清单，`S2` 才可写 `regional_configs`**：`QAT.axera` `CONFIG.md` L617–628 与 `AXQuantizer.OPS` 静默 `continue`（L453–454）要求 `S1` 导出确定性 `%node.name` 索引，并显式核对 `init_regional`（`matmul`/`gridsample` 默认 S16）与 `AXQuantizer.OPS` 覆盖范围。
3. **`S3` 强制校验校准集与评估集双层隔离**：吸取调研中 `QAT.PaddleOCR` 暴露的“校准集取自验证集前 512 张导致结论不可发布”教训，`S3` 采用语法与语义双层互补校验——语法层由 `syn.builtin.calib_eval_disjoint` 确定性核验样本清单交集为 0，语义层由 `sem.builtin.eval_protocol_consistency` 复核校准分布代表性与评估口径一致性。
4. **`S4` 与 `S5` 强制锁定 `quant_config` 与 checkpoint 血缘，且导出强制 `opset >= 21`**：防止 `QAT.Ultralytics` `qat_deployment.md` L214–216 记录的 profile 错配导致的额外 requant 与 int16 在低 opset 下 ORT 拒载。
5. **`S6` 必须开启 `AXERA_QUANT_SPEC -c/--check-value` 且区分 `error` 与 `warn`**：`syn.builtin.axera_quant_spec_verify` 校验 `error == 0` 作为硬语法门槛；因 `warn` 不使工具返回非零退出码，`S6` 叠加语义规则 `sem.builtin.qdq_warning_disposition`（`confirmation_policy: human_on_warning`——零告警自动通过，有告警时强制经人工 `stage.confirm` 处置，禁止静默放过 `Split`/`bias_scale`/`zero_point` 告警）。
6. **`S7` 节点名必须从当前 `S5` ONNX 现算并绑定哈希，`S8`/`S9` 显式设为 `external` 且闭合 `external_intake` 路径**：防止历史 `layer_configs` 节点名漂移；无本地 Pulsar2 或开发板时可将运行封顶于 `completed + core_delivered`（或标 `StageState.EXTERNAL_PENDING`），待外部产物或本地工具就绪后随时经 `stage.enter(..., execution_mode="external_intake" | "local")` 补跑 `S8`/`S9`，经同口径 `eval_binding_id` 与两步精确 `.axmodel` 绑定实测通过后才可升为 `e2e_verified`。

---

## 2. 默认 10 段流程拓扑与共享约束【设计提议】

### 2.1 10 个 `snake_case` 阶段规格总览

系统内 `stage_id`、目录名与接口参数一律采用 `snake_case`，`S0`–`S9` 仅作项目专有术语简写（`StageSpec.alias`）。默认规格包（`spec_version: "1.0.0"`）包含 **8 个 `core` 阶段 + 2 个 `external` 阶段**，默认采用“一段一出口 gate”（`checkpoints[0].checkpoint_id == stage_id`）。

```mermaid
flowchart LR
    subgraph Core["Core Stages (delivery cap: core_delivered)"]
        S0["S0: float_baseline"]
        S1["S1: quantizability_audit"]
        S2["S2: quant_config_design"]
        S3["S3: ptq_baseline"]
        S4["S4: qat_training"]
        S5["S5: quant_onnx_export"]
        S6["S6: qdq_compliance"]
        S7["S7: compile_config"]
        S0 --> S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7
    end

    subgraph External["External Stages (local job or external_intake, target: e2e_verified)"]
        S8["S8: pulsar2_compile"]
        S9["S9: board_eval"]
        S8 --> S9
    end

    S7 --> S8
    S3 -.->|"rollback: widen bitwidth"| S2
    S4 -.->|"rollback: config or arch"| S2
    S5 -.->|"rollback: ckpt mismatch"| S4
    S6 -.->|"rollback: QDQ fix"| S5
    S6 -.->|"rollback: config fix"| S2
    S7 -.->|"rollback: stale ONNX"| S5
    S8 -.->|"rollback: node override"| S7
    S9 -.->|"rollback: board drop"| S2
```

| 简写 (`alias`) | `stage_id` | `stage_kind` | 阶段定位与出口 `checkpoint_id` | Agent 侧核心重活（`Target Repo & Local Env`） | MCP 内置 `op` / 异步 `job` | 关键产物（摘要） |
| --- | --- | --- | --- | --- | --- | --- |
| `S0` | `float_baseline` | `core` | 浮点模型基线与评估口径锁定 | 冻结数据集切片、预处理/后处理契约并运行浮点评估 | `op`: 核验 git/权重哈希并签发 `eval_binding_id` | `float_eval_protocol.json`、`float_metrics.json`、`baseline_binding.json`、`float_checkpoint.ref.json` |
| `S1` | `quantizability_audit` | `core` | 算子可量化性审计与必要图改写 | 探测 `export_for_training`、分析阻断算子并按需改写模型与核验浮点等价 | `op`: 审计算子覆盖率与不支持算子、封存 FX 节点索引 | `fx_graph_dump.txt`、`fx_node_index.json`、`op_audit_report.json`、`model_rewrite_record.json` |
| `S2` | `quant_config_design` | `core` | 全局与分区域（regional）量化配置设计 | 结合 `fx_node_index` 编写两层量化 JSON 并执行 `prepare_qat_pt2e` 干跑 | `op`: Schema/位宽/节点名存在性/`init_regional` 冲突检查 | `quant_config.json`、`regional_plan.json`、`prepare_dryrun_summary.json`、`config_binding.json` |
| `S3` | `ptq_baseline` | `core` | PTQ 基线校准与量化损失评估 | 切分无泄漏校准集、分析 FP32→PTQ 掉点并提出进 QAT/调配置建议 | `job`: PTQ 校准与 `convert_pt2e` 评估；`op`: 隔离性与绑定校验 | `calib_manifest.json`、`ptq_metrics.json`、`ptq_attribution.json`、`ptq_calib_state.ref.json` |
| `S4` | `qat_training` | `core` | QAT 训练编排与最优 checkpoint 选型 | 编写训练计划、对候选 checkpoint 做 `convert_pt2e` 实测并选型 | `job`: 脱离会话 QAT 训练；`op`: 曲线无 NaN、权重哈希与绑定核验 | `qat_train_plan.json`、`qat_train_summary.json`、`qat_checkpoint_selection.json`、`qat_best_ckpt.ref.json` |
| `S5` | `quant_onnx_export` | `core` | PT2E 转换与 QuantONNX 导出及数值对齐 | 锁定导出 wrapper/后处理参数、核对 `convert_pt2e` vs ORT 数值与指标对齐 | `job`: 导出+图修复+ORT 评估；`op`: `onnx.checker`、opset/QDQ/BN/两步哈希绑定核验 | `export_manifest.json`、`quant_onnx_raw.ref.json`、`quant_onnx_slim.ref.json`、`onnx_inspect_report.json`、`ort_parity_report.json` |
| `S6` | `qdq_compliance` | `core` | QDQ 规范合规检查与告警处置 | 归因全部 `error`，或对全部 `-c` `warn` 逐项给出处置依据 | `op`: 调用 `AXERA_QUANT_SPEC` (`-c`) 解析结构/数值结果 | `qdq_spec_report.json`、`qdq_spec_raw.log`、`qdq_warning_triage.json` |
| `S7` | `compile_config` | `core` | Pulsar2 编译配置生成与节点名核对 | 基于当前 `quant_onnx_slim` 生成 Pulsar2 JSON 并对齐预处理与硬件参数 | `op`: `model_type=QuantONNX`、`layer_names` 存在性与两步输入绑定核验 | `pulsar2_config.json`、`compile_node_audit.json`、`compile_binding.json` |
| `S8` | `pulsar2_compile` | `external` | Pulsar2 工具链编译（生成 `.axmodel`） | 解析编译日志/requant/PerLayer 报告，或在 `external_intake` 下登记外部产物 | `op`: 工具链探测与 `.axmodel`/版本/两步绑定核验；`job`: `pulsar2 build`（`skip_on_external_intake: true`） | `pulsar2_build_manifest.json`、`compiled_axmodel.ref.json`、`pulsar2_build_log.ref.json`、`per_layer_sim_report.json` |
| `S9` | `board_eval` | `external` | 板端精度与时延实测验收 | 组织板端同口径评估与 `ax_run_model` 测速，或在 `external_intake` 下登记离线板测证据并汇总总表 | `op`: 板端环境探测与 `.axmodel`/口径/时延两步核验；`job`: 板端评测作业（`skip_on_external_intake: true`） | `board_env_manifest.json`、`board_accuracy_report.json`、`board_latency_report.json`、`board_predictions.ref.json`、`e2e_acceptance_summary.json` |

> **External 阶段交付封顶与后补升格语义**：当本机无 `pulsar2` 或目标开发板且暂无外部产物时，探活步骤将该 `external` 阶段标记为 `StageState.EXTERNAL_PENDING`；`S0`–`S7` 全部通过后调用方可执行 `stage.update(action="finalize_core")` 合法封顶为 `SFLContext.run_state = completed` + `SFLContext.delivery = core_delivered`。此后任意时刻，一旦本机工具就绪或外部主机/板卡已产出现成产物，调用方均可直接对 `S8`/`S9` 发起 `stage.enter(stage_id, execution_mode="local" | "external_intake")` 重新激活外部段并补跑验收，待 `S9` 通过且经人工 `stage.confirm` 后将 `delivery` 升格为 `e2e_verified`；未完成 `S9` 前绝不声明 `e2e_verified`。

### 2.2 `subflow` 执行模式、步骤依赖与 `external_intake` 闭环约定

严格对齐 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md) §3.1 与 §5.1，`StepSpec.exec_mode` 仅取三值，且每步必填 `title`、`step_id`、`exec_mode`、`inputs[]`、`outputs[]`、`depends_on[]` 与 `skip_on_external_intake`：

- **`agent`**（`handler_id: null`）：在 `Target Repo & Local Env` 中由 AI Agent 执行（含源码阅读、配置编写、模型改写、指标归因、外部产物采集，Agent 可自主内部拆分子任务）。**同享同一量化配置或评估口径的连续 `agent` 步骤聚合进同一个 `task_group_id`**（通常 1–2 步），避免拆开下发导致口径漂移；但验收与 `stage.submit_step` 始终落到单个 `step_id`。
- **`op`**（`handler_id: "axq.op.<name>"`）：MCP 进程内短耗时、确定性机器操作（哈希复算、Schema/节点名校验、`onnx.checker`、调用 `AXERA_QUANT_SPEC` CLI 等），天然作为 `task_group` 的断开点，由写动作（`stage.enter` / `stage.submit_step` / `job.sync`）连续驱动至下一阻塞点。
- **`job`**（`handler_id: "axq.job.<name>"`）：脱离会话的长耗时异步作业（PTQ 校准、QAT 训练、QuantONNX 导出+ORT 全量评测、Pulsar2 编译、板端评测），通过持久化 `job_handle` 跨会话轮询（`job.status`）并在终态显式入账（`job.sync`）。
- **步骤依赖边（`depends_on[]`）显式声明与自动推导**：`StageSpec.subflows[]` 必须显式写出关键步骤依赖边（例如 `S5` 中导出作业、ONNX 检查与 ORT 对齐均显式依赖 `s5_prepare_export_spec`），同时加载器会按 `inputs[]`/`outputs[]` 自动补全隐式生产者→消费者边并校验 DAG 无环（对齐总览 §5.2），确保段内单步重提（`replace_accepted=true`）沿依赖图精确失效全部受影响下游步骤。
- **`external_intake` 离线编译/板端入账闭环（适用于 `external_intake_supported: true` 的 `S8`/`S9`）**：
  1. **入口显式选定并持久化**：调用方在进入 `S8` 或 `S9` 时通过 `stage.enter(stage_id, execution_mode="external_intake")` 显式选定外部导入模式（默认为 `"local"`），引擎将该值持久化至 `Attempt.execution_mode`；
  2. **自动跳过本地 `job` 并解锁 Agent 登记步**：在 `Attempt.execution_mode == "external_intake"` 下，前导探测 `op` 记录外部导入声明而不因本机缺少工具报错；引擎自动将所有标记 `skip_on_external_intake: true` 的本地 `job` 步置为 `StepStatus = skipped_external`（直接满足其下游 `depends_on` 依赖边，无须创建 `job_handle` 或调用 `job.sync`），随即解锁 Agent 产物登记步；
  3. **统一核验接回 `stage.check`**：Agent 经 `stage.submit_step` 登记外部生成的 `.axmodel`/编译日志或板端精度/时延/预测产物后，引擎照常驱动后续确定性 `op` 核验步与同一套 `stage.check` 两步绑定规则（且在语义规则侧强制要求人工 `stage.confirm` 确认外部产物来源与环境一致性）；
  4. **无本地工具且暂无外部产物时的挂起与续跑**：若调用方以默认 `execution_mode="local"` 进入 `S8`/`S9`，前导探测 `op` 发现本机缺少 `pulsar2 >= 3.4` 或板端执行通道不可达时，**不启动本地 `job`**，而是将阶段置为 `StageState.EXTERNAL_PENDING`；此时 run 可合法封顶为 `completed + core_delivered`，后续随时经 `stage.enter(stage_id, execution_mode="external_intake")`（或工具就绪后 `execution_mode="local"`）补跑 `S8`/`S9` 升至 `e2e_verified`。

### 2.3 真实产物、大文件引用与 `binding_id` 两步精确绑定规则

全部产物声明在 `StageSpec.artifacts[]` 中，落盘为 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md) §5.1 冻结的 `EvidenceRef`（`evidence_id`, `stage_id`, `attempt_id`, `path`, `sha256`, `bytes`, `kind`, `storage_mode`, `produced_by`, `binding_id?`, `freshness`）：

1. **双存储模式、阈值与状态域边界**：
   - **`storage_mode: inline`**：结构化元信息、配置文件、清单、摘要报告与校验报告（建议单文件 `<= 1 MiB`），直接存放于 `.axq/runs/<run_id>/stages/<stage_id>/aNN/artifacts/<filename>`，入账时计算完整 SHA-256。
   - **`storage_mode: external_ref`**：大体积二进制或日志产物（默认 `> 1 MiB`，固定包含 `.pt`/`.pth` 权重、`.onnx`/`*_slim.onnx`、`.axmodel`、完整训练/编译日志、全量预测 JSON）。`.axq/.../aNN/artifacts/` 仅保存轻量指针文件 `<evidence_id>.ref.json`，记录原始外部路径（优先相对工作区路径，跨仓只读资源记规范绝对路径）、`sha256`、`bytes`、`mtime_ns`、`produced_by` 与对应 `binding_id`。`stage.check` 与 `run.reconcile` 执行时必须复算目标文件 SHA-256：文件缺失时将 `EvidenceRef.freshness` 标为 `missing`；若磁盘内容漂移致 SHA-256 失配，则将 `EvidenceRef.freshness` 标为 `stale`、同时将 `SFLContext.integrity` 置为 `dirty` 并阻断 `pass`（`EvidenceRef.freshness` 严格取值 `staged | verified | stale | missing`，`dirty` 仅属于 `SFLContext.integrity`）。
2. **四级 `binding_id` 链式绑定与两步精确核验规则**：
   为杜绝源码核对中暴露的三大高频事故（评估口径漂移、checkpoint 与 `quant_config` 错配、Pulsar2 配置引用历史 ONNX 节点名），流程维护一条确定性哈希链。所有 `binding_id` 均以标准规范化 JSON（RFC 8785 键序、`separators=(",", ":")`）经 SHA-256 计算并同步写入绑定清单与对应产物的 **`EvidenceRef.binding_id`** 字段：

| 绑定标识 | 首次签发阶段 | 哈希输入元组（Canonical Tuple） | 强制复核的下游阶段 | 防止的真实故障（源码依据） |
| --- | --- | --- | --- | --- |
| `eval_binding_id` | `S0` | `(dataset_split_sha256, input_shape, preprocess_spec_sha256, postprocess_contract_sha256, eval_script_sha256, primary_metric_key)` | `S1`（改写等价时）、`S3`、`S4`、`S5`、`S9` | 防止 `QAT.PaddleOCR` 校准/验证混用或 letterbox vs 动态尺寸误算量化掉点；防止 `QAT.Ultralytics` 检测/分割/OBB 输出契约混用 |
| `model_binding_id` | `S0`（`S1` 若改写源码则更新） | `(repo_head_sha, model_def_sha256, float_weight_sha256, eval_binding_id)` | `S2`、`S3`、`S4`、`S5` | 防止改写模型结构后沿用旧 FX 节点名或旧浮点基线结论 |
| `config_binding_id` | `S2` | `(model_binding_id, quant_config_sha256, target_hardware, quantizer_backend_id)` | `S3`、`S4`、`S5`、`S6`、`S7` | 防止 `QAT.Ultralytics` `qat_deployment.md` L216 的“checkpoint 与配置 profile 不一致导致额外 requant” |
| `artifact_binding_id` | `S5`（`S7`/`S8` 逐级延伸） | `S5`: `(config_binding_id, qat_ckpt_sha256, quant_onnx_slim_sha256, opset_version)`<br>`S7`: `(s5_artifact_binding_id, pulsar2_config_sha256)`<br>`S8`: `(s7_artifact_binding_id, compiled_axmodel_sha256, pulsar2_version)` | `S6`、`S7`、`S8`、`S9` | 防止 `QAT.Ultralytics` `qat_deployment.md` L48–49、L214 的“历史 `layer_configs` 节点名找不到”或“编译与上板模型错位” |

   > **两步精确绑定核验不变式（适用于 `syn.builtin.artifact_binding_match`）**：由于复合 `binding_id` 是规范化元组的 SHA-256 而非单文件 SHA-256，**严禁将物理文件 SHA-256 直接与复合 `binding_id` 做相等比较**（否则构成恒假谓词）。任何下游绑定核验必须严格分两步执行：① **物理文件摘要核验**：实时复算目标物理文件（如 `quant_onnx_slim` 或板端实测 `.axmodel`）的 SHA-256，精确匹配上游清单与 `EvidenceRef.sha256` 登记的 `quant_onnx_slim_sha256` / `compiled_axmodel_sha256`；② **复合绑定重算核验**：使用上游冻结元数据与第 ① 步实测文件哈希拼装同一规范化输入元组，重算 `SHA-256(canonical_json(tuple))`，精确匹配落盘在 `EvidenceRef.binding_id` 中的 `s5_artifact_binding_id` / `s7_artifact_binding_id` / `s8_artifact_binding_id`。

### 2.4 统一 `rule_id` 命名空间与挂载口径（与 `05_gate-rules` 协同边界）

全篇规则标识严格统一采用 `05_axera-qat-mcp_gate-rules.md` 与 [总览 §5.1](00_axera-qat-mcp_overview.md#L165) 冻结的四段式唯一命名空间，不再使用早期局部短别名：

| 命名空间前缀 | `rule_level` | `rule_origin` | 绑定与治理约定 |
| --- | --- | --- | --- |
| `syn.builtin.<name>` | `syntactic` | `builtin` | 通用内置语法规则；每条必须显式声明精确 `handler_id`（`axq.rule.<name>`）与 `impl_version`，覆盖核心阶段时受总览 §5.2 **additive-only 超集约束**保护（不可删减或降级为非必检）。 |
| `syn.adapted.<stage_id>.<slug>` | `syntactic` | `project_adapted` | 项目适配检查脚本（正则 `^syn\.adapted\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]{2,48}$`）；**无须在 `StageSpec` 预填 `script_sha256`**，其脚本路径、实时哈希、AST 自检与 Human CLI 锁盘审批状态于运行期由 `rules/adapted/manifest.json` 与 `rules/rule_set_snapshot.json` 权威管理。 |
| `sem.builtin.<name>` | `semantic` | `builtin` | `05` 定义的 4 类通用语义规则：`sem.builtin.eval_protocol_consistency`、`sem.builtin.accuracy_target_acceptance`、`sem.builtin.model_rewrite_acceptability`、`sem.builtin.qdq_warning_disposition`；通过 `confirmation_policy`（`always_human \| human_on_warning \| auto_if_metrics_pass`）与 `params{}` 适配各段口径。 |
| `sem.stage.<stage_id>.<slug>` | `semantic` | `builtin` | 仅在确有不与上述 4 类通用语义重叠的阶段专属审阅维度时声明（如 `S2` 混合精度区域边界闭合、`S7` 编译预处理/硬件匹配、`S8` 编译期仿真质量），并在阶段规则表中显式标明关联的通用 Rubric 与 `confirmation_policy`。 |

每条 `RuleSpec` 在 `StageSpec.rules[]` 中统一声明 `scope`（`step` 随 `stage.submit_step` 触发且仅允许 `syntactic`，须列出 `step_ids[]`；`stage` 随 `stage.check` 触发）、`required`、`handler_id?`、`impl_version?`、`rubric_ref?`、`confirmation_policy?`、`params{}`、`timeout_sec` 与 `kb_error_code?`（引用 `02` 闭集错误码）。此外，`syn.builtin.evidence_exists_and_hash`（`handler_id: axq.rule.evidence_exists_and_hash`）作为全阶段通用前置必检规则，在全部 10 段 `stage.check` 入口执行磁盘文件存在性与 SHA-256 核验（以下逐段规则表在涉及关键二进制权重/产物显式强绑定时亦单独列出）。

> 协同边界：本篇只声明各阶段**挂载哪些 `rule_id`、`handler_id`/`confirmation_policy`/`params` 及业务验收语义**；关于 `project_adapted` 脚本的受控目录布局、AST 静态守卫、统一执行协议、未锁盘效力封顶、`rule_set_version`（`rsv1:<sha256[:16]>`）计算与防“自我放行”治理规范，均由 `05_axera-qat-mcp_gate-rules.md` 权威定义。

---

## 3. 逐段详细 `StageSpec` 设计（`S0`–`S9`）【设计提议】

> 通用字段约定：以下 10 节所有默认阶段均使用 `spec_version: "1.0.0"`、默认单出口 `checkpoints: [{checkpoint_id: <stage_id>, required_evidence_ids: [...], rule_ids: [...]}]`、逻辑模板 ID **`prompt_template_ref: "tmpl.<stage_id>.v1"`**（由 `04` 解析，不再使用文件路径）、`required_doc_ids[]`（点分 `kb.<category>.<slug>` 标识）及 `external_intake_supported`（`S0`–`S7` 为 `false`，`S8`–`S9` 为 `true`）。每条 `project_adapted` 规则均遵循 `syn.adapted.<stage_id>.<slug>` 命名，无须在 `StageSpec` 预填 `script_sha256`，由运行期 `rules/adapted/manifest.json` 权威治理。

### 3.1 `float_baseline`（`S0` / `core`）：浮点模型基线与评估口径锁定

- **阶段元数据**：`stage_id: float_baseline` | `alias: S0` | `stage_kind: core` | `external_intake_supported: false` | `prompt_template_ref: tmpl.float_baseline.v1` | 上游准入：`run.init` 完成且输入基线（目标仓库、模型名、目标芯片、精度目标）齐备。
- **`subflows[]` 与 `task_groups[]`**：

| 序号 | `step_id` | `exec_mode` | `handler_id` | `task_group_id` | 执行边界与动作说明 |
| --- | --- | --- | --- | --- | --- |
| 1 | `s0_define_eval_protocol` | `agent` | `null` | `tg_s0_baseline_lock` | Agent 在 `Target Repo` 核对数据集验证切片、输入分辨率/布局、预处理（mean/std/letterbox/通道序）与后处理/解码契约（如 YOLO one-to-one vs one-to-many、OCR det 动态尺寸 vs 固定尺寸），落盘 `float_eval_protocol.json`。 |
| 2 | `s0_eval_float_model` | `agent` | `null` | `tg_s0_baseline_lock` | Agent 在本地环境以冻结口径执行浮点推理评估（及可选参考浮点 ONNX 导出，对照 `QAT.axera/resnet50/train.py` L41–42），登记权重路径与指标结果 `float_metrics.json`。 |
| 3 | `s0_lock_baseline_binding` | `op` | `axq.op.lock_baseline_binding` | *(内置断点)* | MCP 只读核验 `git HEAD`（含脏工作区告警）、计算浮点权重与评估脚本 SHA-256，签发 `eval_binding_id` 与初始 `model_binding_id`。 |

- **真实产物清单与绑定**：

| `evidence_id` | 产物文件 / 内容 | `kind` | `storage_mode` | 绑定约束与源码参照 |
| --- | --- | --- | --- | --- |
| `ev_s0_eval_protocol` | `float_eval_protocol.json`（数据集清单哈希、输入 shape、前/后处理契约、主指标名与目标阈值） | `protocol_spec` | `inline` | 生成 `eval_binding_id`；参照 `QAT.Ultralytics` `qat_deployment.md` L18–28、L159–164 |
| `ev_s0_float_metrics` | `float_metrics.json`（FP32 全量验证集指标、样本数、评估命令与环境版本如 PyTorch/ORT/ONNXScript） | `metric_report` | `inline` | `EvidenceRef.binding_id` 绑定 `eval_binding_id`；参照 `QAT.Ultralytics.YOLOv5` README L16 依赖锁版本经验 |
| `ev_s0_float_ckpt` | `float_checkpoint.ref.json`（浮点预训练 `.pt`/`.pth` 引用与 SHA-256） | `model_weights` | `external_ref` | 参与计算 `model_binding_id` |
| `ev_s0_float_onnx` | `float_model.ref.json`（可选：浮点参考 ONNX） | `onnx_model` | `external_ref` | 可选；参照 `QAT.axera/minimum/minimum_demo.py` L59–60 |
| `ev_s0_baseline_binding` | `baseline_binding.json`（`repo_head_sha`、`eval_binding_id`、`model_binding_id`） | `binding_manifest` | `inline` | `S1`–`S9` 根基线 |

- **挂载规则 `rules[]`**：

| `rule_id` | `scope` (`step_ids`) | `rule_level` | `rule_origin` | `handler_id` / `confirmation_policy` & 关联 Rubric | 判定依据与语义 |
| --- | --- | --- | --- | --- | --- |
| `syn.builtin.eval_protocol_schema` | `step` (`[s0_define_eval_protocol]`) | `syntactic` | `builtin` | `handler_id: axq.rule.eval_protocol_schema` | 校验数据集路径/切片哈希、输入尺寸、预处理参数、后处理契约与主指标字段完整。 |
| `syn.builtin.float_metrics_schema` | `step` (`[s0_eval_float_model]`) | `syntactic` | `builtin` | `handler_id: axq.rule.float_metrics_schema` | 校验浮点指标数值有限、样本数 `> 0`、关键依赖版本已记录。 |
| `syn.builtin.evidence_exists_and_hash` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.evidence_exists_and_hash` | 复算浮点权重（`ev_s0_float_ckpt`）等全部必选产物磁盘存在且 SHA-256 未漂移，且 `ev_s0_baseline_binding` 已签发；若提供 `ev_s0_float_onnx` 则附加执行 `syn.builtin.onnx_checker_load`（`axq.rule.onnx_checker_load`）。 |
| `syn.adapted.float_baseline.eval_runner_check` | `stage` | `syntactic` | `project_adapted` | 运行期由 `rules/adapted/manifest.json` 治理（不预填 `script_sha256`） | 核对目标仓库评估脚本及预测结果格式与 `float_eval_protocol.json` 一致。 |
| `sem.builtin.eval_protocol_consistency` | `stage` | `semantic` | `builtin` | `confirmation_policy: always_human`；Rubric: `rubrics/sem.builtin.eval_protocol_consistency.yaml` | 强制人工确认（`stage.confirm`）浮点精度基线、评估口径与业务精度容忍阈值已达成一致。 |

- **`on_fail[]` 要点**：单步语法规则（`syn.builtin.eval_protocol_schema` / `syn.builtin.float_metrics_schema`）失败由 `stage.submit_step` 直接拒收、原地重提，不经 `stage.update`；段末 `syn.builtin.evidence_exists_and_hash` 哈希漂移或 `sem.builtin.eval_protocol_consistency` 驳回均触发 `stage.update(retry)` 停留在 `float_baseline`（`S0`）。

---

### 3.2 `quantizability_audit`（`S1` / `core`）：算子可量化性审计与必要图改写

- **阶段元数据**：`stage_id: quantizability_audit` | `alias: S1` | `stage_kind: core` | `external_intake_supported: false` | `prompt_template_ref: tmpl.quantizability_audit.v1` | 上游准入：`float_baseline` gate 通过（或已签豁免）。
- **`subflows[]` 与 `task_groups[]`**：

| 序号 | `step_id` | `exec_mode` | `handler_id` | `task_group_id` | 执行边界与动作说明 |
| --- | --- | --- | --- | --- | --- |
| 1 | `s1_probe_pt2e_export` | `agent` | `null` | `tg_s1_graph_audit` | Agent 在 `Target Repo` 中试跑 `torch.export.export_for_training`（支持 `Dim.AUTO` 或静态 shape，对照 `QAT.Ultralytics/ultralytics/utils/qat_utils.py` L81–86），甄别目标仓是否为历史 Eager Mode（如 `yolov5-qat`），导出 FX 图文本及 Aten/ONNX 算子清单。 |
| 2 | `s1_audit_op_coverage` | `op` | `axq.op.audit_op_coverage` | *(内置断点)* | MCP 确定性对照 `AXQuantizer.OPS`（核实 `QAT.axera` 19 键 / `QAT.Ultralytics` 16 键及 `sdpa`/`mha`/`gru_io_only` 未入 `OPS` 缺口）与 `AXERA_QUANT_SPEC` `UNSUPPORTED_OPS = {AffineGrid, GRU, LSTM}`，输出阻塞算子与高风险 pattern 列表（多尺度头 Concat、动态控制流、`padding="same"`、RepVGG 分支等）。 |
| 3 | `s1_apply_rewrite_and_equiv` | `agent` | `null` | `tg_s1_rewrite_and_equiv` | 若无结构阻塞，Agent 提交 `rewrite_required: false` 声明；若需改写（对照 `QAT.Ultralytics/MODEL_CHANGES.md` L12–97 的 `Detect.forward_head(concat_flag=False)` 与 `SPPF` 显式循环），Agent 在 `Target Repo` 完成最小图改写、重跑 `export_for_training` 并按 `eval_binding_id` 复测改写后浮点等价性。 |
| 4 | `s1_seal_fx_inventory` | `op` | `axq.op.seal_fx_inventory` | *(内置断点)* | MCP 复算最终 FX 节点索引 `fx_node_index.json`（含规范 `%node.name`、Aten target、所属模块路径），并在发生源码改写时更新 `model_binding_id`。 |

- **真实产物清单与绑定**：

| `evidence_id` | 产物文件 / 内容 | `kind` | `storage_mode` | 绑定约束与源码参照 |
| --- | --- | --- | --- | --- |
| `ev_s1_fx_graph_dump` | `fx_graph_dump.txt`（或大网络转为 `external_ref`） | `fx_graph` | `inline`（`>1MiB` 自动转 `external_ref`） | `S2` 查 `%node.name` 的原始凭据（`QAT.axera/CONFIG.md` L617–618） |
| `ev_s1_fx_node_index` | `fx_node_index.json`（`node_name`, `aten_target`, `module_stack`, `pattern_hint`） | `node_inventory` | `inline` | 供 `S2` 机械核验 `module_names[]` 存在性 |
| `ev_s1_op_audit` | `op_audit_report.json`（算子覆写矩阵、`UNSUPPORTED_OPS` 命中、量化器路线 `pt2e|eager_legacy`） | `audit_report` | `inline` | `EvidenceRef.binding_id` 绑定 `model_binding_id` |
| `ev_s1_rewrite_record` | `model_rewrite_record.json`（`rewrite_required`, git commit/diff 哈希、改写前后浮点指标差） | `rewrite_record` | `inline` | 若改写，携带更新后的 `model_binding_id` 与原 `eval_binding_id` |

- **挂载规则 `rules[]`**：

| `rule_id` | `scope` (`step_ids`) | `rule_level` | `rule_origin` | `handler_id` / `confirmation_policy` & 关联 Rubric | 判定依据与语义 |
| --- | --- | --- | --- | --- | --- |
| `syn.builtin.pt2e_export_succeeded` | `step` (`[s1_probe_pt2e_export]`) | `syntactic` | `builtin` | `handler_id: axq.rule.pt2e_export_succeeded` | 确认 `export_for_training` 成功产出非空 FX 图且未落入未声明的 Eager Mode 路径。 |
| `syn.builtin.no_unsupported_spec_ops` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.no_unsupported_spec_ops` | 最终图中不含 `AXERA_QUANT_SPEC` 明确拒收算子（`AffineGrid`/`GRU`/`LSTM`）或未处置的自定义算子域。 |
| `syn.builtin.fx_node_index_valid` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.fx_node_index_valid` | `fx_node_index.json` 非空、节点名唯一，且与最新 `repo_head_sha` 及 `model_binding_id` 绑定一致。 |
| `syn.adapted.quantizability_audit.graph_probe` | `stage` | `syntactic` | `project_adapted` | 运行期由 `rules/adapted/manifest.json` 治理（不预填 `script_sha256`） | 验证目标模型特有的前向路由（如多尺度检测头、动态输入 `rect=True`）可完整导出 FX 图。 |
| `sem.builtin.model_rewrite_acceptability` | `stage` | `semantic` | `builtin` | `confirmation_policy: always_human`（默认 `core` 对齐 `05` §2.4.1）；Rubric: `rubrics/sem.builtin.model_rewrite_acceptability.yaml` | 人工复核结构改写清单（`rewrite_required=true` 时核对前后拓扑差异、部署接口契约与相对 `S0` 浮点等价性；`rewrite_required=false` 时确认零改写审计记录完整）并签署 `stage.confirm(decision="pass" \| "fail")`。 |

- **`on_fail[]` 要点**：单步 `syn.builtin.pt2e_export_succeeded` 失败原地修正或切换 `stage_kind: custom`；段末出现不支持算子（`syn.builtin.no_unsupported_spec_ops`）→ `S1` `retry` 完成图改写；若 `sem.builtin.model_rewrite_acceptability` 因改写破坏任务输出契约而失败（`symptom_match: output_contract_changed`）→ `rollback` 至 `float_baseline`（`S0`）重锁口径。

---

### 3.3 `quant_config_design`（`S2` / `core`）：全局与分区域（regional）量化配置设计

- **阶段元数据**：`stage_id: quant_config_design` | `alias: S2` | `stage_kind: core` | `external_intake_supported: false` | `prompt_template_ref: tmpl.quant_config_design.v1` | 上游准入：`quantizability_audit` gate 通过，具备已封存的 `fx_node_index.json` 与 `model_binding_id`。
- **`subflows[]` 与 `task_groups[]`**：

| 序号 | `step_id` | `exec_mode` | `handler_id` | `task_group_id` | 执行边界与动作说明 |
| --- | --- | --- | --- | --- | --- |
| 1 | `s2_author_quant_config` | `agent` | `null` | `tg_s2_config_authoring` | Agent 依据 `fx_node_index.json` 与芯片位宽约束编写两层配置 `quant_config.json`（`global_config` + `regional_configs[]`）及区域设计说明 `regional_plan.json`：按目标量化器版本正确使用 `output` 解耦、`output_is_symmetric`、`act_observer`/`output_act_observer`、`share_qparam`、`FP32` bypass，并显式处理 `AXQuantizer.init_regional` 对 `matmul`/`gridsample` 的默认 S16 注入（若要改为 S8 Attention 须显式覆写）。 |
| 2 | `s2_dryrun_prepare_qat` | `agent` | `null` | `tg_s2_config_authoring` | Agent 在 `Target Repo` 执行 `prepare_qat_pt2e` 干跑（零训练 step），核对实际挂载的 observer/FakeQuant 数量、融合边界（不插在 Conv 与 BN 之间，对照 `quantizer_configuration.md` L81–89）及每个 regional 节点的命中数，产出 `prepare_dryrun_summary.json`。 |
| 3 | `s2_lint_quant_config` | `op` | `axq.op.lint_quant_config` | *(内置断点)* | MCP 确定性校验 JSON Schema、参数化位宽/值域合法性、`module_type` 在目标 `AXQuantizer.OPS` 内（拦截 `QAT.axera` L453–454 的静默跳过）、`module_names[]` 100% 命中 `S1` `fx_node_index.json`、4bit 通道约束预警，并签发 `config_binding_id`。 |

- **真实产物清单与绑定**：

| `evidence_id` | 产物文件 / 内容 | `kind` | `storage_mode` | 绑定约束与源码参照 |
| --- | --- | --- | --- | --- |
| `ev_s2_quant_config` | `quant_config.json`（最终用于训练与导出的两层 JSON） | `quant_config` | `inline` | 计算 `quant_config_sha256`；参照 `QAT.axera/resnet50/config*.json` 与 `QAT.Ultralytics/config-qat/*.json` |
| `ev_s2_regional_plan` | `regional_plan.json`（每段 regional 目的：如 `attnS8`/`siluInU16`/`clsU16`/`4w4f`，含 `init_regional` 覆写说明） | `design_rationale` | `inline` | 供 `S2` 语义审查与 `S7` 编译配置对照 |
| `ev_s2_dryrun_summary` | `prepare_dryrun_summary.json`（`prepare_qat_pt2e` 命中统计、各 regional 实际匹配节点数、Conv-BN 融合核验） | `dryrun_report` | `inline` | 绑定 `model_binding_id` 与 `quant_config_sha256` |
| `ev_s2_config_binding` | `config_binding.json`（`config_binding_id`、`quantizer_backend_id`、`target_hardware`） | `binding_manifest` | `inline` | `EvidenceRef.binding_id` 落盘 `config_binding_id`，约束 `S3`–`S7` |

- **挂载规则 `rules[]`**：

| `rule_id` | `scope` (`step_ids`) | `rule_level` | `rule_origin` | `handler_id` / `confirmation_policy` & 关联 Rubric | 判定依据与语义 |
| --- | --- | --- | --- | --- | --- |
| `syn.builtin.quant_config_schema` | `step` (`[s2_author_quant_config]`) | `syntactic` | `builtin` | `handler_id: axq.rule.quant_config_schema`（`params: {dialect: qat_axera\|qat_ultralytics}`） | 校验顶层 `global_config`/`regional_configs` 结构、必填键及扩展字段与 `quantizer_backend_id` 兼容（例如 `QAT.axera` 基础版不支持 `output` 解耦时报错）。 |
| `syn.builtin.quant_dtype_range` | `step` (`[s2_author_quant_config]`) | `syntactic` | `builtin` | `handler_id: axq.rule.quant_dtype_range`（`params: {allow_full_twos_complement: false}`） | 引用 `05_axera-qat-mcp_gate-rules.md` 单点定义的位宽值域规则，按配置项 `is_symmetric` 与 `params` 参数化校验：校验 `dtype ∈ {U4, S4, U8, S8, U16, S16, FP32}` 与 `qmin < qmax`；无符号类型按存储位宽校验，有符号类型在对称模式（`is_symmetric: true`，AXERA 默认）校验 `[-7, 7]` / `[-127, 127]` / `[-32767, 32767]` 且 `qmin == -qmax`，非对称/全补码模式（`is_symmetric: false` 或 `params.allow_full_twos_complement: true`）校验 `[-8, 7]` / `[-128, 127]` / `[-32768, 32767]`（权威边界矩阵单点定义在 `05`）。 |
| `syn.builtin.quant_observer_and_module_type` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.quant_observer_and_module_type` | 校验每条非 `null` 的 `module_names[]` 元素均精确存在于 `S1` `fx_node_index.json`、`module_type` 属于目标量化器 `AXQuantizer.OPS`（消除静默 `continue`），并在 `qat_ultralytics` 档位下校验 observer 枚举合法性。 |
| `syn.adapted.quant_config_design.prepare_dryrun_clean` | `stage` | `syntactic` | `project_adapted` | 运行期由 `rules/adapted/manifest.json` 治理（不预填 `script_sha256`） | 确认目标仓库 `prepare_qat_pt2e` 干跑零异常、每条 regional 命中节点数 `> 0`，且无 `Conv`/`BN` 之间非法插点。 |
| `sem.stage.quant_config_design.region_boundary_review` | `stage` | `semantic` | `builtin` | `confirmation_policy: human_on_warning`；关联通用 Rubric：`sem.builtin.model_rewrite_acceptability`（专属 Rubric: `rubrics/sem.stage.quant_config_design.region_boundary_review.yaml`） | 阶段专属语义规则（不与 `05` 通用 4 类重叠）：审查混合精度边界是否连续闭环（如 Attention 双 MatMul S8 进入→恢复 U8、Concat `share_qparam`、`init_regional` 覆写）以及 4bit/U16 策略是否匹配目标芯片预算；出现边界告警或非常规覆写时触发 `stage.confirm`。 |

- **`on_fail[]` 要点**：`syn.builtin.quant_config_schema` / `syn.builtin.quant_dtype_range` 单步拒收在 `s2_author_quant_config` 原地修正重提（不经 `stage.update`）；段末 `syn.builtin.quant_observer_and_module_type` 按 `priority` 分流——若 `symptom_match: untracked_model_rewrite`（模型定义/HEAD 变动致节点表过期）→ `rollback` `quantizability_audit`（`S1`），否则 → `retry` `quant_config_design`（`S2`）。

---

### 3.4 `ptq_baseline`（`S3` / `core`）：PTQ 基线校准与量化损失评估

- **阶段元数据**：`stage_id: ptq_baseline` | `alias: S3` | `stage_kind: core` | `external_intake_supported: false` | `prompt_template_ref: tmpl.ptq_baseline.v1` | 上游准入：`quant_config_design` gate 通过，具备 `config_binding_id`。
- **`subflows[]` 与 `task_groups[]`**：

| 序号 | `step_id` | `exec_mode` | `handler_id` | `task_group_id` | 执行边界与动作说明 |
| --- | --- | --- | --- | --- | --- |
| 1 | `s3_prepare_calib_split` | `agent` | `null` | `tg_s3_calib_prep` | Agent 从训练集（严格排除 `S0` 验证集样本）构建代表性校准清单 `calib_manifest.json`（如 100–512 样本，对照 `QAT.axera/resnet50/train.py` L53–64），并准备 `AXQuantizer(config, is_qat=False)` 校准命令。 |
| 2 | `s3_run_ptq_calib_job` | `job` | `axq.job.run_ptq_calibration` | *(异步作业)* | MCP 启动脱离会话的 PTQ 校准 + `convert_pt2e` 验证作业（支持 `job.status` / `job.sync` 跨会话接手），产出 PTQ 指标与可选校准状态文件（供 `S4` `load_ptq_calibration_to_qat` 热启动）。 |
| 3 | `s3_verify_ptq_bundle` | `op` | `axq.op.verify_ptq_bundle` | *(内置断点)* | MCP 确定性核验校准清单与 `S0` 验证清单样本 ID/路径交集为空、核验 `config_binding_id` 与 `eval_binding_id` 一致性，并对大文件 `ptq_calib_state` 建引用哈希。 |
| 4 | `s3_attribute_ptq_drop` | `agent` | `null` | `tg_s3_loss_attribution` | Agent 对比 `S0` FP32 与 `S3` PTQ 指标，定位掉点敏感层/区域，输出归因报告 `ptq_attribution.json`（建议：进入 QAT + 是否启用 PTQ 热启动，或先回退 `S2` 调位宽）。 |

- **真实产物清单与绑定**：

| `evidence_id` | 产物文件 / 内容 | `kind` | `storage_mode` | 绑定约束与源码参照 |
| --- | --- | --- | --- | --- |
| `ev_s3_calib_manifest` | `calib_manifest.json`（样本数量、样本 ID/路径列表哈希、与 `S0` eval 集合的零交集证明） | `dataset_manifest` | `inline` | 防止 `QAT.PaddleOCR` 校准集/评估集不独立问题 |
| `ev_s3_ptq_metrics` | `ptq_metrics.json`（`convert_pt2e` 真实量化指标及相对 `S0` FP32 差值） | `metric_report` | `inline` | 绑定 `eval_binding_id` + `config_binding_id`；**对比报告消费者为 `S4`（选型报告）与 `S9`（五级汇总）** |
| `ev_s3_ptq_calib_state` | `ptq_calib_state.ref.json`（可选：校准后的 `prepared_model_ptq` 状态文件，用于 `load_ptq_calibration_to_qat`） | `calib_state` | `external_ref` | 绑定 `config_binding_id`（`QAT.axera/utils/quant_utils.py` L101–124 要求节点逐一匹配）；**仅在 `S4` `use_ptq_warmstart=true` 时作为权重计算依赖** |
| `ev_s3_ptq_attribution` | `ptq_attribution.json`（敏感层排序、热启动决策 `use_ptq_warmstart: bool`、进 QAT 或回退 `S2` 建议） | `attribution_report` | `inline` | 供 `S3` 语义 gate 与 `S4` 计划消费 |

- **挂载规则 `rules[]`**：

| `rule_id` | `scope` (`step_ids`) | `rule_level` | `rule_origin` | `handler_id` / `confirmation_policy` & 关联 Rubric | 判定依据与语义 |
| --- | --- | --- | --- | --- | --- |
| `syn.builtin.calib_eval_disjoint` | `step` (`[s3_prepare_calib_split]`) | `syntactic` | `builtin` | `handler_id: axq.rule.calib_eval_disjoint` | **隔离双层互补（语法层）**：确定性检查校准样本清单与 `S0` 验证样本清单的样本 ID/路径/哈希交集严格为 0；若因无独立训练集确需例外，只能走 Human CLI `stage.waive`，禁止静默通过。 |
| `syn.builtin.artifact_binding_match` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.artifact_binding_match`（`params: {level: s3_ptq}`） | 核验 PTQ 使用的 `quant_config_sha256`、`model_binding_id`、`config_binding_id` 与 `eval_binding_id` 与上游完全一致，并复算 `ev_s3_ptq_calib_state`（若产出）磁盘 SHA-256。 |
| `syn.builtin.metrics_finite_and_job_ok` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.metrics_finite_and_job_ok` | 校验 PTQ 指标有限无 `NaN`/`Inf`、样本数 `> 0`，且作业终态为 `succeeded`。 |
| `syn.adapted.ptq_baseline.eval_check` | `stage` | `syntactic` | `project_adapted` | 运行期由 `rules/adapted/manifest.json` 治理（不预填 `script_sha256`） | 校验目标仓库 PTQ 评估确实经 `convert_pt2e`（而非未转换模型）且在 `eval_binding_id` 口径下执行。 |
| `sem.builtin.eval_protocol_consistency` | `stage` | `semantic` | `builtin` | `confirmation_policy: always_human`（对齐 `05` §2.4.1）；Rubric: `rubrics/sem.builtin.eval_protocol_consistency.yaml` | **隔离双层互补（语义层）**：在 `syn.builtin.calib_eval_disjoint` 机械保证清单交集为 0 的基础上，由人工 `stage.confirm` 复核校准集分布代表性（无类别偏斜、无同源场景/同视频帧泄漏）以及 PTQ 与 `S0` 评估口径一致。 |
| `sem.builtin.accuracy_target_acceptance` | `stage` | `semantic` | `builtin` | `confirmation_policy: auto_if_metrics_pass`（`params: {mode: ptq_proceed_check}`）；Rubric: `rubrics/sem.builtin.accuracy_target_acceptance.yaml` | 判断 PTQ 掉点是否处于可由 QAT 恢复的合理区间（若崩溃如 mAP 归零，应先回退 `S2`/`S1` 而非盲目开跑 QAT），并确认是否启用 PTQ 热启动；落入边缘区间时须人工 `stage.confirm`。 |

- **`on_fail[]` 要点**：`syn.builtin.calib_eval_disjoint` 单步失败原地重选校准集；段末 `sem.builtin.accuracy_target_acceptance` 失败按 `priority` 分流——若 `symptom_match: head_concat_scale_conflict`（未拆除多尺度头 Concat 导致 4.9× scale 冲突）→ `rollback` `quantizability_audit`（`S1`），否则 → `rollback` `quant_config_design`（`S2`）。

---

### 3.5 `qat_training`（`S4` / `core`）：QAT 训练编排与最优 checkpoint 选型

- **阶段元数据**：`stage_id: qat_training` | `alias: S4` | `stage_kind: core` | `external_intake_supported: false` | `prompt_template_ref: tmpl.qat_training.v1` | 上游准入：`ptq_baseline` gate 通过，或经 Human CLI `stage.waive(waiver_kind="skip_stage")` 合法豁免跳过 `S3`。
- **对 `S3` PTQ 基线的双类依赖边界**：
  1. **模型权重计算依赖**：仅当 `ev_s4_train_plan.use_ptq_warmstart == true` 时，`S4` 训练权重（`ev_s4_best_ckpt`）才计算依赖于 `S3` `ev_s3_ptq_calib_state`；冷启动（`use_ptq_warmstart == false`）时 `S3` 重跑不使 `S4` 权重失效；
  2. **对比指标报告依赖**：即使采用冷启动，只要 `S3` 未跳过，`ev_s4_ckpt_selection` 仍引用 `S3` `ptq_metrics.json` 计算相对 PTQ 的恢复幅度，因此 `S3` PTQ 指标变动须使 `ev_s4_ckpt_selection` 与对应语义确认单标 `stale`（仅重算选型对比报告与复审，无需重训权重）；若 `S3` 经豁免跳过，则强制 `use_ptq_warmstart = false`，且 `ev_s4_ckpt_selection` 跳过相对 PTQ 差值项并显式记录 `ptq_baseline: "skipped_by_waiver"`，改为仅对照 `S0` FP32 精度目标评判。
- **`subflows[]` 与 `task_groups[]`**：

| 序号 | `step_id` | `exec_mode` | `handler_id` | `task_group_id` | 执行边界与动作说明 |
| --- | --- | --- | --- | --- | --- |
| 1 | `s4_prepare_qat_train_plan` | `agent` | `null` | `tg_s4_train_plan` | Agent 制定训练超参计划 `qat_train_plan.json`（学习率如 `2e-5`~`1e-3`、epoch、数据增强策略、observer/BN 冻结轮次、EMA 策略、是否启用 `S3` `load_ptq_calibration_to_qat` 热启动；若 `S3` 已豁免跳过则置 `use_ptq_warmstart: false` 并记 `ptq_baseline: skipped_by_waiver`），并确认目标训练命令显式绑定 `S2` `quant_config.json`（对照 `QAT.Ultralytics/train_qat.py` L27、L53–65）。 |
| 2 | `s4_run_qat_train_job` | `job` | `axq.job.run_qat_training` | *(异步作业)* | MCP 启动脱离会话的 QAT 训练作业；训练可能跨小时/跨天运行，支持新 Agent 经 `run.status` → `job.status` → `job.sync` 接手入账。 |
| 3 | `s4_verify_ckpt_and_curve` | `op` | `axq.op.verify_qat_checkpoints` | *(内置断点)* | MCP 解析训练日志摘要（检查无 NaN/Inf/异常提前退出）、核验实际加载的 `quant_config_sha256`、对候选 checkpoint 计算 SHA-256 并登记 `external_ref`。 |
| 4 | `s4_select_best_checkpoint` | `agent` | `null` | `tg_s4_ckpt_select` | Agent 在 `Target Repo` 对候选 checkpoint 执行 `convert_pt2e` 真实量化验证（对齐 `S0` `eval_binding_id`，避免仅依据训练态 FakeQuant 指标错选），确定唯一交付 checkpoint 并输出 `qat_checkpoint_selection.json`。 |

- **真实产物清单与绑定**：

| `evidence_id` | 产物文件 / 内容 | `kind` | `storage_mode` | 绑定约束与源码参照 |
| --- | --- | --- | --- | --- |
| `ev_s4_train_plan` | `qat_train_plan.json`（超参、热启动开关、`ptq_baseline` 状态、冻结策略、精确训练命令、目标 `quant_config_sha256`） | `train_plan` | `inline` | 绑定 `config_binding_id`（若 `use_ptq_warmstart=true` 同时绑定 `ev_s3_ptq_calib_state` SHA-256） |
| `ev_s4_train_summary` | `qat_train_summary.json`（loss 曲线关键点、周期性验证指标、收尾 epoch、硬件/耗时摘要） | `train_summary` | `inline` | 绑定 `job_handle` 终态 |
| `ev_s4_ckpt_selection` | `qat_checkpoint_selection.json`（候选 checkpoint 对比表、最终选中项、`convert_pt2e` 全量验证指标、相对 `S0` 差值及相对 `S3` 差值或 `ptq_baseline: skipped_by_waiver`） | `selection_report` | `inline` | 绑定 `eval_binding_id` + `config_binding_id`（有 `S3` 时同步绑定 `ev_s3_ptq_metrics` 哈希） |
| `ev_s4_best_ckpt` | `qat_best_ckpt.ref.json`（唯一选中的 QAT checkpoint `.pt`/`.pth` 引用与 SHA-256） | `model_weights` | `external_ref` | 下游 `S5` 强制复算核对（`QAT.axera/resnet50/train.py` L82–91） |
| `ev_s4_train_log` | `qat_train_log.ref.json`（完整训练日志引用） | `raw_log` | `external_ref` | 审计与掉点归因凭据 |

- **挂载规则 `rules[]`**：

| `rule_id` | `scope` (`step_ids`) | `rule_level` | `rule_origin` | `handler_id` / `confirmation_policy` & 关联 Rubric | 判定依据与语义 |
| --- | --- | --- | --- | --- | --- |
| `syn.builtin.train_plan_binding` | `step` (`[s4_prepare_qat_train_plan]`) | `syntactic` | `builtin` | `handler_id: axq.rule.train_plan_binding` | 校验训练计划显式绑定当前 `config_binding_id`（若 `use_ptq_warmstart=true` 绑定 `ev_s3_ptq_calib_state` 哈希；若 `S3` 已豁免跳过则禁止热启动并校验 `ptq_baseline == "skipped_by_waiver"`）。 |
| `syn.builtin.metrics_finite_and_job_ok` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.metrics_finite_and_job_ok` | 校验训练终态 `succeeded` 且 loss/指标序列不含 `NaN`/`Inf`。 |
| `syn.builtin.evidence_exists_and_hash` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.evidence_exists_and_hash` | 复算选中 checkpoint（`ev_s4_best_ckpt`）及全部必选产物存在且 SHA-256 与登记值一致。 |
| `syn.adapted.qat_training.convert_eval_present` | `stage` | `syntactic` | `project_adapted` | 运行期由 `rules/adapted/manifest.json` 治理（不预填 `script_sha256`） | 核验选型指标确由目标仓库 `convert_pt2e` 真实量化模型产出，且评估配置匹配 `eval_binding_id`。 |
| `sem.builtin.accuracy_target_acceptance` | `stage` | `semantic` | `builtin` | `confirmation_policy: auto_if_metrics_pass`（`params: {mode: qat_target_check}`）；Rubric: `rubrics/sem.builtin.accuracy_target_acceptance.yaml` | 判定 `convert_pt2e` 指标是否满足 `S0` 设定的量化精度目标（有 `S3` 时同步核验相对 PTQ 恢复；若 `S3` 豁免跳过则跳过 PTQ 差值项并查验 `ptq_baseline: skipped_by_waiver`）；边缘达标或存在异常波动时须人工 `stage.confirm`。 |

- **`on_fail[]` 要点**：`syn.builtin.train_plan_binding` 单步拒收原地重提；训练发散/NaN/未收敛 → `S4` `retry` 调低 lr、关闭过强增强或改用 PTQ 热启动；充分训练后 `sem.builtin.accuracy_target_acceptance` 仍不达标且 `symptom_match: arch_non_convergent` → `rollback` `quantizability_audit`（`S1`），其余精度不足归因于位宽策略 → `rollback` `quant_config_design`（`S2`）。

---

### 3.6 `quant_onnx_export`（`S5` / `core`）：PT2E 转换与 QuantONNX 导出及数值对齐

- **阶段元数据**：`stage_id: quant_onnx_export` | `alias: S5` | `stage_kind: core` | `external_intake_supported: false` | `prompt_template_ref: tmpl.quant_onnx_export.v1` | 上游准入：`qat_training` gate 通过，具备已冻结的 `qat_best_ckpt.ref.json` 与 `config_binding_id`。
- **`subflows[]` 与 `task_groups[]`**：

| 序号 | `step_id` | `exec_mode` | `handler_id` | `task_group_id` | `depends_on` 与执行边界说明 |
| --- | --- | --- | --- | --- | --- |
| 1 | `s5_prepare_export_spec` | `agent` | `null` | `tg_s5_export_setup` | `depends_on: []`。Agent 在 `Target Repo` 锁定任务导出 wrapper 与输出张量名契约（对照 `QAT.Ultralytics/export.py` L136–240）、固定导出分辨率、`opset_version=21`（强制支持 int16 Q/DQ，L72）、图修复选项（`onnxslim`、4bit `simplify_and_fix_4bit_dtype`、`--fix-split-reshape-quant`）并绑定 `S4` `qat_best_ckpt` 与 `S2` `quant_config`。 |
| 2 | `s5_run_export_and_ort_job` | `job` | `axq.job.run_onnx_export` | *(异步作业)* | `depends_on: [s5_prepare_export_spec]`。MCP 启动导出与 ORT 全量评估作业：重建 `prepare_qat_pt2e` → 加载 `qat_best_ckpt` → `convert_pt2e` → `torch.onnx.export(..., dynamo=True, opset_version=21)` → 图简化/4bit 或 Split-Reshape 修复 → 生成 `*_slim.onnx` 并在 `eval_binding_id` 口径下跑 ONNX Runtime 推理评估。 |
| 3 | `s5_inspect_quant_onnx` | `op` | `axq.op.inspect_quant_onnx` | *(内置断点)* | `depends_on: [s5_prepare_export_spec, s5_run_export_and_ort_job]`。MCP 对 `quant_onnx_slim` 执行 `onnx.checker.check_model`、核验主 opset 版本、统计 Q/DQ、`BatchNormalization`、`requant Identity` 节点数、复算 ONNX SHA-256 并签发 `S5` 级 `s5_artifact_binding_id`（写入 `EvidenceRef.binding_id` 与 `onnx_inspect_report.json`）。 |
| 4 | `s5_verify_pt2e_ort_parity` | `agent` | `null` | `tg_s5_parity_review` | `depends_on: [s5_prepare_export_spec, s5_run_export_and_ort_job, s5_inspect_quant_onnx]`。Agent 比对 `S4` PyTorch `convert_pt2e` 与 `S5` QuantONNX ORT 的张量级输出误差（固定样本余弦相似度 / 最大绝对误差）及全量数据集指标差值（对照 `QAT.axera/resnet50/test.py` L51–52），落盘 `ort_parity_report.json`。 |

- **真实产物清单与绑定**：

| `evidence_id` | 产物文件 / 内容 | `kind` | `storage_mode` | 绑定约束与源码参照 |
| --- | --- | --- | --- | --- |
| `ev_s5_export_manifest` | `export_manifest.json`（wrapper 名称、输入/输出张量名与 shape、opset、后处理 pass 计数、绑定哈希） | `export_manifest` | `inline` | 必选；绑定 `config_binding_id` + `qat_ckpt_sha256` + `eval_binding_id` |
| `ev_s5_quant_onnx_raw` | `quant_onnx_raw.ref.json`（`dynamo_export` 原始未简化 ONNX 引用） | `onnx_model` | `external_ref` | 可选（`required: false`）；供图修复前后排障对照，**不得在 checkpoint 中冒充 `ev_s5_quant_onnx_slim`** |
| `ev_s5_quant_onnx_slim` | `quant_onnx_slim.ref.json`（经 `onnxslim` / 4bit / QDQ 修复后的交付级 `*_slim.onnx` 引用与 SHA-256） | `onnx_model` | `external_ref` | 必选（按 `required_evidence_ids` 精确核验）；`EvidenceRef.binding_id = s5_artifact_binding_id`；`S6`/`S7`/`S8` 唯一合法输入 |
| `ev_s5_onnx_inspect` | `onnx_inspect_report.json`（`onnx.checker`、opset、Q/DQ/BN/requant 统计、`quant_onnx_slim_sha256` 与 `s5_artifact_binding_id`） | `inspect_report` | `inline` | 必选；`EvidenceRef.binding_id = s5_artifact_binding_id` |
| `ev_s5_ort_parity` | `ort_parity_report.json`（张量级 cosine/max_abs_diff、ORT 全量指标 vs `S4` `convert_pt2e` vs `S0` FP32、无 BN/意外 requant 摘要） | `parity_report` | `inline` | 必选；`EvidenceRef.binding_id = s5_artifact_binding_id`，同时绑定 `eval_binding_id` |

- **挂载规则 `rules[]`**：

| `rule_id` | `scope` (`step_ids`) | `rule_level` | `rule_origin` | `handler_id` / `confirmation_policy` & 关联 Rubric | 判定依据与语义 |
| --- | --- | --- | --- | --- | --- |
| `syn.builtin.export_manifest_binding` | `step` (`[s5_prepare_export_spec]`) | `syntactic` | `builtin` | `handler_id: axq.rule.export_manifest_binding` | 核验导出清单引用的 `qat_ckpt_sha256`、`config_binding_id` 与 `eval_binding_id` 精确匹配 `S4`、`S2` 与 `S0`。 |
| `syn.builtin.onnx_checker_load` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.onnx_checker_load` | 独立子进程执行 `onnx.load` 与 `onnx.checker.check_model(quant_onnx_slim)` 通过。 |
| `syn.builtin.ort_cpu_session` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.ort_cpu_session` | 验证 `quant_onnx_slim` 可由 `onnxruntime.InferenceSession(providers=["CPUExecutionProvider"])` 正常载入，且输入/输出张量契约与 `export_manifest.json` 一致。 |
| `syn.builtin.onnx_qdq_structure` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.onnx_qdq_structure`（`params: {min_opset_for_int16: 21, expect_bn: 0, expect_requant: 0, require_packed_4bit: true}`） | 核验含 int16 Q/DQ 时主 opset `>= 21`，图中存在成对 `QuantizeLinear`/`DequantizeLinear`，4bit 权重确已转换为 `INT4`/`UINT4` 打包存储，并按参数核对 BN 与 requant 残留计数。 |
| `syn.builtin.artifact_binding_match` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.artifact_binding_match`（`params: {level: s5_export}`） | **两步精确绑定核验**：① 复算物理文件 `quant_onnx_slim` 的 SHA-256 精确匹配清单与 `ev_s5_quant_onnx_slim.sha256` 登记的 `quant_onnx_slim_sha256`；② 用同一输入元组 `(config_binding_id, qat_ckpt_sha256, quant_onnx_slim_sha256, opset_version)` 重算复合 `binding_id`，精确匹配落盘在 `EvidenceRef.binding_id` 的 `s5_artifact_binding_id`。 |
| `syn.adapted.quant_onnx_export.onnx_contract` | `stage` | `syntactic` | `project_adapted` | 运行期由 `rules/adapted/manifest.json` 治理（不预填 `script_sha256`） | 执行项目适配交付结构校验（参照 `QAT.Ultralytics` `validate_onnx.py`：`BatchNormalization == 0` 或显式 `keep_bn` 白名单、`requant Identity == 0`、Attention S8 域边界、`Split -> Reshape` 参数对齐、任务输出张量契约）。 |
| `sem.builtin.accuracy_target_acceptance` | `stage` | `semantic` | `builtin` | `confirmation_policy: auto_if_metrics_pass`（`params: {mode: pt2e_ort_parity}`）；Rubric: `rubrics/sem.builtin.accuracy_target_acceptance.yaml` | 判定 PyTorch `convert_pt2e` 与 QuantONNX ORT 在同集同口径下的数值与指标偏差处于允许阈值内（无导出图失真或后处理错位）；边缘偏差或出现告警时须人工 `stage.confirm`。 |

- **`on_fail[]` 要点**：完整 `priority` 升序首匹配路由见 §4 声明式 YAML 与 §5.1 总表（单步 `syn.builtin.export_manifest_binding` 拒收原地重提，不经 `stage.update`）。

---

### 3.7 `qdq_compliance`（`S6` / `core`）：QDQ 规范合规检查与告警处置

- **阶段元数据**：`stage_id: qdq_compliance` | `alias: S6` | `stage_kind: core` | `external_intake_supported: false` | `prompt_template_ref: tmpl.qdq_compliance.v1` | 上游准入：`quant_onnx_export` gate 通过，具备 `quant_onnx_slim.ref.json` 与 `s5_artifact_binding_id`。
- **`subflows[]` 与 `task_groups[]`**：

| 序号 | `step_id` | `exec_mode` | `handler_id` | `task_group_id` | 执行边界与动作说明 |
| --- | --- | --- | --- | --- | --- |
| 1 | `s6_run_quant_spec_verifier` | `op` | `axq.op.run_axera_quant_spec` | *(内置首步)* | MCP 确定性调用 `AXERA_QUANT_SPEC/src/verify_qat_onnx.py -m <quant_onnx_slim> -c`（**强制开启 `-c/--check-value`**），采集退出码（`0`/`1`/`2`）、规则 2.x–6.x 逐条 `Finding(severity, rule, message, location)`、算子统计与 Pattern 统计，并记录校验器脚本 SHA-256。 |
| 2 | `s6_triage_compliance_findings` | `agent` | `null` | `tg_s6_finding_triage` | 若 `errors > 0`，Agent 结合规范规则号定位根因（导出修复问题 vs 量化配置问题 vs 算子不支持）并给出回退建议；若 `errors == 0` 且 `warnings > 0`（如 `3.2` ZP 越界、`3.4` 配对 Q/DQ 数值漂移、`4` `bias_scale` 偏差、`5.11` `Split` 边界不一致），Agent 逐条输出工程处置评估 `qdq_warning_triage.json`；若 0 error 且 0 warn 则生成空处置确认记录。 |

- **真实产物清单与绑定**：

| `evidence_id` | 产物文件 / 内容 | `kind` | `storage_mode` | 绑定约束与源码参照 |
| --- | --- | --- | --- | --- |
| `ev_s6_spec_report` | `qdq_spec_report.json`（`exit_code`、`check_value: true`、`error_count`/`warn_count`/`info_count`、按规则号聚合的 findings、`verifier_sha256`、`quant_onnx_slim_sha256`） | `compliance_report` | `inline` | `EvidenceRef.binding_id = s5_artifact_binding_id`；参照 `AXERA_QUANT_SPEC/src/report.py` L79–130 |
| `ev_s6_spec_raw_log` | `qdq_spec_raw.log`（`verify_qat_onnx.py` 原始输出） | `raw_log` | `inline`（大输出转 `external_ref`） | 完整复现凭据 |
| `ev_s6_warning_triage` | `qdq_warning_triage.json`（每条 `warn` 的位置、根因、影响判断与处置结论 `accept_with_confirm|fix_upstream`） | `triage_report` | `inline` | 供 `S6` 语义 gate 与人工 `stage.confirm` 审阅 |

- **挂载规则 `rules[]`**：

| `rule_id` | `scope` (`step_ids`) | `rule_level` | `rule_origin` | `handler_id` / `confirmation_policy` & 关联 Rubric | 判定依据与语义 |
| --- | --- | --- | --- | --- | --- |
| `syn.builtin.axera_quant_spec_verify` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.axera_quant_spec_verify`（`params: {check_value: true, treat_warn_as_fail: false}`） | 确认校验器成功执行且启用 `-c/--check-value`（退出码 `!= 2`；缺文件转 `undetermined`、模型损坏转 `fail`），并强制 `error_count == 0`（退出码 `== 0`，覆盖规范 `2.1`–`2.3`、`3.1`–`3.5`、`4`、`5.x`、`6.x` 全部硬规则），同时结构化导出全部 `warn`/`info` 明细。 |
| `syn.builtin.artifact_binding_match` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.artifact_binding_match`（`params: {level: s6_compliance}`） | **两步精确核验**：① 复算受检物理 ONNX 文件 SHA-256 严格等于 `S5` 封存的 `quant_onnx_slim_sha256`；② 校验 `ev_s6_spec_report.binding_id` 与重算复合 `s5_artifact_binding_id` 精确匹配。 |
| `syn.adapted.qdq_compliance.extra_qdq_lint` | `stage` | `syntactic` | `project_adapted` | 运行期由 `rules/adapted/manifest.json` 治理（默认 `required: false`，按项目需要可置 `true`） | 可选：执行超出当前 `AXERA_QUANT_SPEC` 覆盖范围的项目特有 QDQ 约束检查（例如 YOLO26 Attention S8 域专属脚本 `syn.adapted.qdq_compliance.yolo26_attn_s8`）。 |
| `sem.builtin.qdq_warning_disposition` | `stage` | `semantic` | `builtin` | `confirmation_policy: human_on_warning`；Rubric: `rubrics/sem.builtin.qdq_warning_disposition.yaml` | 当 `error_count == 0` 且 `warn_count == 0` 时按 `human_on_warning` **零告警自动通过**；当 `warn_count > 0` 时，即使退出码为 `0` 仍将 gate 置 `undetermined`，须审阅 `qdq_warning_triage.json` 并经人工 `stage.confirm` 确认告警可接受后方为 `pass`。 |

- **`on_fail[]` 要点**（按 `priority` 升序首匹配）：
  - `2.3` / `5.17`（未覆盖算子或 `AffineGrid`/`GRU`/`LSTM`）→ `rollback` `quantizability_audit`（`S1`）；
  - `4`（`U4`/`S4` 偶通道违规或不支持位宽角色、`S16` 误用、量化粒度错误）→ `rollback` `quant_config_design`（`S2`）；
  - `2.2`（`Constant` 节点 / 缺 `value_info`）、`3.4`（配对 Q/DQ 异常）、`3.5`（连续 QDQ 缺 `requantize Identity`）、`5.10`/`5.11`（被动传递或 Split 边界漂移）→ `rollback` `quant_onnx_export`（`S5`）。

---

### 3.8 `compile_config`（`S7` / `core`）：Pulsar2 编译配置生成与节点名核对

- **阶段元数据**：`stage_id: compile_config` | `alias: S7` | `stage_kind: core` | `external_intake_supported: false` | `prompt_template_ref: tmpl.compile_config.v1` | 上游准入：`qdq_compliance` gate 通过（`error_count == 0` 且告警已处置确认）。**本段通过即完成全部 8 个 `core` 阶段交付（`delivery = core_delivered`）**。
- **`subflows[]` 与 `task_groups[]`**：

| 序号 | `step_id` | `exec_mode` | `handler_id` | `task_group_id` | 执行边界与动作说明 |
| --- | --- | --- | --- | --- | --- |
| 1 | `s7_generate_pulsar2_config` | `agent` | `null` | `tg_s7_config_gen` | Agent 基于**当前 `S5`/`S6` 封存的 `quant_onnx_slim`** 生成 `pulsar2_config.json`（严格禁止复制历史实验节点名，参照 `QAT.Ultralytics/axera-npu/qat_deployment.md` L46–83 与 `generate_axera_config.py` L129–236）：设置 `model_type: "QuantONNX"`、`target_hardware`、`npu_mode`、`calibration_dataset` 占位字段、`conv_bias_data_type: "FP32"`、`input_processors`（与 `S0` 预处理契约对齐）、必要 `layer_configs`（若无 regional S8 则不写 S8 override）、`precision_analysis` 与 `compiler.check: 2`。 |
| 2 | `s7_lint_pulsar2_config` | `op` | `axq.op.lint_pulsar2_config` | *(内置断点)* | MCP 确定性解析配置文件（默认严格 JSON，仅当参数显式开启 `allow_jsonc_comments: true` 时做 JSONC 归一化并输出标准副本）：核验 `model_type == "QuantONNX"`、`input` 指向当前 `quant_onnx_slim`、`layer_configs[].layer_names[]` 中**每一个节点名均精确存在于当前 ONNX 图中**、无冲突字段，产出 `compile_node_audit.json` 并签发 `S7` 级 `s7_artifact_binding_id`（写入 `EvidenceRef.binding_id`）。 |

- **真实产物清单与绑定**：

| `evidence_id` | 产物文件 / 内容 | `kind` | `storage_mode` | 绑定约束与源码参照 |
| --- | --- | --- | --- | --- |
| `ev_s7_pulsar2_config` | `pulsar2_config.json`（交付给 `pulsar2 build` 的编译配置） | `compile_config` | `inline` | 计算 `pulsar2_config_sha256`；参照 `QAT.axera/pulsar2/config.json`、`QAT.Ultralytics/axera-npu/config_*.json` |
| `ev_s7_node_audit` | `compile_node_audit.json`（`layer_names` 在当前 ONNX 中的命中清单、Q/DQ 域一致性摘要） | `audit_report` | `inline` | `EvidenceRef.binding_id = s5_artifact_binding_id` |
| `ev_s7_compile_binding` | `compile_binding.json`（`s7_artifact_binding_id`、`target_hardware`、`npu_mode`、`input_processors` 摘要） | `binding_manifest` | `inline` | `EvidenceRef.binding_id = s7_artifact_binding_id`，约束 `S8`/`S9` |

- **挂载规则 `rules[]`**：

| `rule_id` | `scope` (`step_ids`) | `rule_level` | `rule_origin` | `handler_id` / `confirmation_policy` & 关联 Rubric | 判定依据与语义 |
| --- | --- | --- | --- | --- | --- |
| `syn.builtin.pulsar2_config_schema` | `step` (`[s7_generate_pulsar2_config]`) | `syntactic` | `builtin` | `handler_id: axq.rule.pulsar2_config_schema`（`params: {require_model_type: "QuantONNX", allow_jsonc_comments: false}`） | 校验 JSON 语法有效、必填段（`model_type`、`quant.input_configs`、`compiler` 等）完整，并强制 `model_type == "QuantONNX"`（杜绝误写 `"ONNX"` 触发 Pulsar2 PTQ 重新计算 scale，Magnetar `ax-knowledge.md` §QAT 警示）。 |
| `syn.builtin.pulsar2_config_lint` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.pulsar2_config_lint` | 校验 `quant.layer_configs[].layer_names` 全部节点名精确存在于当前 `quant_onnx_slim` 的 `graph.node`，且 `target_hardware`/`npu_mode` 与 `SFLContext` 约束一致。 |
| `syn.builtin.artifact_binding_match` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.artifact_binding_match`（`params: {level: s7_compile_config}`） | **两步精确核验**：① 复算配置指向的物理输入 ONNX SHA-256 精确匹配 `S5`/`S6` `quant_onnx_slim_sha256`；② 用元组 `(s5_artifact_binding_id, pulsar2_config_sha256)` 重算并匹配 `ev_s7_compile_binding.binding_id`（`s7_artifact_binding_id`）。 |
| `syn.adapted.compile_config.layer_override_check` | `stage` | `syntactic` | `project_adapted` | 运行期由 `rules/adapted/manifest.json` 治理（不预填 `script_sha256`） | 项目适配核对：如校验 Attention S8 `layer_configs` 与当前 ONNX Q/DQ 域一致（无 S8 Attention 时拒绝写入 S8 override，对照 `qat_deployment.md` L81–83）。 |
| `sem.stage.compile_config.preprocess_and_hw_review` | `stage` | `semantic` | `builtin` | `confirmation_policy: human_on_warning`；关联通用 Rubric：`sem.builtin.eval_protocol_consistency`（专属 Rubric: `rubrics/sem.stage.compile_config.preprocess_and_hw_review.yaml`） | 核对 `input_processors`（layout/dtype/mean/std）与 `S0` 评估口径一致、以及 `target_hardware`/`npu_mode` 符合部署需求；检出预处理或硬件目标差异告警时触发 `stage.confirm`。 |

- **`on_fail[]` 要点**：`syn.builtin.pulsar2_config_schema` 单步拒收原地重提；段末节点名或绑定错误 → `S7` `retry` 从当前 ONNX 重生成；`syn.adapted.compile_config.layer_override_check` 按 `priority` 分流——`symptom_match: missing_regional_config`（`S2` 未配置目标 regional）→ `rollback` `quant_config_design`（`S2`），其余（`S5` 导出图 Q/DQ 域异常）→ `rollback` `quant_onnx_export`（`S5`）。

---

### 3.9 `pulsar2_compile`（`S8` / `external`）：Pulsar2 工具链编译（生成 `.axmodel`）

- **阶段元数据**：`stage_id: pulsar2_compile` | `alias: S8` | `stage_kind: external` | `external_intake_supported: true` | `prompt_template_ref: tmpl.pulsar2_compile.v1` | 上游准入：`compile_config` gate 通过（`delivery >= core_delivered`；即使 run 已封顶为 `completed + core_delivered`，仍可随时经 `stage.enter("pulsar2_compile", execution_mode="local" | "external_intake")` 激活补跑）。
- **`subflows[]` 与 `task_groups[]`**：

| 序号 | `step_id` | `exec_mode` | `handler_id` | `skip_on_external_intake` | `task_group_id` | 执行边界与动作说明 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `s8_check_pulsar2_env` | `op` | `axq.op.probe_pulsar2_env` | `false` | *(内置首步)* | 读取 `Attempt.execution_mode`：① `"local"` 模式下探测本机 `pulsar2 version >= 3.4`——若可用则推进至本地编译 `job`；若缺失且无外部产物，则**不启动 `job`** 并将本段置为 `StageState.EXTERNAL_PENDING`（允许 run 封顶 `completed + core_delivered`，后续可随时再 `stage.enter`）；② `"external_intake"` 模式下记录离线导入声明，放行引擎跳过本地 `job`。 |
| 2 | `s8_run_pulsar2_build_job` | `job` | `axq.job.run_pulsar2_build` | **`true`** | *(异步作业)* | `depends_on: [s8_check_pulsar2_env]`。`"local"` 模式下脱离会话执行 `pulsar2 build --input <quant_onnx_slim> --config <pulsar2_config> --output_dir <out>`（4bit 按需追加 `--target_hardware`）；在 `Attempt.execution_mode == "external_intake"` 下由引擎自动标为 **`skipped_external`**，直接满足下游依赖并解锁第 3 步。 |
| 3 | `s8_ingest_and_analyze_compile_log` | `agent` | `null` | `false` | `tg_s8_compile_review` | `depends_on: [s8_check_pulsar2_env, s8_run_pulsar2_build_job]`（当第 2 步为 `completed` 或 `skipped_external` 时均自动解锁）。Agent 登记编译生成的 `compiled.axmodel`、编译日志、实际 `pulsar2 version` 输出与可选 `NPUBackend` PerLayer 精度分析报告；重点检查日志是否插入意外的跨量化域 requant 或丢失输出张量名（对照 `qat_deployment.md` L201、L214–217）。 |
| 4 | `s8_verify_axmodel_bundle` | `op` | `axq.op.verify_axmodel_bundle` | `false` | *(内置断点)* | `depends_on: [s8_ingest_and_analyze_compile_log]`。无论 `"local"` 还是 `"external_intake"` 均走同一核验链：复算 `compiled.axmodel`、输入 ONNX/配置与编译日志 SHA-256，校验 `pulsar2_version >= 3.4` 及 `s7_artifact_binding_id`，重算并签发 `s8_artifact_binding_id`（写入 `EvidenceRef.binding_id`），接回同一套 `stage.check`。 |

- **真实产物清单与绑定**：

| `evidence_id` | 产物文件 / 内容 | `kind` | `storage_mode` | 绑定约束与源码参照 |
| --- | --- | --- | --- | --- |
| `ev_s8_build_manifest` | `pulsar2_build_manifest.json`（`pulsar2_version` 与 commit、`execution_mode: local\|external_intake`、完整命令、`s7_artifact_binding_id`、`compiled_axmodel_sha256`） | `build_manifest` | `inline` | 绑定 `S7`；参照 `QAT.axera/pulsar2/README.md` L7–19 |
| `ev_s8_compiled_axmodel` | `compiled_axmodel.ref.json`（`compiled.axmodel` 路径、字节数与 `compiled_axmodel_sha256`） | `axmodel_binary` | `external_ref` | `EvidenceRef.binding_id = s8_artifact_binding_id`，供 `S9` 执行两步精确核验 |
| `ev_s8_build_log` | `pulsar2_build_log.ref.json`（完整编译日志引用） | `raw_log` | `external_ref` | 审查意外 requant 与编译器告警 |
| `ev_s8_per_layer_sim` | `per_layer_sim_report.json`（可选：`precision_analysis: true` / `NPUBackend` 逐层相似度报告） | `sim_report` | `inline`（大文件转 `external_ref`） | 参照 `QAT.Ultralytics/axera-npu/config_*.json` L42–44 |

- **挂载规则 `rules[]`**：

| `rule_id` | `scope` (`step_ids`) | `rule_level` | `rule_origin` | `handler_id` / `confirmation_policy` & 关联 Rubric | 判定依据与语义 |
| --- | --- | --- | --- | --- | --- |
| `syn.builtin.external_artifact_integrity` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.external_artifact_integrity`（`params: {min_pulsar2_version: "3.4", require_axmodel_nonempty: true}`） | 校验记录的 `pulsar2_version >= 3.4`（支持 `QuantONNX` QDQ 直接编译），并复算 `compiled.axmodel` 非空且磁盘 SHA-256 匹配；外部回传缺文件判 `undetermined`，哈希漂移标 `freshness=stale` + `integrity=dirty`。 |
| `syn.builtin.artifact_binding_match` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.artifact_binding_match`（`params: {level: s8_compile}`） | **两步精确核验**：① 复算编译所用 ONNX/配置哈希与输出 `compiled.axmodel` SHA-256 匹配清单登记值；② 用同一输入元组 `(s7_artifact_binding_id, compiled_axmodel_sha256, pulsar2_version)` 重算复合 `binding_id`，精确匹配 `ev_s8_compiled_axmodel.binding_id`（`s8_artifact_binding_id`）。 |
| `syn.adapted.pulsar2_compile.compile_log_lint` | `stage` | `syntactic` | `project_adapted` | 运行期由 `rules/adapted/manifest.json` 治理（不预填 `script_sha256`） | 解析目标工具链日志，核查无编译错误、无非预期跨量化域 requant 告警。 |
| `sem.stage.pulsar2_compile.compile_sim_quality` | `stage` | `semantic` | `builtin` | `confirmation_policy: human_on_warning`（`execution_mode == "external_intake"` 时强制提升为 `always_human`）；关联通用 Rubric：`sem.builtin.accuracy_target_acceptance`（专属 Rubric: `rubrics/sem.stage.pulsar2_compile.compile_sim_quality.yaml`） | 复核 `NPUBackend` 逐层相似度与编译告警；`external_intake` 模式下强制经人工 `stage.confirm` 确认外部编译来源、版本与环境一致性。 |

- **`on_fail[]` 要点**（按 `priority` 升序首匹配，完整映射见 §5.1）：版本 `< 3.4` 或产物绑定失配 → `S8` `retry`；节点名找不到 / `input_processors` 错 → `rollback` `compile_config`（`S7`）；缺 `DequantizeLinear` / QDQ 错误 → `rollback` `quant_onnx_export`（`S5`）；非预期跨量化域 requant → `rollback` `quant_config_design`（`S2`）。

---

### 3.10 `board_eval`（`S9` / `external`）：板端精度与时延实测验收

- **阶段元数据**：`stage_id: board_eval` | `alias: S9` | `stage_kind: external` | `external_intake_supported: true` | `prompt_template_ref: tmpl.board_eval.v1` | 上游准入：`pulsar2_compile` gate 通过，具备 `compiled_axmodel.ref.json` 与 `s8_artifact_binding_id`。**本段通过且经人工最终 `stage.confirm` 后，`SFLContext.delivery` 从 `core_delivered` 升级为 `e2e_verified`**。
- **`subflows[]` 与 `task_groups[]`**：

| 序号 | `step_id` | `exec_mode` | `handler_id` | `skip_on_external_intake` | `task_group_id` | 执行边界与动作说明 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `s9_probe_board_env` | `op` | `axq.op.probe_board_env` | `false` | *(内置首步)* | 读取 `Attempt.execution_mode`：① `"local"` 模式下探测板端远端执行通道可达性——若不可达且无离线产物，则**不启动 `job`** 并标 `StageState.EXTERNAL_PENDING`（保持 `core_delivered` 待续跑）；② `"external_intake"` 模式下记录外部板测导入模式并推进。 |
| 2 | `s9_prepare_board_eval` | `agent` | `null` | `false` | `tg_s9_board_exec` | `depends_on: [s9_probe_board_env]`。`"local"` 模式下 Agent 准备板端同口径评估命令（对照 `QAT.Ultralytics/axera-npu/run_yolo_detect.py --runtime axengine` 或 `QAT.Ultralytics.YOLOv5/compile/val_on_board.py`，固定 `--head-type`/阈值/分辨率与 `S0`/`S5` 一致）与时延基准命令（`ax_run_model -w 10 -r 100 -m compiled.axmodel`）；`"external_intake"` 模式下 Agent 直接提交离线板测采集的 `board_env_manifest.json`、精度/时延报告与预测文件引用。 |
| 3 | `s9_run_board_eval_job` | `job` | `axq.job.run_board_eval` | **`true`** | *(异步作业)* | `depends_on: [s9_prepare_board_eval]`。`"local"` 模式下由 MCP 调度异步作业执行全量板端精度与时延测试；在 `Attempt.execution_mode == "external_intake"` 下由引擎自动标为 **`skipped_external`**，直接解锁第 4 步核验。 |
| 4 | `s9_verify_board_bundle` | `op` | `axq.op.verify_board_eval_bundle` | `false` | *(内置断点)* | `depends_on: [s9_prepare_board_eval, s9_run_board_eval_job]`。对 `"local"` 与 `"external_intake"` 执行同一套两步核验：① 复算板端实测物理 `.axmodel` 的 SHA-256 精确匹配 `S8` 清单 `compiled_axmodel_sha256`；② 用同一输入元组重算复合 `binding_id` 精确匹配 `s8_artifact_binding_id`（校验 `EvidenceRef.binding_id`）；同时核验 `eval_binding_id` 匹配 `S0`/`S5`、板端环境/时延字段完整及 `board_predictions` 哈希一致。 |
| 5 | `s9_summarize_e2e_acceptance` | `agent` | `null` | `false` | `tg_s9_final_signoff` | `depends_on: [s9_verify_board_bundle]`。Agent 汇总五级全链路对照表（`S0` FP32 → `S3` PTQ [若 `S3` 经豁免跳过则跳过 PTQ 差值并记录 `ptq_baseline: "skipped_by_waiver"`] → `S4` QAT `convert_pt2e` → `S5` QuantONNX ORT → `S9` AXModel 板端精度与时延），对任何 ORT→AXModel 偏差定位到层/算子并输出最终验收报告 `e2e_acceptance_summary.json`。 |

- **真实产物清单与绑定**：

| `evidence_id` | 产物文件 / 内容 | `kind` | `storage_mode` | 绑定约束与源码参照 |
| --- | --- | --- | --- | --- |
| `ev_s9_board_env` | `board_env_manifest.json`（芯片型号如 `AX650N`/`AX620E`、`axengine` 版本、`npu_mode`、`execution_mode`、驱动/系统摘要） | `env_manifest` | `inline` | 参照 `QAT.Ultralytics` `qat_deployment.md` L203–207 |
| `ev_s9_board_accuracy` | `board_accuracy_report.json`（全量验证集指标、ORT vs AXModel 差值、FP32 vs AXModel 差值、评估命令、实测 `.axmodel` SHA-256） | `metric_report` | `inline` | `EvidenceRef.binding_id = s8_artifact_binding_id`，强制绑定 `eval_binding_id` |
| `ev_s9_board_latency` | `board_latency_report.json`（`ax_run_model` 参数 `-w`/`-r`、输入尺寸、均值/P95/最小/最大时延 ms） | `latency_report` | `inline` | `EvidenceRef.binding_id = s8_artifact_binding_id` |
| `ev_s9_board_predictions` | `board_predictions.ref.json`（板端全量预测 JSON/输出文件引用） | `prediction_dump` | `external_ref` | 支持离线复算指标与 ORT 预测逐图 diff |
| `ev_s9_e2e_summary` | `e2e_acceptance_summary.json`（`S0`/`S3`[或 `ptq_baseline: skipped_by_waiver`]/`S4`/`S5`/`S9` 五级精度+时延汇总与偏差归因） | `acceptance_summary` | `inline` | 消费 `S3` `ev_s3_ptq_metrics`（若未豁免）作为对比指标报告依赖；人工最终验收 `stage.confirm` 依据 |

- **挂载规则 `rules[]`**：

| `rule_id` | `scope` (`step_ids`) | `rule_level` | `rule_origin` | `handler_id` / `confirmation_policy` & 关联 Rubric | 判定依据与语义 |
| --- | --- | --- | --- | --- | --- |
| `syn.builtin.artifact_binding_match` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.artifact_binding_match`（`params: {level: s9_board_eval}`） | **两步精确绑定核验**：① 复算板端实测物理 `.axmodel` 的 SHA-256 精确匹配 `S8` 清单 `ev_s8_compiled_axmodel.sha256`（`compiled_axmodel_sha256`）；② 以相同输入元组 `(s7_artifact_binding_id, compiled_axmodel_sha256, pulsar2_version)` 重算复合 `binding_id`，精确匹配 `S8` 落盘在 `EvidenceRef.binding_id` 的 `s8_artifact_binding_id`，并核验 `eval_binding_id` 严格等于 `S0`。 |
| `syn.builtin.external_artifact_integrity` | `stage` | `syntactic` | `builtin` | `handler_id: axq.rule.external_artifact_integrity`（`params: {check_latency_fields: true, require_warmup_gt_0: true, require_repeat_gt_0: true}`） | 校验 `warmup > 0`、`repeat > 0`、输入尺寸与 `npu_mode` 非空、时延与精度数值有限正数，且 `board_predictions.ref.json` 磁盘 SHA-256 一致。 |
| `syn.adapted.board_eval.eval_parser` | `stage` | `syntactic` | `project_adapted` | 运行期由 `rules/adapted/manifest.json` 治理（不预填 `script_sha256`） | 校验项目板端评测脚本输出与 `board_predictions.ref.json` 复算指标一致，且未使用 `onnxruntime` 冒充 `axengine`（对照 `run_yolo_detect.py` L26–51）。 |
| `sem.builtin.eval_protocol_consistency` | `stage` | `semantic` | `builtin` | `confirmation_policy: human_on_warning`（`execution_mode == "external_intake"` 时提升为 `always_human`）；Rubric: `rubrics/sem.builtin.eval_protocol_consistency.yaml` | 复核板端评估数据集、分辨率、前/后处理契约（如 `--head-type`、阈值）与 `S0`/`S5` 完全一致，外部板测来源可审计。 |
| `sem.builtin.accuracy_target_acceptance` | `stage` | `semantic` | `builtin` | `confirmation_policy: always_human`（`params: {mode: e2e_board_acceptance}`）；Rubric: `rubrics/sem.builtin.accuracy_target_acceptance.yaml` | **强制人工 `stage.confirm`**：审阅 `e2e_acceptance_summary.json`（含 `S3` PTQ 对比列或 `ptq_baseline: skipped_by_waiver` 标注），确认板端精度（相对 ORT 无异常偏差、相对 FP32 满足业务阈值）与板端时延预算均达标；签认后 `SFLContext.delivery` 升级为 `e2e_verified`。 |

- **`on_fail[]` 要点**（按 `priority` 升序首匹配，完整映射见 §5.1）：后处理/输出名错配或 `axengine` 误用 → `S9` `retry` 重测（绝不修改 QAT checkpoint 加载或人为扩大输出范围掩盖问题，对照 `qat_deployment.md` L209–210）；编译产物/版本异常 → `rollback` `pulsar2_compile`（`S8`）；`NPUBackend` 定位预处理或 `layer_configs` 偏差 → `rollback` `compile_config`（`S7`）；训练未收敛 → `rollback` `qat_training`（`S4`）；时延超预算或位宽策略导致精度不达目标 → `rollback` `quant_config_design`（`S2`）。

---

## 4. 代表性阶段完整声明式 YAML `StageSpec` 样例【设计提议】

以下以 **`quant_onnx_export`（`S5`）** 作为完整代表性声明式 YAML `StageSpec` 样例。选择 `S5` 是因为该段同时覆盖全部三种 `exec_mode`（`agent`、`job`、`op`）、多 `task_group` 切分、显式步骤依赖边 `depends_on[]`、`inline` 与 `external_ref` 双产物模式、`checkpoints[].required_evidence_ids[]` 精确必选 ID 校验（杜绝可选 `ev_s5_quant_onnx_raw` 冒充必选 `ev_s5_quant_onnx_slim`）、两步 `artifact_binding_match`、`syn.builtin.*` / `syn.adapted.<stage_id>.*` / `sem.builtin.*` 规则命名空间，以及按 `priority` 升序首匹配的 `on_fail[]` 路由。全部键名与类型 **100% 严格兼容 `01_axera-qat-mcp_sfl-engine.md` §2.2 的 Pydantic v2 `StrictModel`（`extra="forbid"`）与 [00_axera-qat-mcp_overview.md](00_axera-qat-mcp_overview.md) §5.1 v1 冻结对象约定**。

```yaml
# Package default spec: axera_qat_mcp/specs/default/quant_onnx_export.yaml
stage_id: quant_onnx_export
alias: S5
stage_kind: core
spec_version: "1.0.0"
title: "PT2E Conversion, QuantONNX Export & ORT Parity"
description: "Convert selected PT2E QAT checkpoint, export opset-21 QuantONNX with graph fixes, and verify PyTorch-vs-ORT parity."
external_intake_supported: false
required_doc_ids:
  - kb.stage.quant-onnx-export
  - kb.pitfall.qdq-requant-and-bn
  - kb.pitfall.int4-export-dtype-fix
prompt_template_ref: "tmpl.quant_onnx_export.v1"
requires_external_tools: []

subflows:
  - step_id: s5_prepare_export_spec
    title: "Prepare QuantONNX export manifest and lineage bindings"
    exec_mode: agent
    handler_id: null
    task_group_id: tg_s5_export_setup
    inputs:
      - ev_s0_eval_protocol
      - ev_s2_quant_config
      - ev_s4_best_ckpt
    outputs:
      - ev_s5_export_manifest
    depends_on: []
    expected_artifacts:
      - export_manifest
    step_rule_ids:
      - syn.builtin.export_manifest_binding
    acceptance_criteria:
      - "Export manifest pins exact S2 config_binding_id, S4 qat_ckpt_sha256, and S0 eval_binding_id."
      - "opset_version >= 21 is locked when int16 Q/DQ is present; wrapper and post-process flags are explicit."
    skip_on_external_intake: false
    retryable: true
    timeout_sec: null

  - step_id: s5_run_export_and_ort_job
    title: "Run detached PT2E convert_pt2e, dynamo export, graph fixes, and ORT eval"
    exec_mode: job
    handler_id: axq.job.run_onnx_export
    task_group_id: null
    inputs:
      - ev_s5_export_manifest
      - ev_s4_best_ckpt
      - ev_s2_quant_config
    outputs:
      - ev_s5_quant_onnx_raw
      - ev_s5_quant_onnx_slim
    depends_on:
      - s5_prepare_export_spec
    expected_artifacts:
      - onnx_model
    step_rule_ids: []
    acceptance_criteria:
      - "Job terminates in succeeded state and outputs non-empty *_slim.onnx with valid sha256."
    skip_on_external_intake: false
    retryable: true
    timeout_sec: 7200

  - step_id: s5_inspect_quant_onnx
    title: "Inspect QuantONNX structure, recompute sha256, and mint s5_artifact_binding_id"
    exec_mode: op
    handler_id: axq.op.inspect_quant_onnx
    task_group_id: null
    inputs:
      - ev_s5_export_manifest
      - ev_s5_quant_onnx_slim
    outputs:
      - ev_s5_onnx_inspect
    depends_on:
      - s5_prepare_export_spec
      - s5_run_export_and_ort_job
    expected_artifacts:
      - inspect_report
    step_rule_ids: []
    acceptance_criteria:
      - "onnx.checker succeeds, opset/QDQ/BN/4bit stats are recorded, and s5_artifact_binding_id is persisted."
    skip_on_external_intake: false
    retryable: true
    timeout_sec: 120

  - step_id: s5_verify_pt2e_ort_parity
    title: "Verify PyTorch convert_pt2e vs QuantONNX ORT numerical and metric parity"
    exec_mode: agent
    handler_id: null
    task_group_id: tg_s5_parity_review
    inputs:
      - ev_s5_export_manifest
      - ev_s5_onnx_inspect
      - ev_s4_ckpt_selection
      - ev_s0_eval_protocol
    outputs:
      - ev_s5_ort_parity
    depends_on:
      - s5_prepare_export_spec
      - s5_run_export_and_ort_job
      - s5_inspect_quant_onnx
    expected_artifacts:
      - parity_report
    step_rule_ids: []
    acceptance_criteria:
      - "Report includes fixed-input cosine/max_abs_diff and full validation metric delta under S0 eval_binding_id."
    skip_on_external_intake: false
    retryable: true
    timeout_sec: null

task_groups:
  - task_group_id: tg_s5_export_setup
    title: "QuantONNX Export Parameter Lock"
    goal: "Freeze deterministic QuantONNX export parameters bound to S2 quant_config and S4 selected checkpoint."
    step_ids:
      - s5_prepare_export_spec
    shared_constraints:
      - "Reuse exact S2 quant_config_sha256 and S4 qat_ckpt_sha256; never mix profiles."
      - "Use opset_version >= 21 when int16 Q/DQ is present; enable 4bit packing or Split/Reshape alignment as required."
      - "Preserve task output contract defined in S0 float_eval_protocol.json."

  - task_group_id: tg_s5_parity_review
    title: "PyTorch-vs-ORT Parity Review"
    goal: "Confirm numerical and dataset-level accuracy parity between PyTorch convert_pt2e and exported QuantONNX under ORT."
    step_ids:
      - s5_verify_pt2e_ort_parity
    shared_constraints:
      - "Evaluate ORT strictly under S0 eval_binding_id (same dataset split, resize/letterbox, decode, thresholds)."
      - "Report both tensor-level diff and full validation metric delta against S4 convert_pt2e and S0 FP32."

checkpoints:
  - checkpoint_id: quant_onnx_export
    description: "Single exit gate for S5 QuantONNX structural integrity, two-step binding consistency, and ORT parity."
    required_evidence_ids:
      - ev_s5_export_manifest
      - ev_s5_quant_onnx_slim
      - ev_s5_onnx_inspect
      - ev_s5_ort_parity
    rule_ids:
      - syn.builtin.export_manifest_binding
      - syn.builtin.onnx_checker_load
      - syn.builtin.ort_cpu_session
      - syn.builtin.onnx_qdq_structure
      - syn.builtin.artifact_binding_match
      - syn.adapted.quant_onnx_export.onnx_contract
      - sem.builtin.accuracy_target_acceptance

artifacts:
  - evidence_id: ev_s5_export_manifest
    kind: export_manifest
    path_pattern: "export_manifest.json"
    storage_mode: inline
    required: true
    produced_by: s5_prepare_export_spec
    consumed_by_stages: []
    binding_fields:
      - config_binding_id
      - qat_ckpt_sha256
      - eval_binding_id
    mints_binding: null

  - evidence_id: ev_s5_quant_onnx_raw
    kind: onnx_model
    path_pattern: "quant_onnx_raw.ref.json"
    storage_mode: external_ref
    required: false
    produced_by: s5_run_export_and_ort_job
    consumed_by_stages: []
    binding_fields: []
    mints_binding: null

  - evidence_id: ev_s5_quant_onnx_slim
    kind: onnx_model
    path_pattern: "quant_onnx_slim.ref.json"
    storage_mode: external_ref
    required: true
    produced_by: s5_run_export_and_ort_job
    consumed_by_stages:
      - qdq_compliance
      - compile_config
      - pulsar2_compile
    binding_fields:
      - config_binding_id
      - qat_ckpt_sha256
      - quant_onnx_slim_sha256
      - opset_version
    mints_binding: s5_artifact_binding_id

  - evidence_id: ev_s5_onnx_inspect
    kind: inspect_report
    path_pattern: "onnx_inspect_report.json"
    storage_mode: inline
    required: true
    produced_by: s5_inspect_quant_onnx
    consumed_by_stages:
      - qdq_compliance
    binding_fields:
      - quant_onnx_slim_sha256
      - s5_artifact_binding_id
    mints_binding: null

  - evidence_id: ev_s5_ort_parity
    kind: parity_report
    path_pattern: "ort_parity_report.json"
    storage_mode: inline
    required: true
    produced_by: s5_verify_pt2e_ort_parity
    consumed_by_stages:
      - board_eval
    binding_fields:
      - eval_binding_id
      - s5_artifact_binding_id
    mints_binding: null

rules:
  - rule_id: syn.builtin.export_manifest_binding
    rule_level: syntactic
    rule_origin: builtin
    scope: step
    step_ids:
      - s5_prepare_export_spec
    handler_id: axq.rule.export_manifest_binding
    impl_version: "1.0.0"
    required: true
    params: {}
    timeout_sec: 15
    required_evidence_ids:
      - ev_s5_export_manifest
    kb_error_code: GATE_SYNTACTIC_FAILED
    description: "Verify export manifest pins exact S2 config_binding_id, S4 qat_ckpt_sha256, and S0 eval_binding_id."

  - rule_id: syn.builtin.onnx_checker_load
    rule_level: syntactic
    rule_origin: builtin
    scope: stage
    step_ids: []
    handler_id: axq.rule.onnx_checker_load
    impl_version: "1.0.0"
    required: true
    params:
      isolate_subprocess: true
    timeout_sec: 60
    required_evidence_ids:
      - ev_s5_quant_onnx_slim
    kb_error_code: GATE_SYNTACTIC_FAILED
    description: "Load quant_onnx_slim and run onnx.checker.check_model in an isolated subprocess."

  - rule_id: syn.builtin.ort_cpu_session
    rule_level: syntactic
    rule_origin: builtin
    scope: stage
    step_ids: []
    handler_id: axq.rule.ort_cpu_session
    impl_version: "1.0.0"
    required: true
    params:
      providers:
        - CPUExecutionProvider
    timeout_sec: 60
    required_evidence_ids:
      - ev_s5_quant_onnx_slim
      - ev_s5_export_manifest
    kb_error_code: ENV_VERSION_INCOMPATIBLE
    description: "Confirm quant_onnx_slim loads cleanly under ORT CPUExecutionProvider and matches I/O tensor names."

  - rule_id: syn.builtin.onnx_qdq_structure
    rule_level: syntactic
    rule_origin: builtin
    scope: stage
    step_ids: []
    handler_id: axq.rule.onnx_qdq_structure
    impl_version: "1.0.0"
    required: true
    params:
      min_opset_for_int16: 21
      expect_bn: 0
      expect_requant: 0
      require_packed_4bit: true
    timeout_sec: 60
    required_evidence_ids:
      - ev_s5_quant_onnx_slim
      - ev_s5_onnx_inspect
    kb_error_code: GATE_SYNTACTIC_FAILED
    description: "Verify opset>=21 for int16 Q/DQ, paired Q/DQ nodes, packed INT4/UINT4 weights, and BN/requant counts."

  - rule_id: syn.builtin.artifact_binding_match
    rule_level: syntactic
    rule_origin: builtin
    scope: stage
    step_ids: []
    handler_id: axq.rule.artifact_binding_match
    impl_version: "1.0.0"
    required: true
    params:
      level: s5_export
    timeout_sec: 30
    required_evidence_ids:
      - ev_s5_quant_onnx_slim
      - ev_s5_onnx_inspect
      - ev_s5_ort_parity
    kb_error_code: EVIDENCE_HASH_MISMATCH
    description: "Two-step check: (1) recompute physical quant_onnx_slim sha256 == registered quant_onnx_slim_sha256; (2) recompute composite binding_id from canonical tuple == EvidenceRef.binding_id (s5_artifact_binding_id)."

  - rule_id: syn.adapted.quant_onnx_export.onnx_contract
    rule_level: syntactic
    rule_origin: project_adapted
    scope: stage
    step_ids: []
    handler_id: null
    required: true
    params:
      expect_bn: 0
      expect_requant: 0
    timeout_sec: 30
    required_evidence_ids:
      - ev_s5_quant_onnx_slim
      - ev_s5_onnx_inspect
    kb_error_code: GATE_SYNTACTIC_FAILED
    description: "Project-adapted ONNX contract check (e.g. Attention S8 domain, Split->Reshape alignment, task output contract); script path, script_sha256, and approval_status are governed at runtime by rules/adapted/manifest.json."

  - rule_id: sem.builtin.accuracy_target_acceptance
    rule_level: semantic
    rule_origin: builtin
    scope: stage
    step_ids: []
    handler_id: null
    impl_version: "1.0.0"
    required: true
    confirmation_policy: auto_if_metrics_pass
    params:
      mode: pt2e_ort_parity
    timeout_sec: 30
    required_evidence_ids:
      - ev_s5_ort_parity
      - ev_s5_onnx_inspect
    rubric_ref: "rubrics/sem.builtin.accuracy_target_acceptance.yaml"
    kb_error_code: GATE_WAIVER_REQUIRED
    description: "Verify PyTorch convert_pt2e vs QuantONNX ORT numerical and metric parity within target tolerance; trigger human stage.confirm on borderline delta."

# Note: Single-step syntactic rejections (e.g. syn.builtin.export_manifest_binding on s5_prepare_export_spec)
# are rejected directly by stage.submit_step (ok=false, revision unchanged, in-place resubmit in current aNN)
# and NEVER route through stage.update or on_fail[].
# Below routes apply strictly to stage.check verdicts and are evaluated in ascending priority order (first match wins).
on_fail:
  - rule_id: syn.builtin.onnx_checker_load
    priority: 10
    symptom_match: graph_structure_incompatible
    recommended_action: rollback
    target_stage_id: quantizability_audit
    reason_template: "Underlying model graph blocks clean ONNX export ({finding_summary}); apply graph rewrite in S1."

  - rule_id: syn.builtin.onnx_checker_load
    priority: 20
    symptom_match: null
    recommended_action: retry
    target_stage_id: null
    reason_template: "ONNX load or onnx.checker failed ({finding_summary}); fix export wrapper or opset and re-export in S5."

  - rule_id: syn.builtin.ort_cpu_session
    priority: 30
    symptom_match: null
    recommended_action: retry
    target_stage_id: null
    reason_template: "ORT CPU session failed to load exported QuantONNX ({finding_summary}); verify opset>=21 and output contract in S5."

  - rule_id: syn.builtin.onnx_qdq_structure
    priority: 40
    symptom_match: null
    recommended_action: retry
    target_stage_id: null
    reason_template: "QDQ structure check failed (opset/4bit packing/BN/requant: {finding_summary}); fix export post-process passes in S5."

  - rule_id: syn.builtin.artifact_binding_match
    priority: 50
    symptom_match: null
    recommended_action: retry
    target_stage_id: null
    reason_template: "QuantONNX file sha256 or recomputed s5_artifact_binding_id mismatch ({finding_summary}); re-export from frozen S4 checkpoint and S2 config."

  - rule_id: syn.adapted.quant_onnx_export.onnx_contract
    priority: 60
    symptom_match: checkpoint_profile_mismatch
    recommended_action: rollback
    target_stage_id: qat_training
    reason_template: "Unexpected requant caused by checkpoint/config profile mismatch ({finding_summary}); re-select or re-train in S4."

  - rule_id: syn.adapted.quant_onnx_export.onnx_contract
    priority: 70
    symptom_match: quant_domain_defect
    recommended_action: rollback
    target_stage_id: quant_config_design
    reason_template: "Exported QDQ domain violates regional bitwidth strategy ({finding_summary}); revise S2 quant_config."

  - rule_id: syn.adapted.quant_onnx_export.onnx_contract
    priority: 80
    symptom_match: null
    recommended_action: retry
    target_stage_id: null
    reason_template: "Project ONNX contract failed due to export post-process ({finding_summary}); fix Split/Reshape alignment or BN folding in S5."

  - rule_id: sem.builtin.accuracy_target_acceptance
    priority: 90
    symptom_match: checkpoint_profile_mismatch
    recommended_action: rollback
    target_stage_id: qat_training
    reason_template: "PyTorch-vs-ORT parity failure traced to mismatched or corrupted checkpoint ({finding_summary}); re-select or re-train in S4."

  - rule_id: sem.builtin.accuracy_target_acceptance
    priority: 100
    symptom_match: quant_domain_defect
    recommended_action: rollback
    target_stage_id: quant_config_design
    reason_template: "PyTorch-vs-ORT parity gap traced to quantization domain strategy ({finding_summary}); adjust S2 quant_config."

  - rule_id: sem.builtin.accuracy_target_acceptance
    priority: 110
    symptom_match: graph_structure_incompatible
    recommended_action: rollback
    target_stage_id: quantizability_audit
    reason_template: "Exported subgraph diverges from PyTorch due to unrewritten model structure ({finding_summary}); rewrite in S1."

  - rule_id: sem.builtin.accuracy_target_acceptance
    priority: 120
    symptom_match: null
    recommended_action: retry
    target_stage_id: null
    reason_template: "ORT parity gap attributed to export wrapper or decode mismatch ({finding_summary}); fix export script and re-verify in S5."
```

> **规格加载与校验要点**：
> 1. **单步语法拒收不进 `on_fail[]`**：`scope: step` 规则（如 `syn.builtin.export_manifest_binding`）在 `stage.submit_step` 中执行；失败时直接返回 `ok=false` 与 `ErrorDetail(code="GATE_SYNTACTIC_FAILED", rule_id=..., kb_refs=...)`，不递增 `revision`、不新开 `aNN`，由 Agent 本地修正后原地重提，不经 `stage.update`；
> 2. **`depends_on[]` 显式边保证段内重跑传播**：当 Agent 在同一 `a01` 内以 `replace_accepted=true` 重交 `s5_prepare_export_spec` 修改导出清单时，引擎沿显式声明的 `depends_on` 边（加载器同时结合 `inputs[]`/`outputs[]` 自动补全并校验 DAG 无环）将 `s5_run_export_and_ort_job`、`s5_inspect_quant_onnx` 与 `s5_verify_pt2e_ort_parity` 全部标 `stale`，杜绝跳过重导直接复验；
> 3. **`required_evidence_ids[]` 精确身份门禁**：`checkpoints[0].required_evidence_ids` 精确列出 `ev_s5_quant_onnx_slim` 等 4 项必选 ID，即使可选产物 `ev_s5_quant_onnx_raw`（同为 `kind: onnx_model`）已落盘，也不会掩盖交付件缺失。

---

## 5. 失败路由、依赖失效矩阵与贯通场景走查【设计提议】

### 5.1 失败症状 / 规则失败 → `on_fail` 回退目标完整映射表（按 `priority` 首匹配无二义）

遵循架构原则“**回到最早产生该证据的阶段，而非机械退一步**”以及总览 §4.2 的重试粒度约定，下表列出 10 段全量失败映射。**单步语法拒收**由 `stage.submit_step` 直接原地拒收重提，不经 `stage.update`（表中标注 `priority: —`）；**段末 `stage.check` 失败路由**均给出唯一 `priority`（数字越小优先级越高，首匹配互斥）与精确 `symptom_match` 条件（`null` 表示同规则兜底），彻底消除多目标“或”二义性：

| 发生阶段 | `priority` | 触发 `rule_id` | 精确触发条件 / `symptom_match` | 典型根因（含源码线索） | 处置动作（`recommended_action` / 入口） | 唯一目标阶段（`target_stage_id`） | 是否新开 `aNN` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `S0` | — | `syn.builtin.eval_protocol_schema` / `syn.builtin.float_metrics_schema` | `scope: step` 单步提交校验失败 | 协议字段缺项、指标含 `NaN`/样本数 `<= 0` | `stage.submit_step` 原地拒收重提（非 `stage.update`） | `float_baseline` (`S0`) | 否 |
| `S0` | `10` | `syn.builtin.evidence_exists_and_hash` | 磁盘权重缺失（`verdict=undetermined`） | 浮点权重路径未就绪或暂不可读 | 补齐文件并 `stage.submit_step(replace_accepted=true)` 后重跑 `stage.check` | `float_baseline` (`S0`) | 否 |
| `S0` | `20` | `syn.builtin.evidence_exists_and_hash` / `syn.adapted.float_baseline.eval_runner_check` / `sem.builtin.eval_protocol_consistency` | 权重哈希漂移、评估脚本不一致或人工 `stage.confirm(fail)`（`symptom_match: null`） | 权重变更、脚本口径偏差或人工否决浮点基线 | `retry`（若 `dirty` 须先 `run.reconcile`） | `float_baseline` (`S0`) | 是 |
| `S1` | — | `syn.builtin.pt2e_export_succeeded` | `scope: step` `export_for_training` 探测失败 | 生成器表达式（如 `SPPF`）、动态控制流或历史 Eager Mode 仓 | 原地改写后重提，或改注册 `stage_kind: custom` | `quantizability_audit` (`S1`) | 否 |
| `S1` | `10` | `syn.builtin.no_unsupported_spec_ops` | `symptom_match: null`（出现 `AffineGrid`/`GRU`/`LSTM`） | 模型包含 `AXERA_QUANT_SPEC` 5.17 拒收算子 | `retry`（完成图替换） | `quantizability_audit` (`S1`) | 是 |
| `S1` | `20` | `sem.builtin.model_rewrite_acceptability` | `symptom_match: output_contract_changed` | 改写检测头/后处理导致与原 `S0` 解码契约不再一致 | `rollback` | `float_baseline` (`S0`) | 是 |
| `S1` | `30` | `sem.builtin.model_rewrite_acceptability` / `syn.builtin.fx_node_index_valid` / `syn.adapted.quantizability_audit.graph_probe` | `symptom_match: null` | 改写引入浮点精度退化、FX 索引失效或前向路由探测失败 | `retry` | `quantizability_audit` (`S1`) | 是 |
| `S2` | — | `syn.builtin.quant_config_schema` / `syn.builtin.quant_dtype_range` | `scope: step` 单步配置校验失败 | JSON 语法错误、扩展字段与后端不兼容、对称/非对称 `qmin/qmax` 越界 | `stage.submit_step` 原地拒收重提（非 `stage.update`） | `quant_config_design` (`S2`) | 否 |
| `S2` | `10` | `syn.builtin.quant_observer_and_module_type` | `symptom_match: untracked_model_rewrite`（模型定义/HEAD 与 `S1` 封存不一致） | 未回 `S1` 重封存 `fx_node_index.json` 导致节点名大面积漂移 | `rollback` | `quantizability_audit` (`S1`) | 是 |
| `S2` | `20` | `syn.builtin.quant_observer_and_module_type` | `symptom_match: null` | 节点名拼写错误、`module_type` 不在目标 `AXQuantizer.OPS` 或 observer 枚举非法 | `retry` | `quant_config_design` (`S2`) | 是 |
| `S2` | `30` | `syn.adapted.quant_config_design.prepare_dryrun_clean` / `sem.stage.quant_config_design.region_boundary_review` | `symptom_match: null` | `init_regional` 默认 S16 冲突、Conv-BN 间异常插点、混合精度边界不闭合 | `retry` | `quant_config_design` (`S2`) | 是 |
| `S3` | — | `syn.builtin.calib_eval_disjoint` | `scope: step` 校准/验证清单交集 `> 0` | 校准样本误取自评估集（`QAT.PaddleOCR` 教训） | `stage.submit_step` 原地拒收重选校准集（例外仅限 Human CLI `stage.waive`） | `ptq_baseline` (`S3`) | 否 |
| `S3` | `10` | `syn.builtin.calib_eval_disjoint` / `syn.builtin.artifact_binding_match` / `syn.builtin.metrics_finite_and_job_ok` / `syn.adapted.ptq_baseline.eval_check` / `sem.builtin.eval_protocol_consistency` | `symptom_match: null`（段末复核发现清单漂移、未跑 `convert_pt2e`、指标 `NaN` 或口径不一致） | 校准/评估执行异常、同源分布泄漏或绑定失配 | `retry` | `ptq_baseline` (`S3`) | 是 |
| `S3` | `20` | `sem.builtin.accuracy_target_acceptance` | `symptom_match: head_concat_scale_conflict` | 多尺度 Head 未拆除内部跨尺度 Concat（4.9× scale 冲突，`MODEL_CHANGES.md`） | `rollback` | `quantizability_audit` (`S1`) | 是 |
| `S3` | `30` | `sem.builtin.accuracy_target_acceptance` | `symptom_match: null`（PTQ 精度崩塌，如 mAP 趋近 0） | 敏感算子（SiLU/Attention/Head）位宽过窄或缺失 `share_qparam` | `rollback` | `quant_config_design` (`S2`) | 是 |
| `S4` | — | `syn.builtin.train_plan_binding` | `scope: step` 训练计划绑定校验失败 | 未绑定当前 `config_binding_id`、`S3` 豁免时误开热启动或热启动缺 `ev_s3_ptq_calib_state` 哈希 | `stage.submit_step` 原地拒收重提（非 `stage.update`） | `qat_training` (`S4`) | 否 |
| `S4` | `10` | `syn.builtin.metrics_finite_and_job_ok` / `syn.builtin.evidence_exists_and_hash` / `syn.adapted.qat_training.convert_eval_present` | `symptom_match: null` | 学习率过大发散/`NaN`、权重哈希异常或未执行 `convert_pt2e` 真实量化选型 | `retry` | `qat_training` (`S4`) | 是 |
| `S4` | `20` | `sem.builtin.accuracy_target_acceptance` | `symptom_match: arch_non_convergent` | 暴露网络结构级不可收敛算子根因 | `rollback` | `quantizability_audit` (`S1`) | 是 |
| `S4` | `30` | `sem.builtin.accuracy_target_acceptance` | `symptom_match: null`（充分训练后精度仍不达目标） | 混合精度区域过窄（需局部升 U16 或调整 Attention S8） | `rollback` | `quant_config_design` (`S2`) | 是 |
| `S5` | — | `syn.builtin.export_manifest_binding` | `scope: step` 导出清单绑定校验失败 | 导出清单引用的 `qat_ckpt_sha256` / `config_binding_id` / `eval_binding_id` 与上游不符 | `stage.submit_step` 原地拒收重提（非 `stage.update`） | `quant_onnx_export` (`S5`) | 否 |
| `S5` | `10` | `syn.builtin.onnx_checker_load` | `symptom_match: graph_structure_incompatible` | 模型图结构阻碍合法 ONNX 导出 | `rollback` | `quantizability_audit` (`S1`) | 是 |
| `S5` | `20`–`50` | `syn.builtin.onnx_checker_load` / `syn.builtin.ort_cpu_session` / `syn.builtin.onnx_qdq_structure` / `syn.builtin.artifact_binding_match` | `symptom_match: null` | 低 opset（18）致 int16 ORT 拒载、4bit 未打包、两步绑定失配 | `retry` | `quant_onnx_export` (`S5`) | 是 |
| `S5` | `60` | `syn.adapted.quant_onnx_export.onnx_contract` | `symptom_match: checkpoint_profile_mismatch` | checkpoint 与 `quant_config` profile 不一致引发大量 requant（`qat_deployment.md` L216） | `rollback` | `qat_training` (`S4`) | 是 |
| `S5` | `70` | `syn.adapted.quant_onnx_export.onnx_contract` | `symptom_match: quant_domain_defect` | 导出图实际量化域违背区域位宽策略 | `rollback` | `quant_config_design` (`S2`) | 是 |
| `S5` | `80` | `syn.adapted.quant_onnx_export.onnx_contract` | `symptom_match: null` | 未开 `--fix-split-reshape-quant` 或 BN 折叠不完整（`qat_deployment.md` L215） | `retry` | `quant_onnx_export` (`S5`) | 是 |
| `S5` | `90` / `100` / `110` / `120` | `sem.builtin.accuracy_target_acceptance` | `90`: `checkpoint_profile_mismatch`；`100`: `quant_domain_defect`；`110`: `graph_structure_incompatible`；`120`: `null` | 按 ORT 偏差归因精准分流至权重错配（`S4`）、量化域缺陷（`S2`）、图结构缺陷（`S1`）或导出/解码封装问题（`S5`） | `90`/`100`/`110`: `rollback`；`120`: `retry` | `90`: `qat_training` (`S4`)；`100`: `quant_config_design` (`S2`)；`110`: `quantizability_audit` (`S1`)；`120`: `quant_onnx_export` (`S5`) | 是 |
| `S6` | `10` | `syn.builtin.axera_quant_spec_verify` | `symptom_match: spec_rule_2_3_or_5_17` | 导出图残留非标准域或不支持算子（`AffineGrid`/`GRU`/`LSTM`） | `rollback` | `quantizability_audit` (`S1`) | 是 |
| `S6` | `20` | `syn.builtin.axera_quant_spec_verify` | `symptom_match: spec_rule_4_role_or_bitwidth` | `U4`/`S4` 奇偶通道违规、激活非 per-tensor 或位宽角色超规范 | `rollback` | `quant_config_design` (`S2`) | 是 |
| `S6` | `30` | `syn.builtin.axera_quant_spec_verify` / `syn.builtin.artifact_binding_match` / `syn.adapted.qdq_compliance.extra_qdq_lint` | `symptom_match: null`（`2.2` `Constant`/缺 `value_info`、`3.4`/`3.5` QDQ 结构错、`5.10` 被动传递断链） | 导出常量折叠、shape 推断或图修复 pass 不完整 | `rollback` | `quant_onnx_export` (`S5`) | 是 |
| `S6` | `40` | `sem.builtin.qdq_warning_disposition` | 人工 `stage.confirm(fail)` 且 `symptom_match: warn_config_bitwidth`（`3.2` ZP / `4` `bias_scale` 位宽根因） | 人工判定告警不可接受且根因在量化配置 | `rollback` | `quant_config_design` (`S2`) | 是 |
| `S6` | `50` | `sem.builtin.qdq_warning_disposition` | 人工 `stage.confirm(fail)` 且 `symptom_match: null`（`3.4` 配对漂移 / `5.11` Split 对齐根因） | 人工判定告警不可接受且需在导出图修复（注：`verdict=undetermined` 待人审时不走 `on_fail`，由 `stage.confirm(pass)` 留 `S6` 闭环） | `rollback` | `quant_onnx_export` (`S5`) | 是 |
| `S7` | — | `syn.builtin.pulsar2_config_schema` | `scope: step` 单步配置校验失败 | 误设 `model_type: "ONNX"`、JSON 语法错误或缺少必填段 | `stage.submit_step` 原地拒收重提（非 `stage.update`） | `compile_config` (`S7`) | 否 |
| `S7` | `10` | `syn.builtin.pulsar2_config_lint` / `syn.builtin.artifact_binding_match` / `sem.stage.compile_config.preprocess_and_hw_review` | `symptom_match: null` | 误复制历史实验 `layer_configs` 节点名、输入 ONNX 绑定过期、预处理或硬件目标错配 | `retry` | `compile_config` (`S7`) | 是 |
| `S7` | `20` | `syn.adapted.compile_config.layer_override_check` | `symptom_match: missing_regional_config`（核对 `ev_s2_quant_config` 确认未配目标 regional） | `S2` 未启用 Attention S8 regional 导致生成器拒写 S8 override | `rollback` | `quant_config_design` (`S2`) | 是 |
| `S7` | `30` | `syn.adapted.compile_config.layer_override_check` | `symptom_match: null`（`S2` 已配但 `S5` 导出图 Q/DQ 域错位） | 导出阶段丢失或改写预期量化域 | `rollback` | `quant_onnx_export` (`S5`) | 是 |
| `S8` | `10` | `syn.builtin.external_artifact_integrity` / `syn.builtin.artifact_binding_match` | `symptom_match: null`（`pulsar2 < 3.4`、`.axmodel` 缺损或两步绑定失配） | 工具链版本过低或编译输入与 `S7` 冻结产物不一致 | `retry`（升级工具链或用冻结 `S7` 产物重编） | `pulsar2_compile` (`S8`) | 是 |
| `S8` | `20` | `syn.adapted.pulsar2_compile.compile_log_lint` | `symptom_match: missing_node_name_or_input_proc` | 编译器报“节点名找不到”或 `input_processors` 参数错（`qat_deployment.md` L214） | `rollback` | `compile_config` (`S7`) | 是 |
| `S8` | `30` | `syn.adapted.pulsar2_compile.compile_log_lint` | `symptom_match: missing_dequant_or_qdq_error` | 编译器报缺 `DequantizeLinear` 或 QDQ 语义报错 | `rollback` | `quant_onnx_export` (`S5`) | 是 |
| `S8` | `40` | `syn.adapted.pulsar2_compile.compile_log_lint` | `symptom_match: cross_domain_requant` | 日志报大量非预期跨量化域 requant 且 `S7` 节点覆写正常 | `rollback` | `quant_config_design` (`S2`) | 是 |
| `S8` | `50` | `sem.stage.pulsar2_compile.compile_sim_quality` | `symptom_match: layer_override_mismatch` | `NPUBackend` 逐层偏差定位为 `layer_configs` 与 ONNX 域冲突 | `rollback` | `compile_config` (`S7`) | 是 |
| `S8` | `60` | `sem.stage.pulsar2_compile.compile_sim_quality` | `symptom_match: null` | 仿真精度骤降归因于量化位宽或区域策略 | `rollback` | `quant_config_design` (`S2`) | 是 |
| `S9` | `10` | `syn.builtin.artifact_binding_match` / `syn.builtin.external_artifact_integrity` / `syn.adapted.board_eval.eval_parser` / `sem.builtin.eval_protocol_consistency` | `symptom_match: null` | 上板 `.axmodel` 错位、未传 `--head-type`、误用 `onnxruntime` 冒充 `axengine`、时延参数缺项 | `retry` | `board_eval` (`S9`) | 是 |
| `S9` | `20` | `sem.builtin.accuracy_target_acceptance` | `symptom_match: compile_env_or_binary_mismatch` | `S7` 配置与 `S5` 吻合但 `.axmodel` 编译器版本或二进制产物异常导致 ORT→AXModel 掉点 | `rollback` | `pulsar2_compile` (`S8`) | 是 |
| `S9` | `30` | `sem.builtin.accuracy_target_acceptance` | `symptom_match: compile_preprocess_or_override_drift` | `NPUBackend` 逐层定位为 `input_processors` 或 `layer_configs` 编译配置偏差 | `rollback` | `compile_config` (`S7`) | 是 |
| `S9` | `40` | `sem.builtin.accuracy_target_acceptance` | `symptom_match: training_underconverged` | 板端时延达标且与 ORT 一致，但 QAT 训练未收敛导致精度不足 | `rollback` | `qat_training` (`S4`) | 是 |
| `S9` | `50` | `sem.builtin.accuracy_target_acceptance` | `symptom_match: null` | 板端时延超预算（如全局 U16 带宽过大），或充分训练后板端与 ORT 均因位宽预算不达目标 | `rollback` | `quant_config_design` (`S2`) | 是 |

### 5.2 上游变更与依赖失效（`stale`）传播矩阵

每次上游证据、源码基线、量化配置、内置规则实现或项目适配检查脚本发生实质变更时，引擎按如下依赖边传播 `stale`（历史 `aNN` 目录冻结保留，绝不覆写删除）。**核心区分原则**：① `S3` PTQ 基线明确分离**模型权重计算依赖**（仅 `use_ptq_warmstart=true`）与**对比指标报告依赖**（冷启动仍使引用 PTQ 差值的报告与确认单失效）；② **仅规则升级**（`builtin` `impl_version` / `params` / `rubric` 或 `project_adapted` 锁盘升级）**只标 `active_verdict_stale=true`、确认单与快照为 `stale`，不标未变动的物理证据为 `stale`**，允许直接对已结案 `aNN` 原地复验 `stage.check`；而**配置/产物变更**使物理证据与下游全部对象标 `stale`；③ **跨段回退 `rollback(target)` 使 `[target, current]` 区间（含 `target` 自身 `GateVerdict`）全部标 `stale`**。

```mermaid
flowchart LR
    C0["S0 Eval Protocol or Float Weight"] --> S1["S1 Audit"]
    C1["S1 Model Rewrite (repo_head_sha)"] --> S2["S2 Quant Config"]
    S1 --> S2
    C2["S2 Quant Config (quant_config_sha256)"] --> S3["S3 PTQ"]
    S2 --> S3
    S3 -->|"warmstart=true: weights and S5-S9"| S4["S4 QAT Train"]
    S3 -.->|"coldstart: delta report and confirm only"| S4
    S3 -.->|"coldstart: 5-level summary and confirm only"| S9["S9 Board Eval"]
    S2 --> S4
    S4 --> S5["S5 Export ONNX"]
    S5 --> S6["S6 QDQ Spec"]
    S5 --> S7["S7 Compile Config"]
    S6 --> S7
    S7 --> S8["S8 Pulsar2 Build"]
    S8 --> S9
    RB["Builtin Rule Upgrade (impl_version or rubric)"] -.->|"stale verdicts and snapshots, keep verified evidence"| S5
    RA["Adapted Script Upgrade (rsv1)"] -.->|"stale verdicts and snapshots, keep verified evidence"| S5
```

| 上游变更源（触发事件） | 对应变更指纹 | 直接失效（`stale`）的下游阶段 | 受影响证据与产物 | 受影响 Gate 与快照 | 特殊边界与恢复入口 |
| --- | --- | --- | --- | --- | --- |
| `S0` 浮点权重 / 数据集切片 / 评估口径变更 | `eval_binding_id` 或 `float_weight_sha256` | **`S0` 自身及 `S1`–`S9` 全部** | 全部下游指标、FX 图、配置、权重、ONNX、编译与板端证据 | `S0`–`S9` 全部 Gate、确认单与 Prompt/KB 快照标 `stale` | 唯一全局重置源；若仅更新文档注释不改变指纹则不失效 |
| `S1` 模型结构改写（新增提交） | `repo_head_sha` / `model_binding_id` / `fx_node_index` | **`S1` 自身及 `S2`–`S9`** | `S2` 节点名映射、`S3`–`S9` 全部训练/导出/编译/板端产物 | `S1` 自身与 `S2`–`S9` 全部 Gate、确认单与快照标 `stale`；`S1` 须重过 `sem.builtin.model_rewrite_acceptability` | 不使 `S0` 评估口径失效，但若改写改变输出契约则须先回退 `S0` |
| `S2` 量化配置变更（`global`/`regional`） | `quant_config_sha256` / `config_binding_id` | **`S2` 自身及 `S3`–`S9`** | `S3` PTQ 指标与校准态、`S4` QAT 权重、`S5`–`S9` 全部下游产物 | **`S2` 自身 `GateVerdict`** 及 `S3`–`S9` 全部 Gate、确认单与快照标 `stale` | `S0`、`S1` 保持有效，无需重做浮点基线与图审计 |
| `S3` PTQ 校准集 / 校准态或 PTQ 指标变更（**模型权重计算依赖 vs 对比指标报告依赖分离**） | `calib_manifest` / `ev_s3_ptq_calib_state` / `ev_s3_ptq_metrics` | ① **`use_ptq_warmstart=true`（热启动）**：`S3` 自身及 **`S4`–`S9` 全部**；<br>② **`use_ptq_warmstart=false`（冷启动）**：`S3` 自身及引用 PTQ 差值列的 **`S4` 选型报告与 `S9` 五级汇总** | ① 热启动：`S4` 权重及 `S5`–`S9` 全部物理产物与报告均标 `stale`；<br>② 冷启动：**仅 `S4` `ev_s4_ckpt_selection` 与 `S9` `ev_s9_e2e_summary` 标 `stale`**；`S4` 权重 `ev_s4_best_ckpt`、`S5` ONNX、`S6`–`S8` 产物及 `S9` 原始板测实测数据均保持 `verified` 无需重训/重导/重编/重测 | ① 热启动：`S4`–`S9` 全部 Gate/确认单/快照标 `stale`；<br>② 冷启动：仅 `S4`/`S9` 绑定 PTQ 差值的 `sem.builtin.accuracy_target_acceptance` 确认单、对应 `GateVerdict` 与依赖快照标 `stale` | 若 `S3` 经 Human CLI `stage.waive(skip_stage)` 豁免跳过，则 `S4` 强制冷启动，且 `S4`/`S9` 报告跳过 PTQ 差值项并记录 `ptq_baseline: "skipped_by_waiver"`，不存在 PTQ 报告依赖 |
| `S4` 重新训练或更换选中 checkpoint | `qat_ckpt_sha256` | **`S4` 自身及 `S5`–`S9`** | `S5` QuantONNX/ORT 对齐、`S6` 合规报告、`S7` 编译配置、`S8` `.axmodel`、`S9` 板端报告 | `S4` 自身及 `S5`–`S9` 全部 Gate、确认单与快照标 `stale` | `S0`–`S3` 保持有效；`S7` 节点名随 `S5` 重导可能变化，必须重算 |
| `S5` 导出脚本 / 修复 pass / QuantONNX 变更 | `quant_onnx_slim_sha256` / `s5_artifact_binding_id` | **`S5` 自身及 `S6`–`S9`** | `S6` 合规报告、`S7` `pulsar2_config` 节点映射、`S8` `.axmodel`、`S9` 板端报告 | `S5` 自身及 `S6`–`S9` 全部 Gate、确认单与快照标 `stale` | `S4` 训练权重保持有效，无需重训；段内替换 `ev_s5_export_manifest` 时沿 `depends_on` 失效导出/检查/对齐三步 |
| `S6` 仅更新告警人工处置结论（未改 ONNX） | `ev_s6_warning_triage` / `stage.confirm` | **无下游物理失效（仅刷新 `S6`）** | 不影响 `S5` ONNX 与下游已绑定产物 | 追加新 `S6` `GateVerdict` 并复位 `active_verdict_stale=false` | 若因修 `error` 改了导出或配置，实际回退点在 `S5`/`S2`/`S1` |
| `S7` Pulsar2 编译配置变更 | `pulsar2_config_sha256` / `s7_artifact_binding_id` | **`S7` 自身及 `S8`–`S9`** | `S8` `compiled.axmodel` 与日志、`S9` 板端精度与时延报告 | `S7` 自身及 `S8`–`S9` Gate、确认单与快照标 `stale` | `S0`–`S6` 全部保持有效 |
| `S8` Pulsar2 工具链版本升级或重编译 `.axmodel` | `compiled_axmodel_sha256` / `pulsar2_version` / `s8_artifact_binding_id` | **`S8` 自身及 `S9`** | `S9` 板端精度、时延与全链路验收汇总 | `S8` 自身及 `S9` Gate、确认单与快照标 `stale` | `S0`–`S7` 保持有效 |
| **`builtin` 规则升级（`impl_version` / `params` / `rubric` 变更，未改配置或产物）** | 阶段内容寻址 `rule_set_version`（`rsv1:<sha256[:16]>`） | **挂载该规则的阶段及后续已执行段的 Gate 与快照** | **未变动的物理证据全部保持 `verified`（不标 `stale`、不删除）** | 挂载段及下游段置 `active_verdict_stale=true`，关联确认单与 Prompt/KB 快照标 `stale` | **仅规则升级**：允许直接对已结案 `aNN`（如已结案的 `S5/a01`）原地执行只读复验 `stage.check` 追加新判定（复位 `active_verdict_stale=false`），无需新开 `aNN` 或重跑重计算作业；若新规则暴露缺陷需改产物，再走 `on_fail` 开 `aNN+1` |
| **`project_adapted` 检查脚本升级或锁盘（`rule.approve` / `rule.revoke`，未改配置或产物）** | `script_sha256` / `approval_status` → 递增 `rule_set_version`（`rsv1:<sha256[:16]>`） | **挂载该规则的阶段及后续已执行段的 Gate 与快照** | **未变动的物理证据全部保持 `verified`（不标 `stale`、不删除）** | 挂载段及下游段置 `active_verdict_stale=true`，旧确认单与 Prompt/KB 快照标 `stale` | 与 `builtin` 规则升级同属“仅规则升级”：允许直接对已结案 `aNN` 原地复验 `stage.check`；若系已锁盘脚本磁盘哈希漂移（篡改）则当次 `stage.check` 直接落盘 `fail` + `integrity=dirty` + 自动 `revoked`；若脚本变更伴随配置/产物修改则按对应上游产物行全量标 `stale` |

### 5.3 核心运行场景业务贯通走查（总览 §5.5 场景 #1 与场景 #4）

#### 场景 #1：缺证 / 待人审分支（以 `S5 quant_onnx_export` 与 `S6 qdq_compliance` 为例）

1. **分支 A（区分“必选步骤未完成”与“已完成步骤证据缺失/损坏”，以 `S5` 为例，严格对齐 `01` §4.2）**：
   - **子情形 A1（必选步骤尚未完成 → `stage.check` 直接拒收，不产 `GateVerdict`、不递增 `revision`）**：Agent 在 `S5/a01` 完成了导出作业与 `s5_inspect_quant_onnx`（已登记 `ev_s5_quant_onnx_slim` 与 `ev_s5_onnx_inspect`），但**尚未提交必选步骤 `s5_verify_pt2e_ort_parity`** 即调用 `stage.check`。引擎校验 `StageSpec.subflows[]` 前置条件发现存在未完成的必选前序步骤，**直接拒绝调用**，返回 `ok=false`、`code="blocked"`、`error.code="STATE_REQUIRED_STEPS_INCOMPLETE"`（**不产出 `GateVerdict`、`revision` 保持不变**），并在 `next_actions` 中引导 Agent 回到 `Target Repo & Local Env` 完成 ORT 对齐评估并调用 `stage.submit_step(step_id="s5_verify_pt2e_ort_parity")` 登记 `ev_s5_ort_parity` 后，再调用 `stage.check`。
   - **子情形 A2（必选步骤已完成但登记的 ORT 报告磁盘缺失/损坏 → `stage.check` 原子落盘 `undetermined`）**：Agent 已完成 `s5_verify_pt2e_ort_parity` 并登记 `ev_s5_ort_parity`，但随后磁盘上的 `ort_parity_report.json` 被误删或损坏不可解析。此时本段全部必选步骤已完成，`stage.check` 进入求值并按 fail-closed 将缺失文件对应的 `EvidenceRef.freshness` 标为 `missing`、**当次原子落盘 `GateVerdict(verdict="undetermined")`（`revision + 1`）**，在 `blocked_by` 指向缺失证据 `ev_s5_ort_parity` 与受阻塞规则 `sem.builtin.accuracy_target_acceptance`（若为已登记外部文件被篡改致 SHA-256 失配，则置 `EvidenceRef.freshness = stale` 且 `SFLContext.integrity = dirty`）。Agent 补齐文件并在同一 `a01` 内经 `stage.submit_step(step_id="s5_verify_pt2e_ort_parity", replace_accepted=true)` 重新登记哈希（若 `dirty` 须先 `run.reconcile` 恢复 `clean`），随后在同一 `a01` 重跑 `stage.check` 得到 `pass` 推进至 `S6`。
2. **分支 B（`-c` 出现 `warn` → 正常人工 `stage.confirm` vs 例外 `stage.waive`，以 `S6` 为例）**：`s6_run_quant_spec_verifier` 执行 `verify_qat_onnx.py -m model_slim.onnx -c` 返回退出码 `0`（`error_count == 0`），但检出 2 条 `5.11`（`Split` 边界告警）与 1 条 `4`（`bias_scale` 告警）。此时 `syn.builtin.axera_quant_spec_verify = pass`；而语义规则 `sem.builtin.qdq_warning_disposition` 采用 `confirmation_policy: human_on_warning`（若 `warn_count == 0` 则零告警自动通过；当前 `warn_count == 3 > 0` 故转为待人工复核），因而 `stage.check` 原子落盘 `verdict = undetermined`（`revision + 1`）。
   - **常规出路（`strict=false` 与 `strict=true` 均适用）**：Agent 补交 `qdq_warning_triage.json` 说明告警原因与实测影响；Human 审核后经 CLI 调用 `stage.confirm`（携带 `decisions: [{rule_id: "sem.builtin.qdq_warning_disposition", decision: "pass", comment: "...", rubric_responses: [...]}]`、`signer: "human:<id>"`、`rule_set_version`（同时等于当前生效规则版本与最新 `GateVerdict.rule_set_version`）及 `evidence_refs` 哈希，引擎在确认事务内实时复算磁盘哈希），系统追加新 `GateVerdict(verdict="pass", judge="human:<id>")`（历史 `undetermined` 判定保持不可变），正常推进 `S7`（不记为缺陷豁免）。
   - **例外强推（仅 Human CLI / 受信任 Python `stage.waive`）**：若 Human 决定暂不做 `confirm` 而带未定项强推至 `S7`：在 `strict=true` 下未签 `Waiver` 调用 `stage.update(advance)` 直接返回 `ok=false`（`GATE_STRICT_BLOCKED`，**不修改 `run_state` 与 `revision`**）；MCP Agent 通道调用 `stage.waive` 一律被 `02` 返回 `forbidden`；仅当 Human 经 CLI 调用 `stage.waive` 追加 `Waiver` 并写入 `StageRuntimeState.active_waiver_ref`（**绝不改写历史不可变 `GateVerdict` 文件，其 `waiver_ref` 保持 `null`**）后，才允许推进 `S7`。

#### 场景 #4：单步重提 vs 整段重试与上游变更失效传播（以 `S2` 与 `S5`/`S6` 联动为例）

1. **单步语法拒收就地重提（不新开 `aNN`，不递增 `revision`，不触发下游 `stale`）**：Agent 在 `S2/a01` 提交 `quant_config.json`，`stage.submit_step(s2_author_quant_config)` 执行单步语法规则 `syn.builtin.quant_dtype_range` 发现对称配置下某 regional 项误写为 `dtype: "S8", is_symmetric: true, qmin: 0, qmax: 255`，直接拒收（`ok=false`，`revision` 不变，仅记 `mutates_state=false` 纯审计事件）并返回带 `rule_id="syn.builtin.quant_dtype_range"` 与 `kb_refs` 的 `ErrorDetail`。Agent 在 `Target Repo` 就地修正为 `qmin: -127, qmax: 127` 后**沿用 `S2/a01`** 重交 `stage.submit_step`；此前尚无下游消费该步产物，故不产生任何 `stale` 传播。
2. **上游量化配置变更触发跨段回退与全量失效传播（新开 `aNN+1`，含 `S2` 自身在内区间 `[S2, S6]` 全标 `stale`）**：假设 run 已推进至 `S6/a01`，但 `S6` 的 `syn.builtin.axera_quant_spec_verify` 检出 Rule `4` 错误（某层误配置了奇数通道 `U4` 激活，`symptom_match: spec_rule_4_role_or_bitwidth`），按 `on_fail[]`（`priority: 20`）指向 `recommended_action: rollback`、`target_stage_id: quant_config_design`（`S2`）。执行 `stage.update(action="rollback", target_stage_id="quant_config_design")` 后：
   - 追加 `rollbacks/` 记录，将区间 `[S2, S6]` 内（**包含目标段 `S2` 自身的 `GateVerdict`**，以及 `S3`/`S4`/`S5`/`S6` 全部下游阶段）的生效产物指针、`GateVerdict`、语义确认单与关联 Prompt/KB 快照全部标 `stale`（历史 `a01` 目录原样冻结不删），并将 `S2` 置为 `pending_reenter`；
   - 再次进入 `S2` 时由 `stage.enter("quant_config_design")` 唯一开启 `S2/a02`，重装配新鲜 Prompt/KB 快照并生成新 `quant_config_sha256` 与新 `config_binding_id`；后续 `S3`–`S6` 必须在新 `a02` 下重新验证/产出并绑定新指纹。
3. **仅规则升级（`builtin` `impl_version` 或 `project_adapted` 脚本变更）触发精准复验（保留物理证据，允许原地复验已结案 `S5/a01`）**：若在 `S7` 准备阶段发现 `S5` 的项目适配校验脚本 `syn.adapted.quant_onnx_export.onnx_contract`（或内置规则 `syn.builtin.onnx_qdq_structure`）漏检了某条 `Split -> Reshape` 规则，经 Human CLI `rule.approve` 锁盘 `v2`（或升级内置 `impl_version`）并递增内容寻址 `rule_set_version`（`rsv1:...`）后：
   - **物理证据不标 `stale`**：`S5/a01` 既有冻结物理证据（`quant_onnx_slim`、`onnx_inspect_report.json` 等）保持 `verified`，仅将 `S5` 及下游 `S6`/`S7` 置 `active_verdict_stale=true` 并将关联确认单与 Prompt/KB 快照标 `stale`；
   - **支持对已结案 `S5/a01` 原地复验**：直接对已结案的 `S5/a01` 调用 `stage.check` 复用原冻结产物追加新 `GateVerdict`——若通过则复位 `active_verdict_stale=false`，下游仅需依次复验 `S6`/`S7` 绑定而无需重跑训练/导出；仅当新版规则暴露真实图缺陷需修改导出产物时，才按 `on_fail[]` 在 `S5` 执行 `retry` 并由 `stage.enter` 新开 `S5/a02` 重导。

---

## 未验证项

1. **设计提议尚未实现与运行验证**：本文定义的 10 段 `StageSpec`、YAML 规格结构、`binding_id` 哈希链、`syn.*`/`sem.*` 规则挂载、以及 `on_fail` / `stale` 传播规则均属设计提议；远端开发主机 `~/workspace/axera-qat-mcp` 尚未建立源码仓库，未执行任何单元测试、并发/崩溃恢复测试或端到端运行验证。
2. **Pulsar2 编译与工具链行为未实测**：`S7`/`S8` 中关于 `pulsar2 >= 3.4`（`model_type: "QuantONNX"`、`calibration_dataset` 占位语义、`layer_configs` 节点名校验、`precision_analysis` / `NPUBackend` 报告格式、4bit `--target_hardware AX620E` 编译）均依据远端缓存仓库文档与配置静态核对，尚未在本项目远端环境中实际运行 `pulsar2 build` 实测。
3. **板端推理、精度复现与时延基准未实测**：`S9` 中 `axengine`、`AxEngineExecutionProvider`、`run_yolo_detect.py`、`val_on_board.py` 与 `ax_run_model -w 10 -r 100` 均未在真实 AXERA 开发板上运行；各参考仓库 README 中的精度与时延数据均属仓库自述（S4），未在本项目复现。
4. **跨芯片位宽支持矩阵与多仓量化器差异未穷举验证**：`AX650`、`AX620E`、`AX615`、`AX637` 等具体芯片对 `U4/S4/U8/S8/U16/S16` 及混合精度组合的硬件支持边界尚未汇总实测；`QAT.axera`（19 键 `OPS`）与 `QAT.Ultralytics`（16 键 `OPS` + `output` 解耦扩展）及 `QAT.PaddleOCR` 之间尚未做逐文件源码 diff 与兼容性矩阵测试。
5. **全套处理器与默认规格包待编码联调**：本篇已与总览 `00`（v1 合稿冻结）及 `01`/`02`/`04`/`05` 完成 `StageSpec` 字段、`syn.*`/`sem.*` 唯一规则命名空间、`tmpl.<stage_id>.v1` 逻辑模板 ID、两步绑定核验及 `external_intake` 闭环的静态契约对齐，但所引用的 `axq.op.*` / `axq.job.*` / `axq.rule.*` 处理器实现、`rubrics/*.yaml` 文件与默认 10 段 YAML 规格包尚未在远端编码落地并运行端到端集成测试。

### 2026-11-30 实施复核

YOLO26n 在 COCO8 上完成 S0–S7。最终 QuantONNX 经官方校验得到 0 error、0 warn，同一口径下浮点与 ONNX 的 mAP50–95 为 0.6880、0.6175。S7 交付目标仓生成的原生编译配置，S8 编译和 S9 板测待设备指定。[设计符合性与实测证据](../../analysis/01_axera-qat-mcp_design-conformance.md)
