<img src="assets/goldmind.svg" width="76" alt="GoldMind 标志">

# GoldMind

**面向黄金与宏观经济情景的源码可见的研究终端。**

在本地工作台中探索历史商品区间、五维宏观因子、固定种子的蒙特卡洛情景及双语证据审议。

[![在线演示](https://img.shields.io/badge/Live_demo-Explore_GoldMind-087E8B)](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/)
[![Verify](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml/badge.svg)](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/md01322574668-collab/icerx-gold-factor-scenarios)](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/releases/latest)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](../LICENSE)
· [English](../README.md)

[在线演示](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/) · [使用指南](usage.md) · [数据及方法](../DATA.md) · [MCP](mcp-distribution.md)

**[事后评分方法](scorecard.md)** · 30 天评估 · 尚无已评分的公开样本。

![GoldMind 情景研究终端交互演示](assets/goldmind-demo.webp)

## 快速开始

直接体验在线演示，或安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 后运行固定版本的本地 API 和命令行：

```bash
uvx --from 'gold-factor-scenarios @ git+https://github.com/md01322574668-collab/icerx-gold-factor-scenarios.git@v3.1.0' goldmind serve
```

[API 文档](http://127.0.0.1:8000/docs) · [历史商品工作台](http://127.0.0.1:8000/workbench/)。
完整的连接式终端：

```bash
git clone https://github.com/md01322574668-collab/icerx-gold-factor-scenarios.git
cd icerx-gold-factor-scenarios
docker compose up --build
```

打开[本地终端](http://127.0.0.1:8080/)。Python 环境和前端开发方式参见[使用指南](usage.md)。

## 研究工作台

| 工作流 | 功能 |
|---|---|
| 历史研究 | 黄金、白银、铂金与布伦特原油的同期区间、覆盖率及收益比较。 |
| 宏观环境 | 实际利率、广义美元、盈亏平衡通胀、地缘风险代理指标与 CFTC 黄金持仓，保留数据来源。 |
| 情景沙盘 | 固定随机种子的蒙特卡洛路径分位数、贡献图及参数调节。 |
| 研究委员会 | 量化锚定、上下文、多空审议和综合策略，支持中英文报告。 |
| 前瞻情景评估 | 对预先登记的情景匹配事后实际观测，计算 MAPE、区间覆盖率及方向命中率。 |
| 版本归档 | SQLite 内容哈希存储、版本比较、导出及研究流续接。 |
| 系统接入 | FastAPI、Typer CLI、本地 FastMCP stdio 与 TypeScript 网页终端。 |

历史观测与假设情景采用独立工作流。五维因子提供研究背景，模拟分布取决于操作者设定的假设。
官方数据与新闻元数据按配置启用。

## MCP 快速接入

将以下配置添加到 Claude Desktop 或 Cursor（需要 uv，首次运行会解析依赖）：

```json
{
  "mcpServers": {
    "goldmind": {
      "command": "uvx",
      "args": [
        "--from",
        "gold-factor-scenarios[mcp] @ git+https://github.com/md01322574668-collab/icerx-gold-factor-scenarios.git@v3.1.0",
        "goldmind-mcp"
      ]
    }
  }
}
```

也可从[正式版本](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/releases/latest)下载 UV 运行时 MCPB。
[客户端配置、归档及分发说明](mcp-distribution.md)。

## 架构

```mermaid
flowchart LR
  H[历史数据源] --> P[数据源注册中心]
  P --> F[五维宏观环境]
  H --> W[历史研究工作台]
  A[情景假设] --> Q[固定种子模拟]
  Q --> S[SQLite 存储库]
  Q --> R[研究编排]
  F --> API[模块化 FastAPI]
  R --> API
  S --> API
  Q --> API
  API --> WEB[TypeScript 终端]
  Q --> CLI[Typer CLI]
  S --> MCP[FastMCP]
  R --> MCP
```

## 文档导航

[使用指南](usage.md) · [历史商品研究工作台](historical-workbench.zh-CN.md) · [数据及方法](../DATA.md)
· [评分方法](scorecard.md) · [安全规范](../SECURITY.md) · [兼容与迁移](compatibility.md) · [贡献指南](../CONTRIBUTING.md) · [版本记录](../CHANGELOG.md)。

**MITNC-1.0** · Charlotte Taylor · icerx

## 许可证

本分支中项目版权人拥有的代码与文档，自 2026-12-22 起采用
[MIT + No Claude（MITNC-1.0）](../LICENSE)，SPDX 自定义标识为
`LicenseRef-MITNC-1.0`。这是源码可见协议，并非 OSI 认可的开源许可证。
此前按 MIT 发放的版本保留原有许可权利；历史标签、发行制品、第三方代码、
依赖许可证及上游数据条款保持不变。独立使用者使用工具的边界以协议第 2(c) 条为准。
