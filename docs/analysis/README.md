# analysis/ 主题分路由

本目录登记 `axera-qat-mcp` 的调研、评审、兼容性 / 性能分析与实验记录。规则见根 [AGENTS.md](../../AGENTS.md)，总路由见 [docs/README.md](../README.md)。

**范围**：上游 AXERA QAT 仓库调研与证据、方案对比、问题定位与实验结果。设计提议与需求在 [design/](../design/README.md)。

## 文档

| 编号 | 文档 | 用途 | 状态 |
| --- | --- | --- | --- |
| 00 | [AXERA-TECH QAT 相关仓库调研](00_axera-qat_repository-survey.md) · [HTML 阅读版](00_axera-qat_repository-survey.html) | 组织内 QAT 仓库的定位、技术路线、精度证据、代码血缘与未验证项；论文格式润色版 | 完成（2026-11-06），仓库自述数据未在本机复现 |
| 01 | [Core 与恢复流程的设计符合性审查](01_axera-qat-mcp_design-conformance.md) · [HTML 阅读版](01_axera-qat-mcp_design-conformance.html) | 将需求、架构和五份详设与远端实现、磁盘实物及返工复测对应 | Core 与恢复已通过返工复验，含公开范围与旧运行接手实测（2026-11-30） |

## 资源

| 路径 | 内容 |
| --- | --- |
| [assets/00_axera-qat_repository-survey/](assets/00_axera-qat_repository-survey/) | 调研图的可复现 ViewSpec / DSL、SVG 与生成清单，图内文本用英文 |

## 维护

- 新建文档取本目录已用最大编号加一（当前为 `01`，下一篇是 `02`），命名遵循 `NN_axera-qat_<subtopic>.md` 或 `NN_axera-qat-mcp_<subtopic>.md`。
- 新增、删除、移动或重命名后同步本页与 [docs/README.md](../README.md)，不保留失效条目。
- 正文更新后重新渲染同名 HTML，页面 SHA-256 与 Markdown 一致。
