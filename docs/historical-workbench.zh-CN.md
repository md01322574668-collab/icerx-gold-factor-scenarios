# icerx 商品窗口实验室

[English README](historical-workbench.md) · 软件：MITNC-1.0 · 作者：Charlotte Taylor

这是一套在本地运行的历史研究工具，比较黄金、白银、铂金和布伦特原油在两个等长月份窗口的价格指标、数据缺口与月度变动相关性。它不预测价格，不输出买卖建议，也不将历史相关性解释为因果关系。

## 安装与首次运行

支持 Python 3.11–3.13。第一次准备历史版需要联网，但不用注册账号、配置 API Key 或调用大模型：

```bash
python -m pip install .
gold-factor-freeze
uvicorn gold_api:app --host 127.0.0.1 --port 8000
```

打开 [http://127.0.0.1:8000/workbench/](http://127.0.0.1:8000/workbench/)。
预设比较 2019 和 2022 的全年月度数据；修改起止月份后，可以查看等比例折线、月度明细、
完整样本相关性和缺失数据，并导出带来源的 CSV、JSON。两个窗口都必须在数据版覆盖区间
内，依时间先后排列、不重叠、且长度相同（3–120 个自然月）。界面离线使用时仍需运行所列
本地服务；默认不加载外部脚本或自动下载数据。

## 如何理解结果

- **指数**：以每个窗口的第一个自然月为 100。该月缺价便不绘制对应资产的整条指数线，
  绝不会暗中换用后面的月份。
- **月度变动**：两个相邻月份都必须在窗口内且有报价。缺价不补零、不前向填充。
- **首末变化**：首尾均有报价才计算；中间仍可能有缺口，应与覆盖表一起理解。
- **相关性**：同一窗口中，只采用四种商品都有有效月度变动的日期，分别计算每个商品与
  黄金的 Pearson 相关系数。样本少于三个或变量为常量时返回空值。样本量小并不能支持
  强结论，历史相关性也不是对未来价格的预测。
- **数据一致性**：时长相同不等于季节相同。世界银行工作簿说明黄金和铂金自 2025 年
  6 月起调整基准方法，跨这个时间点解释结果须格外谨慎。

## 明确选择数据源

| 模式 | 行为 |
| --- | --- |
| `frozen`（默认） | 使用 `gold-factor-freeze` 准备的本地 2019–2025 年版。使用时不联网，需主动更新。同一版用同一批数据出报告。 |
| `current` | 访问已有有效缓存或官方 HTTPS 来源。数据源失败时，仅在缓存策略允许的情况下使用明确标记的旧缓存。 |
| `cache-only` | 只读普通缓存，完全不联网。若未准备，可先运行 `gold-factor-scenarios --refresh --months 6 --json` 再离线使用。 |
| `local-workbook`（命令行） | 使用操作员自行提供的 XLSX；本工具不会证明该文件是官方原版。 |

切换模式是显式的。缺少本地历史版时，界面会给准备步骤，不偷偷使用示例或其他来源。
可通过 `GOLD_EDITION_PATH` 统一命令行和服务端读取的本地版路径：

```bash
gold-factor-compare --a-start 2019-01 --a-end 2019-12 --b-start 2022-01 --b-end 2022-12
gold-factor-compare --csv > comparison.csv
gold-factor-compare --mode local-workbook --snapshot /path/to/your.xlsx
curl 'http://127.0.0.1:8000/api/v2/edition?mode=frozen'
curl 'http://127.0.0.1:8000/api/v2/compare.csv?mode=frozen'
```

原来的 `gold-factor-scenarios` 及 `/api/v1/report`、`/api/v1/report.csv`、
`/api/v1/quality` 保留。若接入自动化，可在 [本地 OpenAPI 文档](http://127.0.0.1:8000/docs)
查看 v1、v2 接口定义。服务默认通过本机回环访问；如果自行公开部署，须额外安排授权、
访问频率控制和 HTTPS。

## 来源与许可

数据来自[世界银行 Pink Sheet 月度历史工作簿](https://www.worldbank.org/en/research/commodity-markets)。
本地版和导出包含获取时间、源工作簿 SHA-256 与本地派生文件的 SHA-256（如适用），用于
区分不同版本，而不是证明原始数据点不存在误差。工作簿也列有第三方价格来源；软件采用
MITNC-1.0，**不代表上游数据采用该许可证 或已获第三方再分发许可**。产品代码及安装包不附真实价格
工作簿，也不附任何逐月派生数据。首次准备后保存在用户本地，请勿直接提交或再分发数据。
完整说明见 [DATA.md](../DATA.md)。

## 测试与贡献

```bash
python -m pip install '.[dev]'
python -m pytest -q
```

日常测试不需要互联网；小型模拟记录仅用于验证缺口与极端情况，并不作为产品数据。需要
验证真实数据时请主动运行 `gold-factor-freeze`，核对来源指纹与工作簿时间。提交问题时，
请只附命令和来源摘要，不要贴出受限数据或私有路径。开发流程见 [CONTRIBUTING.md](../CONTRIBUTING.md)。
