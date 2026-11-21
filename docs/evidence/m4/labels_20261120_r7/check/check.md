# Label check (label_check_v1)

Labels: `ingest_outputs/labels/labels_20261120_r7/labels.parquet`
Previous: `ingest_outputs/labels/labels_20261120_r6/labels.parquet`

Rows checked 182,060 (development 178,440, live 1,047, purged 2,573); held-out rows not loaded 28,775. Scored rows the plausibility check cannot judge: {'(none)': 12836, 'capex_level_usd': 4643, 'capex_to_revenue_pct': 114, 'capex_yoy_pct': 31}.

**0 error(s), 3 warning(s).**

- **warning** `realized_near_guidance`: realized value far from the guidance midpoint (usd levels outside 0.5x-2.0x; percent quantities more than 25 points; bps more than 1000; usd changes more than 25% of the base period): check the fact, period, unit and extracted number (yoy_pct 62, level 13, yoy_usd 2, qoq_pct 1) (78 rows)
  - {'proposition_id': '015a03381f0956287697#1', 'cik': '0001136869', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'fulfilled', 't0_date': '2022-02-07', 'resolved_at': '2023-02-24'}
  - {'proposition_id': '028e30469a1a4dc6493a#1', 'cik': '0000078239', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-04-01', 'resolved_at': '2021-03-31'}
  - {'proposition_id': '02ee1ee11c478ddb5816#1', 'cik': '0001018840', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-03-05', 'resolved_at': '2020-06-10'}
- **warning** `fulfilled_share_shift`: development/capex: fulfilled share 0.437 (n 4246) -> 0.307 (n 4246)
- **warning** `fulfilled_share_shift`: purged/capex: fulfilled share 0.482 (n 548) -> 0.263 (n 548)

## Diff against the previous run (visible rows)

Common rows 182,060; added 0; removed 0. Columns compared: split, verdict, reason, realized, fact_accession, resolved_at, withdrawn_at, dir_verdict, dir_split.

| column | old | new | rows | examples |
|---|---|---|---|---|
| verdict | fulfilled | not_fulfilled | 1,016 | 0097fee48804140ba3b9#2, 0097fee48804140ba3b9#3, 00cf5bc3433a995f8a08#1 |
| verdict | not_fulfilled | fulfilled | 341 | 0037705e032d5f247609#1, 009ffeff28c3da0cf2b9#1, 013052ccff47bf8117c0#1 |
