<img src="assets/goldmind.svg" width="76" alt="GoldMind Logo">

# GoldMind 黄金宏观研究终端

**以数据证据为基础的黄金与宏观研究工作台。**

GoldMind 整合历史商品分析、可复现情景推演、多角色结构化研究与 MCP 工具，为研究人员和开发者提供本地可运行的平台。

[English](../README.md) · [在线演示](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/) · [操作指南](usage.md)

[![GoldMind 研究终端](assets/goldmind-terminal.webp)](assets/goldmind-demo.gif)

[15 秒交互演示](assets/goldmind-demo.gif)

## 功能

| 模块 | 能力 |
|---|---|
| 历史研究 | 黄金、白银、铂金和布伦特原油的等长历史窗口比较、覆盖率审计及同期收益。 |
| 宏观因子 | FRED 与本地 CSV 扩展协议、滚动标准化、观察日期和来源校验。 |
| 情景沙盘 | 以用户设定的假设参数计算可复现蒙特卡洛路径分位数。 |
| 研究委员会 | 四阶段五角色证据审议、正反观点讨论、可配置轮数和可选模型证据选择。 |
| 版本管理 | SQLite 冻结、SHA-256 校验、假设变更对比及结果导出。 |
| 接入方式 | FastAPI、Typer CLI、原生 FastMCP stdio、响应式 TypeScript 终端。 |

历史观测与假设情景分开管理。项目面向研究与教学，情景分布反映给定假设下的模拟结果。

## 快速开始

直接使用[在线静态沙盘](https://md01322574668-collab.github.io/icerx-gold-factor-scenarios/demo/)。

本地 API 及 CLI（Python 3.11+）：

```bash
git clone https://github.com/md01322574668-collab/icerx-gold-factor-scenarios.git
cd icerx-gold-factor-scenarios
python -m pip install .
goldmind serve
```

访问 [API 文档](http://127.0.0.1:8000/docs) 或 [历史工作台](http://127.0.0.1:8000/workbench/)。

连接前端（Node 22，在第二个终端执行）：

```bash
cd web
npm ci
npm run dev
```

打开 Vite 地址，选择 Connected API。浏览器本地模式可独立进行假设探索。

开发环境：

```bash
uv sync --frozen --all-extras
uv run pytest -q
```

## 文档导航

- [操作指南](usage.md)：情景模型、版本、接口、MCP、本地容器。
- [历史商品研究工作台](historical-workbench.zh-CN.md)：数据准备、历史比较与 CLI。
- [数据及方法](../DATA.md) · [贡献指南](../CONTRIBUTING.md) · [版本记录](../CHANGELOG.md) · [实施记录](review-v2.1.md)

**MIT License** · Charlotte Taylor · icerx
