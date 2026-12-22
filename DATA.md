# Data provenance

- Publisher: World Bank, [Commodity Markets Pink Sheet](https://www.worldbank.org/en/research/commodity-markets),
  **Monthly prices (XLS)**. The official portal identifies the latest workbook.
- Fallback edition locator: [World Bank Commodities Price Data](https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/world-bank-commodities-price-data-the-pink-sheet),
  linked CMO-Historical-Data-Monthly.xlsx. A successful fetch can still contain
  old observations; inspect the reported month and discovery note.
- Metals: nominal US dollars per troy ounce; Brent: nominal US dollars per
  barrel. Values are published monthly benchmarks, not quotes at a specific
  instant, and may be revised. The source can have gaps and age differences by asset.
- The code does not redistribute the workbook. Its licensing does not alter the
  publisher's data terms, which are linked in the portal. Before rehosting a
  workbook or derived dataset, review the publisher's terms and any source-specific
  attribution/reuse restrictions.
- Test workbook cells are fabricated solely for deterministically testing the parser.
  They are neither application data nor representative financial numbers.
- The output contains the actual source link, retrieval timestamp, latest observation,
  workbook SHA-256 checksum and cache state. Locally supplied files get only a digest
  and an unverified provenance mode. Preserve the source edition independently if
  exact future reproduction is important.


## Local comparison edition

- Data catalogue: [World Bank, Commodity Prices – History and Projections](https://datacatalog.worldbank.org/search/dataset/0038238/commodity-prices-history-and-projections).
  The catalogue lists CC BY 4.0. The [World Bank dataset terms](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets)
  qualify third-party rights; this project does not apply the MITNC-1.0 software
  license to upstream data or provide data redistribution clearance.
- Actual source: the monthly historical XLSX linked by the
  [World Bank commodity markets portal](https://www.worldbank.org/en/research/commodity-markets),
  which is distinct from forecasts. A December 2026 edition is also linked from
  [this World Bank document record](https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/world-bank-commodities-price-data-the-pink-sheet).
- The workbook Description cites third-party price sources, including Bloomberg
  Finance L.P., Datastream, London Bullion Market, and London Platinum &
  Palladium Market for the metals series. Series definitions are published by
  the World Bank; the notes report that gold and platinum methodologies changed
  beginning June 2025. Do not infer like-for-like source methods across that break.
- No workbook or observation-level derivative is distributed in Git or the wheel.
  `gold-factor-freeze` acquires the source explicitly at runtime and derives a
  local 2019–2025 edition by dividing each series by its January 2019 benchmark,
  multiplying by 100, and rounding to eight decimals. That file is for local
  analysis; don't commit or redistribute it without verifying all applicable rights.
- Formats preserve source URL, timestamp and edition hash; the local file digest
  identifies the exact transformed edition. It is not a digital signature or
  verification of individual benchmark transactions. World Bank revisions can
  change results on subsequent downloads.

## Observation and interpretation boundary

Source timestamps, observation dates, and the digest of a transformed local file
answer different questions. Keep all three when citing an export. A descriptive
interpretation is not a new observation, and any illustrative or hypothetical
inputs must stay separate from World Bank data. A missing source or quote must
never be represented as zero, a model estimate, or a fabricated citation.

## Macro factor observations

The FRED provider uses the [official series observations API](https://fred.stlouisfed.org/docs/api/fred/series_observations.html)
with an operator-provided key. Built-in series:

| Series | Interpretation |
|---|---|
| [DFII10](https://fred.stlouisfed.org/series/DFII10) | 10-year inflation-indexed Treasury constant maturity yield (%) |
| [DTWEXBGS](https://fred.stlouisfed.org/series/DTWEXBGS) | Nominal broad U.S. dollar index |
| [T10YIE](https://fred.stlouisfed.org/series/T10YIE) | 10-year breakeven inflation rate (%) |

Each factor compares its latest available value with a trailing window of prior
observations. Factor scores are descriptive, and signed directions are explicit
assumptions rather than estimated gold-price sensitivities. The source is
historical and revision-aware, not a vintage database or live quote service.
Exact-window caching preserves the original acquisition timestamp and digest.
Operator-provided CSV observations are identified as local and unverified.

## Monetary-policy context

The optional [Federal Reserve Board monetary-policy RSS feed](https://www.federalreserve.gov/feeds/press_monetary.xml)
supplies recent official release titles, timestamps and links. The API retains
the feed's acquisition time and fingerprint; the source is separate from the
numerical scenario and does not create a sentiment score. The project distributes
no feed archive or third-party market series. Refer to the original publisher
for full announcement text.


## Extended five-factor profile

The configured `five` profile supplements the original three FRED factors with:

| Series | Source and transformation | Limits |
|---|---|---|
| AI_GPR | Matteo Iacoviello and Jonathan Tong (2026), *The AI-GPR Index: Measuring Geopolitical Risk using Artificial Intelligence*, working paper. [Source and downloads](https://www.matteoiacoviello.com/ai_gpr), [CC BY](https://creativecommons.org/licenses/by/4.0/). Read the daily GPR_AI column for the requested dates. | News-derived descriptive intensity, not a price prediction or event probability; revisions may occur. |
| CFTC_GOLD_MM_NET_PCT_OI | U.S. Commodity Futures Trading Commission, [Disaggregated Futures Only](https://publicreporting.cftc.gov/Commitments-of-Traders/Disaggregated-Futures-Only/72hh-3qpy), COMEX gold contract 088691. Compute 100 × (managed-money long − short) / total futures open interest. [CFTC web policy](https://www.cftc.gov/WebPolicy/index.htm). | Weekly position/report date, not publication date, ETF flows or central-bank purchases; no fixed directional score. |

The two fixed public endpoints are explicitly enabled, source bytes and timestamps
are identified, and the original three factors remain compatible. No external
dataset is distributed with the code. `source=public_macro` without a FRED key
does not imply five-source coverage. The profile uses descriptive rolling statistics,
not calibrated weights, causal elasticities or risk probabilities.

## Operator market history and official news

Operator-provided CSV files can contain `GOLD_SPOT_USD` and
`GOLD_FUTURES_USD` as dated USD-per-troy-ounce values. The operator must possess
source rights and define contract, timestamp/roll convention and price type. These
observations are separately identified as user-provided, not verified live quotes.

Optional bounded 72-hour official news metadata includes the Federal Reserve's
monetary policy feed and UK Foreign, Commonwealth & Development Office official
[announcements feed](https://www.gov.uk/search/news-and-communications?organisations%5B%5D=foreign-commonwealth-development-office).
It retains titles, publisher and official URL, and distinguishes publication
time from update time where only an update is supplied. UK government information
is subject to [Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)
and its exclusions. No article text is bundled, there is no inferred sentiment
score or trading signal; illustrative news is explicitly separate from observed data.
