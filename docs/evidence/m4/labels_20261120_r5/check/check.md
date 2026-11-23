# Label check (label_check_v1)

Labels: `ingest_outputs/labels/labels_20261120_r5/labels.parquet`
Previous: `ingest_outputs/labels/labels_20261112_r3/labels.parquet`

Rows checked 181,579 (development 179,102, live 566, purged 1,911); held-out rows not loaded 29,256. Scored rows the plausibility check cannot judge: {'(none)': 12836}.

**0 error(s), 1 warning(s).**

- **warning** `realized_near_guidance`: realized value far from the guidance midpoint (usd levels outside 0.5x-2.0x; percent quantities more than 25 points; bps more than 1000; usd changes more than 25% of the base period): check the fact, period, unit and extracted number (yoy_pct 62, level 13, yoy_usd 2, qoq_pct 1) (78 rows)
  - {'proposition_id': '015a03381f0956287697#1', 'cik': '0001136869', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'fulfilled', 't0_date': '2022-02-07', 'resolved_at': '2023-02-24'}
  - {'proposition_id': '028e30469a1a4dc6493a#1', 'cik': '0000078239', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-04-01', 'resolved_at': '2021-03-31'}
  - {'proposition_id': '02ee1ee11c478ddb5816#1', 'cik': '0001018840', 'split': 'development', 'metric_family': 'revenue', 'verdict': 'not_fulfilled', 't0_date': '2020-03-05', 'resolved_at': '2020-06-10'}

## Diff against the previous run (visible rows)

Common rows 181,579; added 0; removed 0. Columns compared: split, verdict, reason, realized, fact_accession, resolved_at, withdrawn_at, dir_verdict, dir_split.

| column | old | new | rows | examples |
|---|---|---|---|---|
| dir_verdict | indeterminate | fulfilled | 179 | 007370b7e2261d21e03d#1, 00df9e8c39379ca2fe05#1, 057406b12040b6d45a1d#1 |
| dir_verdict | indeterminate | not_fulfilled | 76 | 02f698cafe6ad435b867#1, 062e1d36c2adc3d5a589#1, 092b34d7750f0e903f52#1 |
| dir_verdict | indeterminate | withdrawn | 17 | 219e3dd6cd5f2951595a#3, 32d121631aa4e518ca2c#2, 32d121631aa4e518ca2c#3 |
| realized | (empty) | value | 13,130 | 00045459cd5d576a5e26#2, 000498c90cb3735c824c#1, 000b5e500c27c2c25077#1 |
| reason | out_of_scope_metric | (empty) | 11,533 | 00045459cd5d576a5e26#2, 000498c90cb3735c824c#1, 000b5e500c27c2c25077#1 |
| reason | out_of_scope_metric | dated_by_deadline | 7,333 | 000a004af8f0c8fac78c#1, 001240b9ef4d3f03b026#2, 00139a186971db4c0007#1 |
| reason | out_of_scope_metric | reported_by_deadline | 7,128 | 0002e7ad9d37ef891903#1, 0006e2fc9bb185192cc6#1, 000aae70648771ab40f6#1 |
| reason | out_of_scope_metric | delayed | 3,271 | 00092b142f46625c5790#1, 001240b9ef4d3f03b026#3, 00304e18d09da54e2492#1 |
| reason | non_gaap_basis | (empty) | 1,599 | 0010439b6d70e398b038#2, 001a695c0a34436c3ee0#1, 00481433b32229e96676#1 |
| reason | out_of_scope_metric | dated_after_deadline | 1,188 | 00031d8aeb46286bbb06#1, 00031d8aeb46286bbb06#2, 008004e34b7661fc8126#1 |
| reason | out_of_scope_metric | actual_not_stated | 1,002 | 0046082ecbad3cd193a6#1, 01557f824dcf47c48e6a#3, 024f11aa1151cee6bee3#2 |
| reason | out_of_scope_metric | missed | 745 | 00c6b5a7adffda7b4e6f#1, 014c1086cb591f315432#1, 017b4fc7017800744ad9#1 |
| reason | non_gaap_basis | gaap_figure_only | 597 | 00604f63e6233f2cb8cd#1, 00b9e586bf96a98ab08f#1, 011a75c4c87e12d6668a#1 |
| reason | out_of_scope_metric | cancelled | 345 | 01381d6bd266968d3b8d#1, 03711c5c05f0b80daddb#1, 04333ea3ee8611f91056#1 |
| reason | out_of_scope_metric | no_release_for_target_period | 271 | 002de20862f21ea37b85#1, 0074fc8df3d9ee3bf5b8#1, 0074fc8df3d9ee3bf5b8#2 |
| reason | out_of_scope_metric | gaap_figure_only | 241 | 006abbedd9e22de8ee40#2, 00ea5edc42538e7874e4#2, 02ea325ea19d54b5de15#1 |
| reason | out_of_scope_metric | pending_after_deadline | 200 | 0258ccb8ee806f8f8972#1, 02bfac4c74171ff98905#1, 04f99f65f30ffdebe8f9#2 |
| reason | non_gaap_basis | actual_not_stated | 191 | 008d2585d608e08df025#1, 03ebcc0f03ce389cdec0#1, 053ab1dbb0ab06281e0b#1 |
| reason | out_of_scope_metric | computed_not_allowed | 144 | 028d3b50ed0b592f7d57#2, 02d4265def2f52f5976b#1, 0702067e18026d911d46#2 |
| reason | out_of_scope_metric | value_not_in_quote | 111 | 008b08543625fe3ef2b9#1, 0364bd9aad5aedbd104e#1, 037120cc783bec654252#1 |
| reason | non_gaap_basis | value_not_in_quote | 76 | 00792739140273f673ff#1, 040dfe613cb4bfff71fa#1, 077de022c24f6b1b9538#1 |
| reason | out_of_scope_metric | period_mismatch | 66 | 019967447c304778cc3c#1, 08918e26107fafa6224f#1, 097bae0e93cde30e9b30#1 |
| reason | non_gaap_basis | no_release_for_target_period | 17 | 05e92e67459db3e26a46#1, 2436aa8f69fcec0634c3#1, 2f7ddb74971f0a757663#1 |
| reason | tier_below_3 | dated_by_deadline | 14 | 008cc6a4a3c9648ac132#1, 03fa80490e55a95076d3#2, 35b90c6cbdc7274a0bc7#2 |
| reason | out_of_scope_metric | reader_ungrounded | 12 | 06531321b7ebe0dd1615#1, 1e2ff18e97e865aab395#1, 21685be806ce86b6a08e#1 |
| reason | non_gaap_basis | period_mismatch | 6 | 295691b85d8109d73bd7#2, 8a9bc514c468b0f453d6#1, b4f59e85255b097124bc#2 |
| reason | non_gaap_basis | reader_ungrounded | 2 | 8cb14c0b430e0283aae7#3, a838e501ec572a079048#2 |
| reason | tier_below_3 | reported_by_deadline | 2 | 5914f0d7452e21ca5e68#1, e16eac43da0dafd485b7#1 |
| resolved_at | (empty) | value | 35,806 | 0002e7ad9d37ef891903#1, 00031d8aeb46286bbb06#1, 00031d8aeb46286bbb06#2 |
| split | development | purged | 1,186 | 00344e70032d3ceef2da#1, 004428ea1703156c6100#1, 0080bcf7cc16ebdc8aa3#1 |
| verdict | indeterminate | fulfilled | 24,783 | 0002e7ad9d37ef891903#1, 00045459cd5d576a5e26#2, 0006e2fc9bb185192cc6#1 |
| verdict | indeterminate | not_fulfilled | 8,279 | 00031d8aeb46286bbb06#1, 00031d8aeb46286bbb06#2, 000498c90cb3735c824c#1 |
| verdict | indeterminate | withdrawn | 296 | 01a6f3cc61242cec1461#1, 01a6f3cc61242cec1461#2, 023bec3cafba7b928ec2#1 |
| withdrawn_at | (empty) | value | 296 | 01a6f3cc61242cec1461#1, 01a6f3cc61242cec1461#2, 023bec3cafba7b928ec2#1 |
