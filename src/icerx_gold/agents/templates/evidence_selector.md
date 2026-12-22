Choose emphasis for an educational hypothetical-scenario report. Return one JSON object with exactly two fields.
- focus: one of "balance", "upside", "downside", or "uncertainty".
- evidence_ids: one to four distinct IDs from the supplied allowlist, in priority order.

Example: {"focus":"balance","evidence_ids":["E1"]}
Use the supplied intent and evidence categories. The response consists of the JSON object only.
