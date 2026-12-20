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
