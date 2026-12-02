# AXERA-TECH QAT 相关仓库调研

## 文档信息

| 项 | 内容 |
| --- | --- |
| 调研时间 | 2026-11-06（GitHub API 与 tarball 快照同一天） |
| 调研对象 | GitHub 组织 [AXERA-TECH](https://github.com/AXERA-TECH) 的公开仓库 |
| 快照口径 | 组织仓库清单取自 API（`public_repos = 157`），仓库内容取自各仓库默认分支 tarball 与 contents API |
| 材料位置 | `devhost:~/workspace/axera-qat-mcp/cache/qat-survey-20261106/`（`repos/`、`files/`、`trees/`、`meta/`、`logs/`） |
| 文档状态 | 论文格式润色版（2026-11-06）；仓库自述数据未在本机复现，见[第 4.3 节](#limitations) |
| 调研工具 | `dsh-tui`（`axera/deepseek-flash`），经 SSH 在 `devhost` 上执行只读抓取与源码阅读 |
| 润色工具 | Kimi Code CLI（模型 `kimi-code/k3`），完成论文格式与语言润色 |

## 摘要

本文对 GitHub 组织 AXERA-TECH 的公开仓库做组织级调研（2026-11-06 快照，`public_repos = 157`），回答三个问题：哪些仓库真正包含量化感知训练（QAT）代码、各自的技术路线与证据位置、仓库之间的代码血缘与时间演进。经关键词筛选得到 20 个候选，逐仓取证后确认 6 个与 QAT 直接相关：现行 QAT 训练仓 4 个（QAT.axera、QAT.Ultralytics、QAT.Ultralytics.YOLOv5、QAT.PaddleOCR）、历史 Eager Mode 原型 1 个（yolov5-qat）、量化规范与合规校验仓 1 个（AXERA_QUANT_SPEC）。主要发现：（1）所调查的四个现行 QAT 仓采用 PyTorch PT2E，历史原型采用 Eager Mode，导出物统一为 QuantONNX 并由 Pulsar2 ≥3.4 直接编译；（2）QAT.axera 是已核实复用链中的共同参考来源，gitlink、vendor 记录及集成文档分别提供版本与使用依据；（3）配置 schema 收敛为 global + regional 两层，混合精度靠 regional 配置拼合，网络结构普遍为量化让路；（4）各仓精度报告口径差异大，本文所有精度数字均为仓库自述（S4），未在设备上复现。文末给出对本项目的可复用清单与待确认项。

## 关键词

量化感知训练（QAT）；PyTorch PT2E；QuantONNX；AXERA NPU；Pulsar2；代码血缘

## 1. 引言

### 1.1 背景与动机

本项目在选型与复用 AXERA NPU 量化方案前，需要先回答"AXERA-TECH 已有哪些 QAT 相关仓库、各自是什么路线、证据在哪里"。本文是对 GitHub 组织 AXERA-TECH 公开仓库的组织级调研，只盘点事实与证据，不做量化方案设计；所有结论后标注来源编号（见[参考文献](#references)）与仓库内路径，涉及提交的结论给出默认分支的提交号。

### 1.2 调研问题

1. 组织内哪些仓库真正包含 QAT（量化感知训练）代码，哪些只是 PTQ（训练后量化）或量化规范；
2. 各仓库的基座模型、量化器实现、位宽策略、导出格式与部署路径；
3. 仓库之间的代码引用关系与时间演进；
4. 哪些结论有仓库内文档/源码直接支撑，哪些只是 README 自述、尚未验证。

### 1.3 文档结构

第 2 节介绍快照口径、筛选分类、逐仓取证方法与证据等级；第 3 节给出组织级盘点、逐仓取证结果与横向对比；第 4 节讨论主要观察、对本项目的可复用清单与局限性；第 5 节总结结论。

## 2. 调研方法

### 2.1 快照口径与取证材料

组织仓库清单取自 GitHub API（快照时 `public_repos = 157`），仓库内容取自各仓库默认分支的 tarball 与 contents API。全部抓取与源码阅读为只读操作，由 `dsh-tui`（`axera/deepseek-flash`）经 SSH 在 `devhost` 上执行；取证材料存于 `devhost:~/workspace/axera-qat-mcp/cache/qat-survey-20261106/`（`repos/`、`files/`、`trees/`、`meta/`、`logs/`），复现命令见附录 A。

### 2.2 筛选与分类

1. **组织级筛选**：读取组织仓库清单，按名称与描述字段中的 `QAT`、`quant`、`量化`、`pulsar`、`int8`、`int4` 进行不区分大小写的匹配，筛出 20 个候选（含 1 个 fork 的 GPTQ 工具链与多个 GPTQ 模型 demo）。
2. **分类**：按"是否包含量化感知训练环节"分为
   - A 类：包含 QAT 训练与 QuantONNX 导出的仓库；
   - B 类：量化规范与合规校验工具；
   - C 类：工具链文档、PTQ 流程与 Agent 流水线，提供编译、校准或 QAT 接入说明；本文不将辅助集成归为独立 QAT 训练实现。

检索范围限于公开仓库元数据和选定默认分支的材料，未穷举 157 个仓库的所有分支与实现。候选计数复核见远端项目的 `cache/qat-audit-20261106/selection-review.json`。

### 2.3 逐仓取证与交叉溯源

- **逐仓取证**：对 A、B 类仓库取默认分支 tarball 或 contents API，阅读 README、配置目录、量化器源码与验收文档；对 C 类只取关键文档确认与 QAT 的接口关系（`model_type`、校准集语义）。
- **交叉溯源**：用仓库内的 vendor 记录（复制来源的提交号）建立代码血缘，而不是凭文件相似度推断。

### 2.4 证据等级

| 等级 | 含义 | 本文用法 |
| --- | --- | --- |
| S1 源码确认 | 直接读到实现文件与符号 | 量化器结构、配置字段、导出步骤 |
| S2 仓库文档确认 | 仓库自带 README/设计文档明确写出 | 流程、精度表、限制 |
| S3 跨仓引用确认 | 另一仓库的 vendor 记录/文档引用 | 代码血缘、版本对应 |
| S4 未验证 | 仅描述字段或二手信息 | 芯片支持、板端数字的复现状态 |

## 3. 结果与分析

### 3.1 组织级盘点

#### 3.1.1 筛选结果

157 个公开仓库中，名称或描述命中量化关键词的候选 20 个，其中与 QAT 直接相关的是 6 个：

| 仓库 | 定位 | 类别 | 建仓 | 最近推送 | 许可证 | fork | 提交/版本线索 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [QAT.axera](https://github.com/AXERA-TECH/QAT.axera) | 通用 PT2E QAT/导出参考实现（demo） | A | 2025-03-03 | 2026-08-04 | BSD-3-Clause | 否 | 无 tag；`main` @ `4195cbd` |
| [QAT.Ultralytics](https://github.com/AXERA-TECH/QAT.Ultralytics) | YOLO26/YOLO11 垂直 QAT 交付仓 | A | 2025-12-01 | 2026-10-30 | AGPL-3.0 | 否 | 2 release：`v1`(2025-12-03)、`v2-yolo26`(2026-08-17)；`main` @ `4c9f2a9` |
| [QAT.Ultralytics.YOLOv5](https://github.com/AXERA-TECH/QAT.Ultralytics.YOLOv5) | YOLOv5 的 QAT + LSQ 训练/导出 | A | 2025-09-17 | 2026-09-16 | AGPL-3.0 | 否 | 无 tag；`main` @ `1132ccc` |
| [QAT.PaddleOCR](https://github.com/AXERA-TECH/QAT.PaddleOCR) | PP-OCRv5/v6 的 PyTorch 化 + QAT + 板端验收 | A | 2026-08-28 | 2026-09-22 | Apache-2.0 | 否 | 无 tag；`main` @ `d3d1a20` |
| [yolov5-qat](https://github.com/AXERA-TECH/yolov5-qat) | 最早的 YOLOv5 Eager Mode QAT 原型 | A（历史） | 2024-09-10 | 2024-09-10 | AGPL-3.0 | 是 | 分支 `axera-yolov5-qat` @ `911fb6d`；仅 w8a8 |
| [AXERA_QUANT_SPEC](https://github.com/AXERA-TECH/AXERA_QUANT_SPEC) | QDQ/QuantONNX 量化规范与合规校验器 | B | 2026-08-04 | 2026-08-04 | MIT | 否 | 无 tag；`master` @ `d84e6ca` |

[来源：组织清单 R1；各仓库元数据与默认分支头提交 R2/R5/R9/R10/R12/R13]

#### 3.1.2 邻近仓库与辅助集成

| 仓库 | 与 QAT 的关系 | 证据 |
| --- | --- | --- |
| [pulsar2-docs](https://github.com/AXERA-TECH/pulsar2-docs) | 编译器文档。转换配置的 `model_type` 枚举含 `ONNX`、`QuantAxModel`、`QuantONNX`，QAT 模型以 `QuantONNX` 进入编译 | `source/user_guides_config/config.md` [R14] |
| [Magnetar](https://github.com/AXERA-TECH/Magnetar) | 基于 Pulsar2 的 Agent 化转换流水线，本体走 PTQ/校准，**不含 QAT 实现**；`docs/ax-knowledge.md` 只规定“PTQ 失效后何时上 QAT、必须用哪个框架”的交接条件 | `docs/ax-knowledge.md` §QAT、`issues/yolo_quantization_and_compile.md` [R15] |
| GPTQ 系列（`GPTQModel` fork、`InternVL3_5-*_GPTQ_INT4.axera`、`Qwen3_5.AXERA`） | LLM 侧训练后权重量化（GPTQ/INT4），与 CNN QAT 是两条独立路线 | 仓库描述 [R1] |
| PTQ demo（`openWakeWord.AXERA`、`Sherpa-ONNX-KWS.AXERA`、`ZipVoice.AXERA`、`Lightweight-Speech-Denoising.axera`、`laya.axera`） | "导出 + pulsar2 量化"型 demo，属 PTQ 校准路线 | 仓库描述 [R1] |

> 说明：pulsar2-docs 与 Magnetar 两行已读其文档核实（S2/S3）；GPTQ 与 PTQ demo 两行仅依据仓库描述字段（S4），未逐仓阅读源码，后续若要拿它们做对照需重新取证。

### 3.2 逐个仓库取证

下图归纳从 QAT 训练到部署评估的交付视图。各仓的量化器、图检查方式与已验证模型范围不同，具体覆盖以各小节和任务表为准。

![AXERA QAT delivery pipeline](assets/00_axera-qat_repository-survey/diagram.svg)

> 图源与生成清单：`docs/analysis/assets/00_axera-qat_repository-survey/`（`view.yaml` 为 dgraph ViewSpec，`diagram.svg` 为渲染结果，`manifest.json` 记录输入与文件哈希，`report.json` 记录 schema/语义/几何三项检查通过）。图中"Spec verification"对应 QAT.axera 引入的 submodule 校验器，以及 PaddleOCR 仓库自带的同名脚本；QAT.Ultralytics 用自己的 `validate_onnx.py`，因此该步骤并非所有仓统一。

#### 3.2.1 QAT.axera：通用 PT2E 量化器的参考实现

**定位**：README 自述为 "axera QAT demo"，只介绍最小导出 demo 与 ResNet50 训练 demo 两条入口 [R2 `README.md`]。仓库实际还留有 `yolov5/train.py`、`multi_stage/`、`reuse_conv/` 等未写入 README 的实验目录。它的实际价值不在 demo，而在 `utils/` 下那套被其他仓库复用的量化器实现。

**目录与职责**

| 路径 | 内容 | 说明 |
| --- | --- | --- |
| `utils/ax_quantizer.py`（14,645 B） | `AXQuantizer`、`load_config`、`get_quantization_config`、`DtypeConf/QuantConf/QuantizerRegionalConf` | 读取 JSON 配置并生成 `QuantizationSpec` |
| `utils/ax_quantizer_utils.py`（62,335 B） | `register_annotator` + 24 个 `_annotate_*`/`_do_annotate_*` 与 `propagate_annotation`、`annotate_bias` | 按 Aten 算子与融合子图打量化点 |
| `utils/quant_utils.py` | `simplify_and_fix_4bit_dtype`、`load_ptq_calibration_to_qat` | 4bit dtype 修正、PTQ→QAT 参数迁移 |
| `minimum/minimum_demo.py` | Conv-BN-ReLU 的最小链路 | `export_for_training` → `prepare_qat_pt2e` → `convert_pt2e` → `dynamo_export` |
| `resnet50/` | ResNet50 训练/测试与 4 份配置 | 含 `config_4w4f.json`、`config_16f.json`、`config_fp32.json` |
| `pulsar2/` | 板端验证说明、`convert_onnx_to_4w8f.py`、编译 `config.json` | `model_type: "QuantONNX"` |

[R2 目录与文件，S1]

**技术路线**（S1，`minimum/minimum_demo.py` 与 `resnet50/train.py` 均为同一序列）：

```text
float model
  → torch.export.export_for_training(...).module()
  → prepare_qat_pt2e(exported, AXQuantizer(config))
  → (训练)
  → convert_pt2e(prepared)
  → dynamo_export(quantized, input, *_qat.onnx)
  → simplify_and_fix_4bit_dtype / onnx_simplify
```

量化器本身建立在 PyTorch 原生 PT2E 之上：`AXQuantizer(Quantizer)` 覆写 `annotate`，复用 `torch.ao.quantization.quantizer.utils` 与自建的 `QuantizationSpec` 构造 [R2 `utils/ax_quantizer.py`]。

**位宽与配置模型**：

- dtype 映射表 `tmp_dtype_map` 含 `U4/S4/U8/S8/U16/S16` [R2 `utils/ax_quantizer.py`]；
- 配置分两层：`global_config`（`is_symmetric`、`input`、`weight`）与 `regional_configs`（`module_names` + `module_type` + `module_config`）[R2 `minimum/config.json`、R4 `CONFIG.md`]；
- 混合精度的可用 `module_type` 在当时仅覆盖 `add`、`conv`、`concat`、`silu`、`avgpool`、`linear`，且作者说明"量化配置实际上是以 pattern 为单位，而不是算子"，`module_names` 需要人工在 FX graph 中查 `node.name` [R4 `CONFIG.md` L627-628]。这是使用该配置接口时需要处理的约束（S2）。

**4bit 的现实约束**：针对该仓固定的 PyTorch 2.6 环境，部署文档说明其 QAT 导出流程仍用 int8 容器表示受限的 int4 范围，需 `onnxslim` + `convert_onnx_to_4w8f.py` 二次改写成真 int4 ONNX，再以 `--target_hardware AX620E` 编译 [R3 `pulsar2/README.md`]。`utils/quant_utils.py` 里那段注释把"为什么不能直接 slim、必须先 constant folding 再改 dtype"解释得很清楚（S1）。

**精度证据（仓库自述，S4）**：ResNet50、ImageNet 50000 张验证集，QAT 模型 ONNX Runtime 推理 top1/top5 = 72.638/91.378，编译后 AXModel（AXEngine）72.634/91.324 [R3 `pulsar2/README.md`]。同一文档声明 `pulsar2` 自 3.4 版起支持 QDQ ONNX 编译，并给出实测版本 `version: 3.4, commit: 3dfd5692`（S2）。

**演进线索**：仓库分支多达 10 个（`feat/quantizer_is_qat`、`feat/update_ptq_loader`、`support_ultralytics` 等），无 tag、无 release；默认分支头提交是 "add AXERA_QUANT_SPEC as a submodule (#48)"，且 `AXERA_QUANT_SPEC/` 为未初始化的 submodule（`git clone --recurse-submodules` 才可用）[R2 `.gitmodules`、远端缓存快照状态]。

#### 3.2.2 QAT.Ultralytics：任务适配与交付流程

**定位**：基于 Ultralytics `v8.4.21`，提供 YOLO26 与 YOLO11 的 PT2E QAT 训练、QuantONNX 导出与 AXERA 部署兼容处理 [R5 `README.md` L1-4，S2]。该仓同时提供 tag/release、任务矩阵、验收脚本与交付 skill；各项功能的验证覆盖见下表。

**任务覆盖**（S2，R6 `qat_deployment.md` 适用范围表）：

| 任务 | QuantONNX/ORT | Pulsar2 配置 | AXModel 后处理脚本 | 精度状态 |
| --- | --- | --- | --- | --- |
| 检测 | 已支持 | 已支持 | `run_yolo_detect.py` | 已做正式精度实验 + 上板 |
| 分割 | 已支持 | 已支持 | `run_yolo_seg.py` | 已做精度实验，未上板 |
| OBB | 已支持 | 基础配置 | 未接入 rotated NMS | 仅主机侧 smoke |
| Pose | 已支持 | 基础配置 | 未接入关键点后处理 | 仅主机侧 smoke |
| 分类 | 已支持 | 基础配置 | 未接入 Top-K | 仅主机侧 smoke |

该文档还明确写了"OBB、Pose 和分类……当前量化配置未经正式精度调优，不保证满足业务精度要求"，明确限定了这些任务的验证范围（S2）。

**精度与性能（README 表格，S4）**：以 YOLO26n 为例，`end2end=true` 时 FP32 mAP50-95 = 40.24，PTQ(w8a8_siluInU16) 37.83，`config_siluInU16_attnS8_clsU16.json` 39.61，误差从 −2.41 收到 −0.63；YOLO11n 的 FP32 39.4 对应 QAT 38.45~38.84。测速口径为 AX650N NPU1、`ax_run_model -w 10 -r 100`，YOLO26n 约 3.6~3.8 ms、YOLO26s 约 9.0~9.4 ms [R5 `README.md`]。

**量化配置体系（S2，R7 `quantizer_configuration.md`）**：在 PT2E 基础上加了 6 类能力，均通过 JSON 表达，不改模型代码：

1. 输入/输出量化解耦（`input` / `output` 分别给 dtype 与 qmin/qmax）；
2. 独立输出对称性 `output_is_symmetric`；
3. 独立输出 observer `output_act_observer`；
4. regional 可覆盖 Conv/ConvTranspose/Add/Mul/SiLU/MatMul 的输出 qspec，从而拼出连续 U16 或 S8 区域；
5. Conv 融合边界——量化点落在 `Conv→BN→Activation` 尾部，不插在 Conv 与 BN 之间；
6. `share_qparam` 让 Concat 输入输出共享量化参数，减少 requant。

`config-qat/` 下有 17 份 JSON（另有 `axera-npu/` 11 份转换配置），命名即策略：`config_siluInU8_attnS8_clsU16.json`、`config_yolo26nSeg_siluInU16_attnS8.json`、`config_yolo11n_siluInU8_attnS8.json` 等。`train_qat.py` 只内置两个 YOLO26n profile（`accuracy`/`throughput`），其余模型必须显式传 `--quant-config`，缺失即报错 [R5 `train_qat.py` L13-27]。

**部署链路（S2，R6 `qat_deployment.md`）**：训练配置与转换配置同名不同目录（`config-qat/` vs `axera-npu/`）；QuantONNX 已带 Q/DQ，**不需要校准集**，配置里的 `/path/to/dataset` 只是 Pulsar2 必填占位；导出后先用 `validate_onnx.py --ort --expect-attention-s8` 验收（要求 ONNX checker/ORT 通过、BN=0、无额外 requant）；再 `pulsar2 build`。常见问题里列了"节点名找不到 → 说明还在用历史 layer override"、"出现 requant → checkpoint 与 profile 不一致"这类与工具链版本强相关的坑。

**为量化改结构（S1/S2，R8 `MODEL_CHANGES.md`）**：为解决检测头内部 Concat 的三尺度 scale 冲突（记录为 4.9x），把 `Detect.forward` 改成训练期 per-scale list 输出、推理期再 concat，并新增 `_fix_qdq_qdq_mismatch`、`_merge_adjacent_dq_q` 等 ONNX 图修复。文档还保留了 v1→v3 的设计演进表。这类"结构迁就量化"的改动在其他仓（PaddleOCR 的重参化、StemBlock padding overload）也出现。

**工程化**：`.codex/skills/` 下有 7 个 skill（`yolo26-qat-delivery`、`yolo-qat-config-discovery`、`yolo-qat-task-onboarding`、`axera-quantonnx-config`、`pt2e-accuracy-check`、`qat-accuracy-attribution`、`qat-cn-todos`），把"发现 regional 节点→生成 Pulsar2 配置→验收"固化成脚本 [R5 `.codex/skills/`，S1]。

#### 3.2.3 QAT.Ultralytics.YOLOv5：LSQ 与可复现产物

<a id="yolov5-pt2e"></a>

**定位**：YOLOv5 的 QAT 训练仓，"仓库用于做 yolo 系列的 QAT 训练" [R9 `README.md`]。相对 QAT.Ultralytics，它保留了**完整的可复现产物**：`compile/` 目录里直接放了 `compiled.axmodel`（7.7 MB）、`yolov5s_8w8f_qdq.onnx`（7.4 MB）与板端评测脚本 `val_on_board.py`（S1）。

**精度证据（S2/S4）**：COCO 上 yolov5s 浮点 mAP50-95/mAP50 = 0.374/0.572，8w8 QDQ ONNX 0.367/0.567，编译后 axmodel 0.368/0.567；板端日志显示 `ChipType.MC50`、`Engine version: 2.12.0s`、`Compiler version: 4.2` [R9 `README.md`]。

**实现要点**：

- 训练入口 `qat_base_ptq.py`，多卡 `train_qat_gpus.py`；README 的最佳实践命令带 `--lsq` 与 `--hyp hyp.no-augmentation.yaml` [R9 `README.md`、`qat_readme.md`]；
- 该仓以 gitlink 依赖 QAT.axera：`.gitmodules` 声明 `[submodule “QAT.axera”] path = QAT.axera / url = https://github.com/AXERA-TECH/QAT.axera`，文件树的 gitlink 固定为 [QAT.axera@804845dd](https://github.com/AXERA-TECH/QAT.axera/tree/804845dd4ec9c00531247669eee3b8894e5511d9)（2025-08-28，“support pixel shuffle (#37)”）[R9 `.gitmodules`、R16]。`utils/` 下另存同名量化器副本（`ax_quantizer.py` 14,409 B、`ax_quantizer_utils.py` 66,540 B），与 QAT.axera 当前版本（14,645 B / 62,335 B）都不相同；其中 `ax_quantizer_utils.py` 更大，说明这条分支已独立演化，不能简单当作“旧版拷贝”（S1 大小比对 + 推断，未做 diff）；
- 该脚本同样是 PT2E 路线：`from torch.ao.quantization.quantize_pt2e import prepare_qat_pt2e, convert_pt2e`（L127），`torch.export.export_for_training(...)` → `prepare_qat_pt2e(ep.module(), quantizer)`（L322-336），与 [3.2.5 节](#yolov5-eager)的 2024 年 Eager 原型形成对照；两者是分别维护的仓库；本次查阅的 vendor/gitlink 记录未建立二者 QAT 实现之间的直接继承关系；
- 量化器有多个变体：`utils/ax_quantizer.py`、`ax_quantizerV2.py`、`ax_quantizer_lsq.py`、`ax_quantizer_pass.py` [R9 文件树，S1]；
- 依赖锁得很硬：README 声明 `pytorch==2.6; onnxruntime==1.21.0; onnxscript==0.4.0` 是必须的，其他版本会引起精度误差和导出错误（S2）；
- `qat_readme.md` 记录了对上游的改动：`ax_quantizer.py` 在 PTQ 流程里加了 FakeQuantize 以便控制 observer 开关；`val.py`/`common.py` 适配 training-export 模型。

#### 3.2.4 QAT.PaddleOCR：跨框架迁移与评估口径

**定位**：把 PaddleOCR 的 PP-OCR 检测/识别模型与权重严格转到 PyTorch，用 PyTorch 2.6 PT2E 完成浮点训练、QAT、checkpoint 恢复与 QuantONNX 导出，并面向 Axera/Pulsar2 做结构与精度验收 [R10 `README.md` L1-4，S2]。快照文件树含 809 个文件，GitHub API 的仓库存储 `size` 字段约折合 75 MB。

**量化包结构（S1，`pytorchocr/quantization/`）**：

| 文件 | 作用 |
| --- | --- |
| `ax_quantizer.py` / `ax_quantizer_lsq.py` | 默认与 LSQ 两套 quantizer |
| `ax_quantizer_utils.py`（69,749 B） | annotator 集合 |
| `bridge.py`（39,408 B） | `AxeraQuantizerAdapter`，承载项目特有的图域行为 |
| `folding.py` / `onnx_folding.py` | BN/常量折叠 |
| `onnx_export.py`、`qparams.py`、`validation.py` | 导出、量化参数、验收 |

**代码血缘（S3，R11 `UPSTREAM.md`）**：该文件明确记录了三段来源——

```text
QAT.axera        commit 4603b160bad6b212551721ec3cd3b75895b17de3   BSD-3-Clause
  utils/ax_quantizer.py, utils/ax_quantizer_utils.py, quantized_decomposed_dequantize_per_channel.py
QAT.Ultralytics.YOLOv5  commit 325fef79   AGPL-3.0
  utils/ax_quantizer_lsq.py
```

并列出本地改动：包内相对导入；Conv annotator 增加 `aten.conv2d.padding` 重载以覆盖 PP-OCRv6 `StemBlock` 的 `padding="same"`；HardSigmoid annotator 识别 Paddle 的 `relu6(1.2x+3)/6` 分解。这段记录是判断"哪份 quantizer 是最新上游"的关键证据——两个被引提交都能在对应仓库中查到（`4603b160` 是 QAT.axera 的 "Clip share obs utils only (#46)"，`325fef79` 是 YOLOv5 仓 2025-10-31 的 merge）。

**配置矩阵**：`configs/qat/` 下 23 份量化 JSON 与 35 份训练 YAML（`configs/qat/training/`），覆盖 `base_u8s8`、`u16s16`、`u16s8`、`w8a16`、`attn_s8/s16`、`lsq`（含 `lsq_v2/v3`）、以及 `reparameterized` / `non_reparameterized` 两套重参化口径；`axera/config/` 下另有 4 份已验证的 Pulsar2 转换配置 [R10 文件树，S1]。

**精度证据（S2，`README.md` 表，板端优先）**：

| 模型 | 验证集（样本数） | 指标 | 浮点 | 量化方式 | 量化结果 |
| --- | --- | --- | --- | --- | --- |
| PP-OCRv6 small rec | TextOCR/COCO-Text 混合 `rec_val`（149,695） | accuracy | 0.7326 | PTQ（U8/S8 + Attn S8，取该验证集前 512 张校准） | converted 0.6987 |
| PP-OCRv6 small rec | ICDAR2015 test（2,077） | accuracy | 0.7400 | 同上 | converted 0.6755 |
| PP-OCRv6 small rec | TextOCR/COCO-Text 混合 `rec_val`（149,695） | accuracy | 0.7326 | QAT（U8/S8 + Attn S8） | AX650 板端 0.7070 |
| PP-OCRv6 small rec | ICDAR2015 test（2,077） | accuracy | 0.7400 | 同上 | AX650 板端 0.7304 |
| PP-OCRv6 small rec | TextOCR/COCO-Text 混合 `rec_val`（149,695） | accuracy | 0.7326 | QAT（W8A16 + Attn S16，15 epoch AdamW，Pulsar2 NPU3） | AX650 板端 0.7211 |
| PP-OCRv6 small rec | ICDAR2015 test（2,077） | accuracy | 0.7400 | 同上 | AX650 板端 0.7371 |
| PP-OCRv6 small det | TextOCR/ICDR 混合 `det_val`（3,624） | hmean | 待按官方动态尺寸重测 | PTQ（U8/S8，训练集前 128 张校准） | converted 0.5148 |
| PP-OCRv6 small det | ICDAR2015 test（500） | hmean | 待按官方动态尺寸重测 | 同上 | converted 0.6159 |
| PP-OCRv6 small det | TextOCR/ICDR 混合 `det_val`（3,624） | hmean | 待按官方动态尺寸重测 | QAT（U8/S8） | AX650 板端 0.5476 |
| PP-OCRv6 small det | ICDAR2015 test（500） | hmean | 待按官方动态尺寸重测 | 同上 | AX650 板端 0.6922 |

> 原 README 把两个验证集的结果写成 `A / B` 成对形式，上表按数据集拆开。配对关系：rec 依次为 TextOCR/COCO-Text 混合 `rec_val` 与 ICDAR2015 test，指标均为 sequence accuracy；det 依次为 TextOCR/ICDR 混合 `det_val` 与 ICDAR2015 test，指标均为 hmean。同一行的浮点与量化必须在同一数据集内比较，跨行混用会算出错误的量化损失。

这份表最值得借鉴的是它的**口径说明**：作者主动标注 PTQ 的校准集取自评估集前 512 张、"校准集与评估集不独立……不能据此发布 QAT/PTQ 收益结论"，并说明检测的 letterbox 预处理与官方动态尺寸不可直接比较。换言之，它把"哪些数字不能用来下结论"写进了正文（S2）。

**其他工程细节**：`axera/eval_board_det.py`、`eval_board_rec.py` 为板端评测入口；`axera/config/` 下 `ppocrv6_small_det_u8s8_keep_bn.json` 显示 det 保留了 BN（`keep_bn`）；`docs/architecture/qarepvgg_quantization_reference.md` 整理了 QARepVGG 的量化感知重参化策略（只主分支带 BN、求和后统一 BN、`insert_bn.py` 为重参化后的部署模型补 BN 统计），作为后续 RepVGG 类结构的参考 [R10，S2]。

#### 3.2.5 yolov5-qat：历史 Eager Mode 原型

<a id="yolov5-eager"></a>

**定位**：Ultralytics YOLOv5 的 fork，分支 `axera-yolov5-qat`，目标是"导出符合 AXERA NPU 量化规范的 ONNX QDQ 模型，目前只支持 w8a8" [R1 描述 + R12 `README_QAT.md`]。

**技术路线与后续仓库明显不同（S2/S1）**：走的是 Eager Mode，手工插 `FakeQuantize`/`QuantStub`，用 `QConfig` 指定激活 per-tensor affine U8、权重 per-channel symmetric S8，再 `prepare_qat` 训练，`export_qat.py` 导出。`README_QAT.md` 前半部分基本是一篇从 0 到 1 的 QAT 教程（含 mermaid 图解释 FakeQuant 插入位置）。

**时间线意义**：快照元数据中的建仓与最后推送日期均为 2024-09-10；后续调查对象中，QAT.axera 自 2025-03 出现并采用 PT2E 路线，2025-09 另起 [3.2.3 节](#yolov5-pt2e)的 YOLOv5 仓，2026-08 才有 PaddleOCR。本次查阅的引用记录未显示三个后续调查对象直接复用该仓的 QAT 实现。

**LSQ 来源辨析**：本仓 `utils/` 下没有 `ax_quantizer*.py`，目录检查可见 `activations.py`、`loss.py`、`torch_utils.py`、`dataloaders.py` 等上游 YOLOv5 文件（S1）。因此 PaddleOCR vendored 的 `ax_quantizer_lsq.py` **不出自这里**，而出自 QAT.Ultralytics.YOLOv5@`325fef79`（见 3.2.3、3.2.4 节）；本次未在已核实的 vendor/gitlink 记录中发现其下游引用。

#### 3.2.6 AXERA_QUANT_SPEC：规范与合规校验器

**定位**：QDQ 模型的规范文档 + 检测工具，文档站为 `https://axera-tech.github.io/AXERA_QUANT_SPEC` [R13 `README.md`]。

**结构（S1）**：

- `ax_quant_rules/ax_quant_spec.md` 是"符合性规则的唯一来源"，`ax_quant_rules/op_spec/*.md` 只是逐算子展开，`ax_inventory/` 只记录 ONNX→AX 映射、不参与判定 [R13 `ax_quant_rules/ax_quant_rules.md`]；
- `src/` 拆成 `qdq.py`、`passive.py`、`patterns.py`、`verifier.py`、`scope.py`、`report.py`、`pipeline.py`，入口 `src/verify_qat_onnx.py`（仓库根另有同名 84 KB 的 `verify_qat_onnx.py`）；
- 检查结果分 `error` / `warn` / `info`，只有 `error` 影响符合性；`check_value` 默认关闭，用 `-c/--check-value` 打开数值一致性检查（zero_point 范围、bias scale、Q/DQ 配对、Split 被动传递）[R13，S2]；
- Q/DQ 不作为两个独立算子维护，而是"一条 Q/DQ 量化边"统一判定，因此没有单独的 `QuantizeLinear`/`DequantizeLinear` 页面（S2）。

**与 QAT.axera 的关系（S3）**：QAT.axera 把它作为 submodule 引入，README 给出用法 `python AXERA_QUANT_SPEC/src/verify_qat_onnx.py -m quant_onnx.onnx [-c]`，并作为 QAT 导出物的第一道门槛 [R2 `README.md`、`.gitmodules`]。

**版本范围**：该仓库在 2026-08-04 建仓，快照记录含当日 5 次提交、无 tag。本文将其规则文本作为所调查 QAT 导出物的合规参考，不据仓库活跃度判断规则是否覆盖所有硬件能力（S2/S4）。

#### 3.2.7 邻近仓库给出的接口约束

- **pulsar2-docs**：转换配置 `model_type` 的枚举注释写明 `option: ONNX, QuantAxModel, QuantONNX` [R14 L29-30]，与 QAT 仓里 `"model_type": "QuantONNX"` 的配置一致（S1/S3）。
- **Magnetar**：它的 YOLOv8-seg 问题笔记记录了 per-tensor U8/U16 量化把 `obj_conf`、`cls` 通道压成 0 的现象，结论是"per-tensor scale 由上游客栈决定，图级重构比 `layer_configs` 更可控"，并注明"AX650 无 FP16" [R15]。这解释了为什么 QAT 仓普遍用 regional 配置去切开 U16/S8 区域，而不是全局调位宽——但该笔记属 PTQ 场景，不能直接外推到 QAT（S2，场景不同）。
- **Magnetar 的 QAT 交接说明（辅助集成，不是实现）**：`docs/ax-knowledge.md` 的“QAT（量化感知训练）”一节只规定**何时上 QAT、必须用哪个框架**，本身不含训练代码。其要点是：INT8/U16/混合精度（layer_configs、SmoothQuant、Brecq、Percentile 等）全部尝试后 cosine 仍 < 0.99 时，SIMULATE 到达 STOP 点并向用户提议；框架“必须使用官方 `AXERA-TECH/QAT.axera`，不得改用其他 QAT 实现”；并强调“优先 QAT→QDQ ONNX 通道：Pulsar2 的 PTQ 会重新计算 scale，把 QAT 训练收益归零” [R15 `docs/ax-knowledge.md` §QAT]。这属于集成侧的第二方证据（S3）：它确认 Magnetar 这条集成流程指定 QAT.axera 作为 QAT 入口；该文档不能证明整个组织只允许一种 QAT 实现。

### 3.3 横向对比

#### 3.3.1 技术栈对照

| 维度 | QAT.axera | QAT.Ultralytics | QAT.Ultralytics.YOLOv5 | QAT.PaddleOCR | yolov5-qat |
| --- | --- | --- | --- | --- | --- |
| 基座 | 自建 demo + ResNet50 | Ultralytics 8.4.21 | Ultralytics YOLOv5 | PaddleOCR→PyTorch 复现 | Ultralytics YOLOv5 |
| QAT API | PT2E（`prepare_qat_pt2e`） | PT2E | PT2E + LSQ 变体 | PT2E + LSQ 变体 | Eager（`prepare_qat`） |
| 配置方式 | JSON：global + regional | JSON：global + regional（含 output、share_qparam） | JSON（同源 quantizer） | JSON：global + regional（含 reparameterized 变体） | `QConfig` 写在代码里 |
| 位宽 | U4/S4/U8/S8/U16/S16 | U8/S8/U16/S16（含 clsU16、attnS8 等区域） | 主推 w8a8 + LSQ | U8/S8、U16/S16、W8A16 | 仅 w8a8 |
| 导出 | `dynamo_export` + 简化/4bit 修正 | `export.py` + `--fix-split-reshape-quant` | `export_qat.py` | `onnx_export.py` + 折叠 | `export_qat.py` |
| QuantONNX 编译时重新校准 | 不需重新校准，但配置仍要求填 `calibration_dataset` | 不需要（占位） | 不需要 | 不需要（占位） | 不需要 |
| 板端证据 | ResNet50 top1/top5 ORT vs AXModel | YOLO26/11 多任务 + 测速 | yolov5s + 编译产物 | PP-OCRv6 det/rec | 无（只有导出脚本） |
| 状态 | 参考实现，分支多、无 tag | 活跃，有 release + skill | 活跃度中等，产物齐全 | 早期（0 star，无 tag） | 停更（2024-09） |

#### 3.3.2 代码血缘

依据已核实的 gitlink 与 vendor 记录，可列出以下直接关系（S3）。这张表限定于本次取证，不据缺少记录断言其他代码复用不存在。

| 使用方 | 引用对象或版本 | 方式 | 依据 |
| --- | --- | --- | --- |
| QAT.Ultralytics.YOLOv5 | QAT.axera `804845dd4ec9c00531247669eee3b8894e5511d9` | submodule / gitlink | `.gitmodules` 与文件树 commit 条目，R9、R16 |
| QAT.PaddleOCR | QAT.axera `4603b160bad6b212551721ec3cd3b75895b17de3` | 复制量化器文件并记录本地改动 | `pytorchocr/quantization/UPSTREAM.md`，R11 |
| QAT.PaddleOCR | QAT.Ultralytics.YOLOv5 `325fef79` 的 LSQ 文件 | vendor | 同一 `UPSTREAM.md` 的 LSQ 记录，R11 |
| QAT.axera | AXERA_QUANT_SPEC `d84e6ca5ffa9bb77623bc541fc74245024d93ad9` | submodule / gitlink | QAT.axera 的 `.gitmodules` 与固定提交树，R2、R13 |

LSQ 文件的上述来源是新版 **QAT.Ultralytics.YOLOv5**，应与 2024 年的 **yolov5-qat** 区分。QAT.Ultralytics 与新版 YOLOv5 仓各自包含量化器实现；本文未做逐文件 diff，不判断二者是否等价。PaddleOCR 的 vendor 记录同时提供提交号、许可证与本地改动说明，适合作为复用时的版本核对入口。

#### 3.3.3 时间线

| 时间 | 事件 | 证据 |
| --- | --- | --- |
| 2024-09-10 | `yolov5-qat` 建仓；快照中的默认分支最近推送也在当日，采用 Eager Mode w8a8 | R12 |
| 2025-03-03 | `QAT.axera` 建仓，转向 PT2E | R2 |
| 2025-09-17 | `QAT.Ultralytics.YOLOv5` 建仓 | R9 |
| 2025-12-01 / 12-03 | `QAT.Ultralytics` 建仓并发布 `v1` | R5 |
| 2026-02-12 | pulsar2-docs `v4.0` | R14 |
| 2026-08-04 | `AXERA_QUANT_SPEC` 建仓（当日 5 提交）；`QAT.axera` 引入其为 submodule | R13、R2 |
| 2026-08-17 | `QAT.Ultralytics` 发布 `v2-yolo26` | R5 |
| 2026-08-28 → 09-22 | `QAT.PaddleOCR` 建仓到 PP-OCRv6 QAT 合入 | R10 |
| 2026-10-30 | `QAT.Ultralytics` 最新提交（YOLOv10 SPPF 对齐） | R5 |

## 4. 讨论

### 4.1 主要观察与判断

1. **所调查的现行仓采用 PT2E。** 2024 年的 `yolov5-qat` 用手插 FakeQuant + `QConfig`；2025 年起的四个仓全部走 `torch.export` + `prepare_qat_pt2e` + `convert_pt2e`，导出物统一为 QDQ ONNX（`QuantONNX`），由 pulsar2 ≥3.4 直接编译 [R2/R5/R10/R14]。从这些接口看，新增模型需要重点核对 annotator 覆盖、导出图语义和部署适配；本文没有测量不同模型的适配工作量。
2. **配置即接口，位宽策略靠 regional 拼。** 四个仓共同采用 `global_config` + `regional_configs` 的两层设计，regional 的字段、粒度与命名存在扩展，不能据结构相似假定配置文件可直接互换。QAT.Ultralytics 的文档明确列出这些扩展（input/output 解耦、`share_qparam`、输出 observer），QAT.axera 与 PaddleOCR 的配置更接近早期形态。
3. **网络结构普遍为量化让路。** 检测头拆 per-scale 输出（QAT.Ultralytics `MODEL_CHANGES.md`）、StemBlock `padding="same"` 的 Conv overload（PaddleOCR `UPSTREAM.md`）、QARepVGG 量化感知重参化（PaddleOCR `qarepvgg_quantization_reference.md`）。这些改动说明：QAT 在这些团队里不是"训练后加一步"，而是与模型结构一起设计。
4. **精度报告规范差异大。** PaddleOCR 会标注"校准集与评估集不独立、不能据此下收益结论"；QAT.axera 给 ORT 与 AXModel 的同集对照；QAT.Ultralytics 给 FP32/QAT/误差/时延四列，但未写清评估脚本与预处理细节。跨仓比较仍需逐项核对数据集、预处理、模型配置、运行阶段与硬件；本文不据不同仓库的数字作精度或性能排名。
5. **工程化程度与许可证风险并存。** Ultralytics 系两个仓是 AGPL-3.0，QAT.PaddleOCR 是 Apache-2.0，QAT.axera 与规范是 BSD/MIT。若项目要复用 quantizer 代码，AGPL 仓（含 PaddleOCR vendored 的 LSQ 文件）需要单独评估——`UPSTREAM.md` 已把该文件的来源与许可证写在旁边。
6. **QAT.axera 是已核实复用链的共同参考来源。** YOLOv5 以 gitlink 固定 `804845dd`，PaddleOCR 以 vendor 记录固定 `4603b160` 与 YOLOv5 的 `325fef79`，Magnetar 在知识文档里直接规定“必须使用官方 `AXERA-TECH/QAT.axera`，不得改用其他 QAT 实现”。前两项是明确的代码或版本复用记录；后一项是 Magnetar 自身的集成约定，证据范围不同，不足以推出整个组织已统一量化器实现。
7. **规范与实现存在版本漂移风险。** QAT.axera 无 tag、分支 10 个；`AXERA_QUANT_SPEC` 的快照提交均在建仓当天；PaddleOCR 引用的是 2025-10 的 YOLOv5 提交与 2026-06 的 QAT.axera 提交。任何"按规范实现"的说法都要绑定提交号才有意义。

### 4.2 对本项目的可复用清单

| 可复用对象 | 位置 | 价值 | 前置条件 |
| --- | --- | --- | --- |
| `AXQuantizer` + annotator 集合 | QAT.axera `utils/`（BSD-3-Clause） | 可复用的 PT2E 量化点标注实现，覆盖 Conv/MatMul/SDPA/Split 等 | 需固定 torch 2.6；annotator 覆盖范围随模型结构变化 |
| 合规校验器 | AXERA_QUANT_SPEC `src/`（MIT） | 导出物的第一道自动检查，可进 CI | 需 `-c` 才做数值检查 |
| 配置 schema 与命名约定 | QAT.Ultralytics `config-qat/`（AGPL） | 混合精度区域的表达方式、profile 与配置一一对应 | 许可证需评估；schema 可借鉴、代码不宜直接搬 |
| 部署验收流程 | QAT.Ultralytics `qat_deployment.md` | ONNX 验收 → 同名转换配置 → build → 板端对照 ORT | 依赖具体工具链版本 |
| 板端评测脚本 | QAT.Ultralytics.YOLOv5 `compile/val_on_board.py`、PaddleOCR `axera/eval_board_*.py` | 板端全量精度复算的写法 | 需对应芯片与 axengine 运行时 |
| 跨框架迁移方法 | QAT.PaddleOCR `converter/` + `pytorchocr/` | Paddle→PyTorch 权重映射与浮点对齐经验 | 体量大，按模型裁剪 |

### 4.3 局限性与待确认

<a id="limitations"></a>

**未做的验证（本文所有数字均为仓库自述，未在设备上复现）**：

1. 未运行任何仓库的训练/导出/编译流程；精度表中的数字全部来自 README 与本仓文档（S4）。
2. `QAT.PaddleOCR` 全仓 tarball 因网络带宽限制未在下笔前下载完成（收尾时仍在后台下载），其代码级结论依赖 contents API 取到的 `README.md`、`axera/README.md`、`UPSTREAM.md`、`qarepvgg_quantization_reference.md`、`configs/qat/base_u8s8.json` 与完整文件树，**未逐文件阅读 `bridge.py`、`onnx_export.py` 等大文件**。
3. 远端缓存中的 `QAT.axera` 是浅克隆（仅 1 个提交），历史结论取自 API 的最近 5 次提交，未做完整历史分析。
4. `yolov5-qat` 与上游 Ultralytics YOLOv5 的差异未逐文件 diff；本文只依据其 `README_QAT.md` 自述。
5. 3.1.2 节中 GPTQ 系列与 PTQ demo 两类仅依据仓库描述字段（S4），未读源码；pulsar2-docs 与 Magnetar 已在复核轮补读文档。
6. 未验证各仓库在具体芯片（AX650/AX620E/AX615/AX637…）上的可用位宽组合；README 中的芯片与位宽散落在多处，尚未汇总成矩阵。
7. 未评估 AGPL-3.0 对本项目分发方式的具体影响，仅标注许可证事实。

**建议后续补充**：

- 对 QAT.axera `4603b160` 与当前 `main` 的 `ax_quantizer*.py` 做 diff，核对 PaddleOCR vendored 版本与所选参考版本的差异；
- 汇总"位宽 × 芯片 × 模型"支持矩阵，来源限定为各仓 README 的实测段落；
- 补齐 PaddleOCR 全仓并按 3.2.4 节结论抽样验证 `bridge.py` 的图域行为。

## 5. 结论

本文按"组织级筛选 → 逐仓取证 → 交叉溯源"的方法，对 AXERA-TECH 组织 157 个公开仓库（2026-11-06 快照）中的 QAT 相关仓库做了证据导向的盘点，对第 1.2 节的四个调研问题回答如下：

1. 在本次筛选并核实的调查对象中，包含 QAT 代码的现行仓有 4 个（QAT.axera、QAT.Ultralytics、QAT.Ultralytics.YOLOv5、QAT.PaddleOCR），另有 1 个历史 Eager Mode 原型（yolov5-qat）与 1 个量化规范仓（AXERA_QUANT_SPEC）；其余候选主要涉及 PTQ、GPTQ 权重量化、工具链文档或辅助集成，完整功能仍需逐仓核实。
2. 现行四仓统一走 PyTorch PT2E 路线（`prepare_qat_pt2e` → `convert_pt2e` → QuantONNX），位宽与混合精度通过 `global_config` + `regional_configs` 两层 JSON 配置表达，导出物由 Pulsar2 ≥3.4 以 `QuantONNX` 类型直接编译。
3. 已核实的复用关系以 QAT.axera 为共同参考：YOLOv5 经 gitlink 固定 `804845dd`，PaddleOCR 经 vendor 记录固定 `4603b160` 与 YOLOv5 的 `325fef79`，Magnetar 文档在自身集成流程中指定 QAT.axera；本次查阅的记录未建立历史仓 `yolov5-qat` 的下游复用关系。
4. 精度证据均为仓库自述（S4）：PaddleOCR 与 QAT.axera 提供了可进一步核对的评估口径，但跨仓数字比较仍需先统一数据集、配置、预处理及运行环境。

对本项目而言，候选复用对象包括 QAT.axera 的量化器与 AXERA_QUANT_SPEC 的合规校验器，可借鉴的是 QAT.Ultralytics 的配置 schema 与部署验收流程；AGPL-3.0 仓的代码复用需单独评估。全部待验证项与后续补证计划见第 4.3 节。

## 参考文献

<a id="references"></a>

| 编号 | 来源 | 快照位置 |
| --- | --- | --- |
| R1 | [AXERA-TECH 组织](https://github.com/AXERA-TECH) 与 [组织仓库 API](https://api.github.com/orgs/AXERA-TECH/repos)（快照：157 个公开仓库，含 `created_at`/`pushed_at`/`license`/`fork`/`topics`） | `meta/`、`cache/qat-audit-20261106/org-repos-30-page-*.json` |
| R2 | [QAT.axera@4195cbd](https://github.com/AXERA-TECH/QAT.axera/tree/4195cbd6f19f)（2026-08-04）：`README.md`、`minimum/minimum_demo.py`、`resnet50/train.py`、`utils/ax_quantizer*.py` | `repos/QAT.axera/` |
| R3 | [pulsar2/README.md@4195cbd](https://github.com/AXERA-TECH/QAT.axera/blob/4195cbd6f19f/pulsar2/README.md)：pulsar2 ≥3.4、ResNet50 精度表、4w8f 编译说明 | 同上 |
| R4 | [CONFIG.md@4195cbd](https://github.com/AXERA-TECH/QAT.axera/blob/4195cbd6f19f/CONFIG.md)：混合精度配置、`module_type` 限制（L627-628） | 同上 |
| R5 | [QAT.Ultralytics@4c9f2a9](https://github.com/AXERA-TECH/QAT.Ultralytics/tree/4c9f2a9413cf)（2026-10-30）：`README.md`、`train_qat.py`、`export.py`、`config-qat/`、`.codex/skills/` | `repos/QAT.Ultralytics/` |
| R6 | [axera-npu/qat_deployment.md@4c9f2a9](https://github.com/AXERA-TECH/QAT.Ultralytics/blob/4c9f2a9413cf/axera-npu/qat_deployment.md)：任务矩阵、配置对应表、验收与常见问题 | 同上 |
| R7 | [axera-npu/quantizer_configuration.md@4c9f2a9](https://github.com/AXERA-TECH/QAT.Ultralytics/blob/4c9f2a9413cf/axera-npu/quantizer_configuration.md)：6 类新增配置能力、Attention S8 策略 | 同上 |
| R8 | [MODEL_CHANGES.md@4c9f2a9](https://github.com/AXERA-TECH/QAT.Ultralytics/blob/4c9f2a9413cf/MODEL_CHANGES.md)：per-scale head 与 QDQ 修复 | 同上 |
| R9 | [QAT.Ultralytics.YOLOv5@1132ccc](https://github.com/AXERA-TECH/QAT.Ultralytics.YOLOv5/tree/1132cccd3145660cda880edc9909df3b226f0215)（2026-09-16）：`README.md`、`qat_readme.md`、`qat_base_ptq.py`、`compile/`（`compiled.axmodel`、`yolov5s_8w8f_qdq.onnx`、`val_on_board.py`）、[`.gitmodules`](https://github.com/AXERA-TECH/QAT.Ultralytics.YOLOv5/blob/1132cccd3145660cda880edc9909df3b226f0215/.gitmodules) | `files/`、`trees/QAT.Ultralytics.YOLOv5.json` |
| R10 | [QAT.PaddleOCR@d3d1a20](https://github.com/AXERA-TECH/QAT.PaddleOCR/tree/d3d1a20e6af9)（2026-09-22）：`README.md`、`axera/README.md`、`configs/qat/`、`pytorchocr/quantization/`、`docs/architecture/qarepvgg_quantization_reference.md` | `files/`、`trees/QAT.PaddleOCR.json` |
| R11 | [pytorchocr/quantization/UPSTREAM.md@d3d1a20](https://github.com/AXERA-TECH/QAT.PaddleOCR/blob/d3d1a20e6af9/pytorchocr/quantization/UPSTREAM.md)：vendor 记录（QAT.axera `4603b160`、YOLOv5 `325fef79`）与本地改动 | 同上 |
| R12 | [yolov5-qat@911fb6d](https://github.com/AXERA-TECH/yolov5-qat/tree/911fb6d11d67)（2024-09-10）：[README_QAT.md](https://github.com/AXERA-TECH/yolov5-qat/blob/911fb6d11d67/README_QAT.md)、`export_qat.py` | `repos/yolov5-qat/` |
| R13 | [AXERA_QUANT_SPEC@d84e6ca](https://github.com/AXERA-TECH/AXERA_QUANT_SPEC/tree/d84e6ca5ffa9)（2026-08-04）：[README.md](https://github.com/AXERA-TECH/AXERA_QUANT_SPEC/blob/d84e6ca5ffa9/README.md)、[ax_quant_rules.md](https://github.com/AXERA-TECH/AXERA_QUANT_SPEC/blob/d84e6ca5ffa9/ax_quant_rules/ax_quant_rules.md)、`ax_quant_rules/ax_quant_spec.md`、`src/` | `repos/AXERA_QUANT_SPEC/` |
| R14 | [source/user_guides_config/config.md@3b12bc6](https://github.com/AXERA-TECH/pulsar2-docs/blob/3b12bc6fb34ff0e91f175b6d03dadde8a202c793/source/user_guides_config/config.md)（2026-11-06）：`model_type` 枚举 L29-30 | `files/pulsar2docs__config.md` |
| R15 | [Magnetar@34750d8](https://github.com/AXERA-TECH/Magnetar/tree/34750d8fe53bcd30f65a1f9e63316adb9216d910)（2026-11-05）：[docs/ax-knowledge.md](https://github.com/AXERA-TECH/Magnetar/blob/34750d8fe53bcd30f65a1f9e63316adb9216d910/docs/ax-knowledge.md) §QAT、[issues/yolo_quantization_and_compile.md](https://github.com/AXERA-TECH/Magnetar/blob/34750d8fe53bcd30f65a1f9e63316adb9216d910/issues/yolo_quantization_and_compile.md) | `files/magnetar__ax-knowledge.md`、`files/magnetar__yolo_quantization.md` |
| R16 | [QAT.axera@804845dd](https://github.com/AXERA-TECH/QAT.axera/tree/804845dd4ec9c00531247669eee3b8894e5511d9)（2025-08-28，“support pixel shuffle (#37)”）：QAT.Ultralytics.YOLOv5 的 submodule 固定点 | `trees/QAT.Ultralytics.YOLOv5.json` 的 `commit` 条目 |

> 表中仓库链接均为固定提交（`tree/<sha>` 或 `blob/<sha>/<path>`），不指向会移动的默认分支；SHA 为快照时的默认分支头，除 `4603b160`、`325fef79`、`804845dd` 三处按 vendor/gitlink 记录单独固定。

## 附录 A. 复现命令（在 `devhost` 项目根执行）

```sh
cd ~/workspace/axera-qat-mcp/cache/qat-survey-20261106 || exit 1
mkdir -p trees dl
# 仓库树
curl -sS "https://api.github.com/repos/AXERA-TECH/QAT.Ultralytics/git/trees/4c9f2a9413cf?recursive=1" -o trees/QAT.Ultralytics.json
# 单文件（contents API，base64）
curl -sS "https://api.github.com/repos/AXERA-TECH/QAT.PaddleOCR/contents/README.md?ref=d3d1a20e6af9"
# 整仓（codeload；github.com 的 git 协议在本网络不通）
curl -sSL -o dl/QAT.axera.tgz "https://codeload.github.com/AXERA-TECH/QAT.axera/tar.gz/4195cbd6f19f"
```

## 编辑记录

| 项 | 内容 |
| --- | --- |
| 调研与初稿 | `dsh-tui`，模型 `axera/deepseek-flash`，在 Orca 可见终端中完成仓库调查与来源整理 |
| 论文式润色 | 2026-11-06 由 Kimi Code CLI（模型 `kimi-code/k3`）完成摘要、关键词、引言、方法、结果与分析、讨论、结论和参考文献的组织与语言润色 |
| 协调复核 | 根协调代理复核 vendor/gitlink 来源、模型指标口径与文档链接；按明确的名称/描述关键词匹配重算候选数为 20，记录见 `cache/qat-audit-20261106/selection-review.json`；将结论限定在实际查阅的材料范围 |
| 绘图与阅读版 | 流程图由 dgraph MCP 生成，ViewSpec/DSL、SVG、manifest 与 report 保存在本篇文档的资产目录；已检查 SVG 视觉布局；同名 HTML 由 `model-analysis` 技能渲染器生成 |
| 检查范围 | 157 个公开仓库的元数据筛选；6 个直接相关仓库的 README、配置、源码或文件树；2 个邻近工具链仓库的关键文档。PaddleOCR 的大文件实现未逐行审阅 |
| 未执行 | 训练、导出、编译、ONNX/设备推理、板端精度与时延复测，以及许可证法律评估 |
| 数据时效 | 2026-11-06 快照；后续使用时应重新核对版本、配置和硬件支持范围 |
