# Label check (label_check_v1)

Labels: `ingest_outputs/labels/labels_20261124_r1/labels.parquet`
Previous: `/Users/brianfan/Desktop/Harvard/AC215/ac215_Jet2Holidy/.claude/worktrees/m401-r2/ingest_outputs/labels/labels_20261123_r2/labels.parquet`

Rows checked 187,318 (development 183,505, live 1,185, purged 2,628); held-out rows not loaded 31,723. Scored rows the plausibility check cannot judge: {'(none)': 13415, 'capex_level_usd': 4693, 'capex_to_revenue_pct': 114, 'capex_yoy_pct': 31}.

**0 error(s), 1 warning(s).**

- **warning** `realized_near_guidance`: realized value far from the guidance midpoint (usd levels outside 0.5x-2.0x; percent quantities more than 25 points; bps more than 1000; usd changes more than 25% of the base period): check the fact, period, unit and extracted number (yoy_pct 62, level 17, yoy_usd 2, qoq_pct 1) (82 rows)
  - {'proposition_id': '015a03381f0956287697#1', 'cik': '0001136869', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'fulfilled', 't0_date': '2022-02-07', 'resolved_at': '2023-02-24'}
  - {'proposition_id': '028e30469a1a4dc6493a#1', 'cik': '0000078239', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-04-01', 'resolved_at': '2021-03-31'}
  - {'proposition_id': '02ee1ee11c478ddb5816#1', 'cik': '0001018840', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-03-05', 'resolved_at': '2020-06-10'}

## Diff against the previous run (visible rows)

Common rows 187,108; added 210; removed 104. Columns compared: split, verdict, reason, realized, fact_accession, resolved_at, withdrawn_at, dir_verdict, dir_split.

No value changed on the common rows.
