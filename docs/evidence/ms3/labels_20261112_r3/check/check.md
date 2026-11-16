# Label check (label_check_v1)

Labels: `/tmp/labels/labels_20261112_r3.parquet`
Previous: `/tmp/labels/labels_20261112_r2.parquet`

Rows checked 181,579 (development 180,288, live 566, purged 725); held-out rows not loaded 29,256.

**0 error(s), 1 warning(s).**

- **warning** `realized_near_guidance`: realized value far from the guidance midpoint (usd levels outside 0.5x-2.0x; percent quantities more than 25 points; bps more than 1000; usd changes more than 25% of the base period): check the fact, period, unit and extracted number (yoy_pct 62, level 13, yoy_usd 2, qoq_pct 1) (78 rows)
  - {'proposition_id': '015a03381f0956287697#1', 'cik': '0001136869', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'fulfilled', 't0_date': '2022-02-07', 'resolved_at': '2023-02-24'}
  - {'proposition_id': '028e30469a1a4dc6493a#1', 'cik': '0000078239', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-04-01', 'resolved_at': '2021-03-31'}
  - {'proposition_id': '02ee1ee11c478ddb5816#1', 'cik': '0001018840', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-03-05', 'resolved_at': '2020-06-10'}

## Diff against the previous run (visible rows)

Common rows 181,579; added 0; removed 0. Columns compared: split, verdict, reason, realized, fact_accession, resolved_at, withdrawn_at.

No value changed on the common rows.
