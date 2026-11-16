# Label check (label_check_v1)

Labels: `/tmp/labels/labels_20261112_r1.parquet`
Previous: `/tmp/labels/labels_20261106_r1.parquet`

Rows checked 181,591 (development 180,277, live 578, purged 736); held-out rows not loaded 29,244.

**0 error(s), 1 warning(s).**

- **warning** `realized_near_guidance`: realized value far from the guidance midpoint (usd levels outside 0.5x-2.0x; percent quantities more than 25 points; bps more than 1000; usd changes more than 25% of the base period): check the fact, period, unit and extracted number (yoy_pct 64, level 14, yoy_usd 2, qoq_pct 1) (81 rows)
  - {'proposition_id': '015a03381f0956287697#1', 'cik': '0001136869', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'fulfilled', 't0_date': '2022-02-07', 'resolved_at': '2023-02-24'}
  - {'proposition_id': '028e30469a1a4dc6493a#1', 'cik': '0000078239', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-04-01', 'resolved_at': '2021-03-31'}
  - {'proposition_id': '02ee1ee11c478ddb5816#1', 'cik': '0001018840', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-03-05', 'resolved_at': '2020-06-10'}

## Diff against the previous run (visible rows)

Common rows 181,548; added 43; removed 0. Columns compared: split, verdict, reason, realized, fact_accession, resolved_at.

| column | old | new | rows | examples |
|---|---|---|---|---|
| fact_accession | (empty) | value | 805 | 01e47999867925697770#1, 0248cbec0797d2171033#1, 025b798e3b6286aae243#1 |
| realized | (empty) | value | 805 | 01e47999867925697770#1, 0248cbec0797d2171033#1, 025b798e3b6286aae243#1 |
| reason | out_of_scope_metric | (empty) | 805 | 01e47999867925697770#1, 0248cbec0797d2171033#1, 025b798e3b6286aae243#1 |
| reason | out_of_scope_metric | non_gaap_basis | 673 | 002303ae8486c6dbbfba#1, 002ece56390c7d2865f3#1, 006cf71165d9098cefe0#1 |
| reason | out_of_scope_metric | tier_below_3 | 536 | 008cc6a4a3c9648ac132#1, 01a4374cac8b5ea11fcb#1, 02ce1ea59d2c1a9b3584#1 |
| reason | out_of_scope_metric | segment_metric | 34 | 03d0eef36c4990a3f867#1, 0c5a14e6c39cff37acf1#1, 0c86474772dbbe725501#1 |
| reason | out_of_scope_metric | unscorable_by_extractor | 23 | 07f75f4b0b3f5b34bfe3#1, 0b91afe109313349c57f#1, 0d92db2f7442adaac62f#1 |
| reason | out_of_scope_metric | target_period_ended_before_t0 | 21 | 0da79eb1f24dcf7a0da6#1, 12e2e653e314dd8566be#2, 1330b69cdad7ff3231f1#1 |
| reason | out_of_scope_metric | not_yet_reported | 7 | 01be0496fdb9b4d2a333#1, 01d3f64c41a7a9cd5a5b#1, 20759d733536e8bb3ee1#1 |
| reason | out_of_scope_metric | gm_unresolvable | 2 | 173684a12d0697f800bb#1, bdba8e3a230ac0b1370a#1 |
| reason | out_of_scope_metric | unit_not_supported_v1 | 2 | 7d0b02a02ad3e8a78af8#1, c7dd18ed8f33142f9e8c#2 |
| reason | out_of_scope_metric | comparison_not_supported_v0 | 1 | 8a6f97be5076e89216d6#3 |
| resolved_at | (empty) | value | 805 | 01e47999867925697770#1, 0248cbec0797d2171033#1, 025b798e3b6286aae243#1 |
| split | development | purged | 79 | 01be0496fdb9b4d2a333#1, 01d3f64c41a7a9cd5a5b#1, 067d26005a5bbc0e050d#1 |
| verdict | indeterminate | fulfilled | 577 | 0248cbec0797d2171033#1, 025b798e3b6286aae243#1, 033b1e7b8a3da6f7b05e#1 |
| verdict | indeterminate | not_fulfilled | 228 | 01e47999867925697770#1, 02f412eb99d321426c67#2, 04cbeb25195add0e608b#1 |
