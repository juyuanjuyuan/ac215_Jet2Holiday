# Claim lineage over `labels_20261106_r1`

Input `labels.parquet` sha256 `d95536c6b68bd447ffc7ef7a4a8a9f04e08bb7c261dcbfcacfa12d5c18caf32e`. Made by `python -m src.resolve.lineage build`.

- propositions 210,835; in-filing duplicates (`duplicate_of`) 55,888;
- propositions in a lineage (revenue, gross margin, capex; explicit target period) 24,722; lineages 8,414; filings per lineage: median 1, 90th percentile 4, max 38;
- reaffirmation shells 1,014: linked 944, no_target_period 48, no_earlier_guidance 22.

## Events by metric family (non-duplicate propositions in a lineage)

| family | initial | reiterated | raised | lowered | narrowed | widened | not_comparable | alternative_in_filing |
|---|---|---|---|---|---|---|---|---|
| capex | 1,868 | 2,991 | 785 | 887 | 24 | 14 | 207 | 129 |
| gross_margin | 998 | 281 | 86 | 115 | 7 | 0 | 101 | 37 |
| revenue | 5,541 | 1,950 | 1,366 | 816 | 59 | 9 | 493 | 573 |
