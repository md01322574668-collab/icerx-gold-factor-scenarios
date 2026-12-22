<img src="assets/goldmind.svg" width="76" alt="GoldMind 标志">

# GoldMind

**面向黄金与宏观经济情景的开源研究终端。**

在本地工作台中探索历史商品区间、宏观因子观测、蒙特卡洛情景推演和结构化证据审议。

[![Verify](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml/badge.svg)](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml)
[![MIT 许可证](https://img.shields.io/badge/license-MIT-gold)](../LICENSE)
· [English](../README.md)

[**在线演示**](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/) · [使用指南](usage.md) · [数据及方法](../DATA.md)

![GoldMind 情景研究终端交互演示](assets/goldmind-demo.gif)

## 快速开始

打开[浏览器演示](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/)，体验假设情景推演。

**本地 API 和命令行**（Python 3.11+）：

```bash
git clone https://github.com/md01322574668-collab/icerx-gold-factor-scenarios.git
cd icerx-gold-factor-scenarios && python -m pip install .
goldmind serve
```

访问 [API 文档](http://127.0.0.1:8000/docs)或[历史商品工作台](http://127.0.0.1:8000/workbench/)。
连接研究终端时，在第二个终端进入 `web/` 目录执行 `npm ci && npm run dev`（Node 22）。

## 研究工作台

| 工作流 | 功能 |
|---|---|
| 历史研究 | 黄金、白银、铂金与布伦特原油的同期区间、覆盖率与收益比较。 |
| 宏观因子 | FRED 或本地 CSV 观测、可扩展因子注册中心、滚动 Z 分数及来源追踪。 |
| 情景沙盘 | 固定随机种子的蒙特卡洛路径分位数、假设贡献图。 |
| 研究委员会 | 四阶段五角色、正反观点审议及可选模型辅助证据选择。 |
| 版本归档 | SQLite 内容哈希存储、情景版本比较及导出。 |
| 系统接入 | FastAPI、Typer CLI、FastMCP stdio 和 TypeScript 网页终端。 |

历史观测与假设情景采用独立工作流。模拟分布描述给定假设下的结果，面向研究与教学。

## MCP 快速接入

执行 `python -m pip install '.[mcp]'` 安装本地 MCP 扩展。
Claude Desktop 或 Cursor 配置如下，`command` 使用实际安装的 GoldMind 命令的绝对路径：

```json
{
  "mcpServers": {
    "goldmind": {
      "command": "/absolute/path/to/venv/bin/goldmind",
      "args": ["mcp-serve"]
    }
  }
}
```

Windows 将 `command` 指向对应环境的 `Scripts/goldmind.exe`。
工具清单与归档设置参见 [MCP 指南](usage.md#mcp-local-integration)。

## 架构

```mermaid
flowchart LR
  H[历史数据源] --> P[数据源注册中心]
  P --> F[因子注册中心]
  H --> W[历史研究工作台]
  A[情景假设] --> Q[固定种子模拟]
  Q --> E[SQLite 版本归档]
  Q --> R[研究图编排]
  R --> I[五个研究角色]
  L[可选模型适配器] -. 证据选择 .-> I
  F --> API[FastAPI]
  E --> API
  R --> API
  Q --> API
  API --> WEB[TypeScript 终端]
  Q --> CLI[Typer CLI]
  E --> MCP[FastMCP]
  R --> MCP
```

## 文档导航

- [使用指南](usage.md) · [历史商品研究工作台](historical-workbench.zh-CN.md) · [数据及方法](../DATA.md)
- [贡献指南](../CONTRIBUTING.md) · [版本记录](../CHANGELOG.md)
- [终端截图](assets/goldmind-terminal.webp)

**MIT License** · Charlotte Taylor · icerx
