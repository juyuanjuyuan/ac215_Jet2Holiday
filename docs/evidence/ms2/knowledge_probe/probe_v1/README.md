# Knowledge probe question set `probe_v1`

Snapshot `macro_20261015_r1`; generated from the raw objects below; seed 20261017; 214 questions, 2 skipped (missing observations, not imputed).

| Raw object | sha256 |
|---|---|
| `raw/macro/bls/labor-prices/macro_20261015_r1/series_2021_2026.json` | `6fdb09b236630ff9fc01a57d7dad1c0948be67de31bf4a8c312c471daac2df7e` |
| `raw/macro/federalreserve/h15/macro_20261015_r1/FRB_h15_xml.zip` | `70395f9ba93f3c16572310883760933754e50c1923a4a00f017c7a8bd89d583f` |
| `raw/macro/federalreserve/h10/macro_20261015_r1/FRB_h10_xml.zip` | `c5b4309593cb217a3bba7d3951621299ff018ed7b8a9554790f52c8e8a5881fd` |

Questions per series: DFF 36, DGS10 36, DEXJPUS 36, DEXUSEU 36, CPI_YOY 35, CORE_CPI_YOY 35

Answer position (A-D) counts: A 50, B 53, C 51, D 60

## No-knowledge check

A forecaster that knows each series up to the end of the cutoff month and nothing after picks the option nearest to its forecast. Scored on questions public after the cutoff. Accuracy near 25 % means the questions can only be answered from knowledge, not from extrapolation.

| Cutoff | Persistence | 12-month drift |
|---|---|---|
| 2023-12 | 36.0% (64/178), 95% CI [28.9%, 43.5%], p(above 25%) = 0.0008 | 27.0% (48/178), 95% CI [20.6%, 34.1%], p(above 25%) = 0.2982 |
| 2024-06 | 43.0% (61/142), 95% CI [34.7%, 51.5%], p(above 25%) = 0.0000 | 34.5% (49/142), 95% CI [26.7%, 42.9%], p(above 25%) = 0.0072 |
| 2024-12 | 46.2% (49/106), 95% CI [36.5%, 56.2%], p(above 25%) = 0.0000 | 40.6% (43/106), 95% CI [31.1%, 50.5%], p(above 25%) = 0.0003 |

Persistence by series:

| Cutoff | DFF | DGS10 | DEXJPUS | DEXUSEU | CPI_YOY | CORE_CPI_YOY |
|---|---|---|---|---|---|---|
| 2023-12 | 57% | 23% | 23% | 23% | 52% | 38% |
| 2024-06 | 46% | 46% | 33% | 33% | 48% | 52% |
| 2024-12 | 78% | 22% | 50% | 33% | 41% | 53% |
