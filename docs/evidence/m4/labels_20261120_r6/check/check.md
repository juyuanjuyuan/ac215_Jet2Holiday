# Label check (label_check_v1)

Labels: `ingest_outputs/labels/labels_20261120_r6/labels.parquet`
Previous: `ingest_outputs/labels/labels_20261120_r5/labels.parquet`

Rows checked 182,060 (development 178,440, live 1,047, purged 2,573); held-out rows not loaded 28,775. Scored rows the plausibility check cannot judge: {'(none)': 12836, 'capex_level_usd': 4643, 'capex_to_revenue_pct': 114, 'capex_yoy_pct': 31}.

**0 error(s), 1 warning(s).**

- **warning** `realized_near_guidance`: realized value far from the guidance midpoint (usd levels outside 0.5x-2.0x; percent quantities more than 25 points; bps more than 1000; usd changes more than 25% of the base period): check the fact, period, unit and extracted number (yoy_pct 62, level 13, yoy_usd 2, qoq_pct 1) (78 rows)
  - {'proposition_id': '015a03381f0956287697#1', 'cik': '0001136869', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'fulfilled', 't0_date': '2022-02-07', 'resolved_at': '2023-02-24'}
  - {'proposition_id': '028e30469a1a4dc6493a#1', 'cik': '0000078239', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-04-01', 'resolved_at': '2021-03-31'}
  - {'proposition_id': '02ee1ee11c478ddb5816#1', 'cik': '0001018840', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-03-05', 'resolved_at': '2020-06-10'}

## Diff against the previous run (visible rows)

Common rows 181,579; added 481; removed 0. Columns compared: split, verdict, reason, realized, fact_accession, resolved_at, withdrawn_at, dir_verdict, dir_split.

| column | old | new | rows | examples |
|---|---|---|---|---|
| dir_verdict | indeterminate | fulfilled | 77 | 0169f4dc0470cfe2bae4#1, 0169f4dc0470cfe2bae4#2, 04e75db4233fae88e677#1 |
| dir_verdict | indeterminate | withdrawn | 2 | 3459724f90dd52f63e91#2, b6ec2cc0b517d4b4fa4e#2 |
| dir_verdict | fulfilled | indeterminate | 1 | 1749d54c1e3c1563253e#1 |
| dir_verdict | indeterminate | not_fulfilled | 1 | 55421f2888592d69f776#1 |
| fact_accession | (empty) | value | 4,920 | 000461bd95d227d37a05#1, 0008f4558f0fd3abbf57#1, 000f4efbfb4168ffd67e#1 |
| realized | (empty) | value | 4,920 | 000461bd95d227d37a05#1, 0008f4558f0fd3abbf57#1, 000f4efbfb4168ffd67e#1 |
| reason | out_of_scope_metric | (empty) | 4,880 | 000461bd95d227d37a05#1, 0008f4558f0fd3abbf57#1, 000f4efbfb4168ffd67e#1 |
| reason | out_of_scope_metric | tier_below_3 | 1,286 | 0046f6264003fc648efc#1, 004e0d03b227494a9f00#1, 006eecb6a9b688e14712#1 |
| reason | out_of_scope_metric | non_gaap_basis | 860 | 010cdece7eb226bd015e#1, 011d801c5b24d5c1bfef#1, 012d04a8f1d8d162b456#1 |
| reason | out_of_scope_metric | capex_no_concept | 187 | 064e38d260b4affbb5f9#1, 07594d38a0d520e7cab9#1, 08fb76f6e3e8d43d983a#1 |
| reason | out_of_scope_metric | not_yet_reported | 114 | 047b43073ac1d81d8972#1, 053af4c9a9d769f2cdc7#4, 053af4c9a9d769f2cdc7#5 |
| reason | out_of_scope_metric | capex_definition_not_supported | 110 | 00e82ff1696a8e4b8181#1, 01455b6a87ae4e030360#1, 051307443cc9dc203b64#1 |
| reason | out_of_scope_metric | capex_concept_suspect | 91 | 01b36383cb270c8dd329#1, 02d9a348cb510d978dbe#1, 05841f7de055049a85ee#4 |
| reason | out_of_scope_metric | unscorable_by_extractor | 63 | 015967cbb6cf5b5856b9#1, 037b217ab5bd9529a59e#1, 03f268fbc5c7121468e7#2 |
| reason | revenue_concept_suspect | (empty) | 55 | 0169f4dc0470cfe2bae4#2, 04e75db4233fae88e677#2, 1210d56cfa07634ff1f0#1 |
| reason | out_of_scope_metric | capex_unit_not_supported | 45 | 00fd0bac27b3ab656c6f#2, 03d645bb50d629d573bc#1, 08eabde8db88d434e9a3#3 |
| reason | out_of_scope_metric | target_period_ambiguous | 22 | 100ab16e02b306d6df20#2, 14c5afc2d4224407e8c2#1, 19b31303f41fbba0b237#1 |
| reason | out_of_scope_metric | half_year_not_mapped_v0 | 20 | 0ab17111f8742e05e331#1, 168a114aecc51c5dfe2d#1, 198bfc2614ef89b86f27#1 |
| reason | out_of_scope_metric | target_period_ended_before_t0 | 11 | 2d3561f04c31e27b3e49#1, 32247cecf47c653ec3dc#3, 39cf776e5126d0559353#1 |
| reason | out_of_scope_metric | fact_missing | 5 | 7805e4a527093c3cb76e#1, 90ecf4f41f6df2404c9e#1, b5040e4e083fa2d48f70#1 |
| reason | out_of_scope_metric | company_stopped_reporting | 3 | 2ae2dc64e30157966f18#1, 91d45910536aba6c6fac#1, cf29855aca72f6c185e9#1 |
| reason | out_of_scope_metric | comparison_not_supported_v0 | 3 | 61ea89068aca21d61a67#2, 6e603d6f01d390af7229#2, b7a8ea47581b929414f5#2 |
| reason | out_of_scope_metric | capex_ytd_part_missing | 2 | 01b71bb96bd1296a0690#1, a652364fbab9a34fde35#1 |
| reason | out_of_scope_metric | capex_zero_amount | 2 | 4b9531f0adc22f7bc62b#7, 6009c69851b9dd22bf36#1 |
| reason | revenue_concept_suspect | target_period_ended_before_t0 | 2 | 880650f29ec0ff0148bc#1, a260eceab2f781c2a583#1 |
| reason | target_period_ended_before_t0 | target_period_ambiguous | 2 | 847352604eb1e950e034#1, 847352604eb1e950e034#2 |
| reason | out_of_scope_metric | capex_concept_changed_within_year | 1 | 3988c9c3d072c5257d65#1 |
| reason | out_of_scope_metric | segment_metric | 1 | 368073b7a7762fd7df33#1 |
| resolved_at | (empty) | value | 4,935 | 000461bd95d227d37a05#1, 0008f4558f0fd3abbf57#1, 000f4efbfb4168ffd67e#1 |
| split | development | purged | 662 | 00365d17f752d54bb58c#1, 0115865503870f1a6915#1, 0147bb17c1a9c0850780#1 |
| verdict | indeterminate | not_fulfilled | 2,691 | 000461bd95d227d37a05#1, 000f4efbfb4168ffd67e#1, 0021d7632b510ba809ef#1 |
| verdict | indeterminate | fulfilled | 2,148 | 0008f4558f0fd3abbf57#1, 0026743c6a7aad29cecb#1, 006a15043dcfe2abeffe#1 |
| verdict | indeterminate | withdrawn | 96 | 0a7375b1abc6a1ca5f3e#1, 0ab1de7dfe848b9b8bc6#1, 0ac7ef33d3bf5797a6b8#1 |
| withdrawn_at | (empty) | value | 96 | 0a7375b1abc6a1ca5f3e#1, 0ab1de7dfe848b9b8bc6#1, 0ac7ef33d3bf5797a6b8#1 |
