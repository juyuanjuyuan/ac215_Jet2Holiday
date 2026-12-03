# M4-03 selection correction: `labels_20261124_r1`, development claims

Label file sha256 `5be82a3003e8`, code `c746a5619b75`. 185474 development rows read; 11564 in the population (extractor tier >= 1, a family the directional predicate scores, not outside N). Not investment advice; a miss is not an accusation of bad faith.

## revenue

N = 11564 claims of 221 companies: 7222 scored (62.5%), 99 checkable but without an observed outcome, 4243 that this method cannot verify (36.7% of N).

| method | estimate | 95% interval | applies to | assumption |
|---|---|---|---|---|
| naive (scored claims) | 87.2% | 86.5%–88.0% | 7222 scored | none; describes scored claims only |
| ladder extrapolation | 87.0% | | all N | within a tier, claims without a verdict (both kinds) come true as often as the tier's scored claims; monotone across tiers |
| IPW, logistic | 87.1% | 85.1%–88.9% (company bootstrap) | 7321 checkable | checkable claims only: missing at random given X (tier, basis, form, section, issue year, quarters ahead); untestable |
| IPW, boosting | 87.0% | 85.0%–88.9% (company bootstrap) | 7321 checkable | checkable claims only: missing at random given X (tier, basis, form, section, issue year, quarters ahead); untestable |
| worst-case bounds | | 54.5%–92.0% | all N | none: claims without a verdict all false / all true |
| worst-case bounds | | 86.1%–87.4% | 7321 checkable | none: claims without a verdict all false / all true |
| monotone bounds | | 54.5%–87.2% | all N | claims without a verdict come true no more often than scored ones |
| sensitivity, Gamma = 2 | 83.5% | | all N | the odds that a claim without a verdict came true are the scored odds divided by Gamma |

The rate of all N does not fall to 50% at any Gamma.

## Ladder (directional predicate of ADR-0027, development)

| family | tier | claims | scored | fulfilled | rate (95%) | coverage |
|---|---|---|---|---|---|---|
| revenue | 1 | 389 | 186 | 136 | 73.1% (66.3%–79.0%) | 47.8% |
| revenue | 2 | 1053 | 578 | 431 | 74.6% (70.9%–77.9%) | 54.9% |
| revenue | 3 | 10122 | 6458 | 5734 | 88.8% (88.0%–89.5%) | 63.8% |

Trend across tiers (Cochran-Armitage; z > 0: more specific claims come true more often): revenue: z = 10.90, p = 1.1e-27.

## By issue year

| family | year | N | scored | naive | IPW logistic | worst-case bounds | cannot be verified |
|---|---|---|---|---|---|---|---|
| revenue | 2016 | 1393 | 861 | 85.7% | 85.6% | 53.0%–91.2% | 37.3% |
| revenue | 2017 | 1390 | 866 | 89.0% | 89.1% | 55.5%–93.2% | 36.8% |
| revenue | 2018 | 1405 | 907 | 91.4% | 91.5% | 59.0%–94.4% | 34.4% |
| revenue | 2019 | 1402 | 910 | 84.8% | 85.1% | 55.1%–90.2% | 34.1% |
| revenue | 2020 | 942 | 623 | 72.7% | 72.6% | 48.1%–82.0% | 33.3% |
| revenue | 2021 | 1394 | 892 | 94.7% | 94.7% | 60.6%–96.6% | 35.6% |
| revenue | 2022 | 1536 | 975 | 87.7% | 87.1% | 55.7%–92.2% | 35.7% |
| revenue | 2023 | 1349 | 887 | 87.5% | 86.8% | 57.5%–91.8% | 32.9% |
| revenue | 2024 | 753 | 301 | 87.0% | 86.5% | 34.8%–94.8% | 59.4% |
