# axera-qat-mcp

`axera-qat-mcp` 面向 AXERA NPU 的 QAT 交付链路，目标是做量化规范与经验的权威入口，并提供一组确定性检查工具；核心组件是阶段流程控制器（stage flow controller，SFL），帮助使用方基于 [QAT.axera](https://github.com/AXERA-TECH/QAT.axera) 完成 QAT 流程。

本地维护需求、调研、设计与验收文档。源码仓已于 2026-11-30 建在 `devhost:~/workspace/axera-qat-mcp`，Python 服务、`ax_qat` CLI 与 stdio MCP 均从远端运行。各里程碑的实测结果见[阶段验收记录](docs/process/01_axera-qat-mcp_acceptance.md)。

## 入口

| 文件 | 内容 |
| --- | --- |
| [AGENTS.md](AGENTS.md) | 项目与文档约定：工作位置、目录结构、编号、路由、内容规范、HTML、cache 与远端操作 |
| [docs/README.md](docs/README.md) | 文档总路由：按主题登记文档用途、状态与链接 |
| [docs/analysis/00_axera-qat_repository-survey.md](docs/analysis/00_axera-qat_repository-survey.md) | AXERA-TECH 组织 QAT 相关仓库调研（含 [HTML 阅读版](docs/analysis/00_axera-qat_repository-survey.html)） |
| [docs/design/00_axera-qat-mcp_requirements.md](docs/design/00_axera-qat-mcp_requirements.md) | 需求说明草案：定位与边界、八段接入流程、验收与回退规则 |

本页只作简介与入口，不登记单篇文档；逐篇登记见文档总路由。
