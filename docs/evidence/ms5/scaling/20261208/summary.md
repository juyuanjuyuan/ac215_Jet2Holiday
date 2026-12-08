# Load summary, run 20261208T070408

Target https://8-233-109-244.sslip.io; 24 workers (closed loop); 596 s; started 2026-12-08T07:04:09Z.

Requests per second are over the whole phase (including the time pods were starting or stopping).

| phase | requests | errors | error rate | p50 ms | p95 ms | p99 ms |
|---|---|---|---|---|---|---|
| 1 replica | 4382 | 1 | 0.02% | 666.6 | 2928.8 | 3943.7 |
| scaling to 4 | 1380 | 3 | 0.22% | 307.0 | 2556.7 | 5353.3 |
| 4 replicas | 13699 | 1 | 0.01% | 161.2 | 1146.5 | 1638.9 |
| scaling to 1 | 506 | 1 | 0.20% | 782.3 | 1985.4 | 2395.6 |
| 1 replica (after scale-down) | 4298 | 0 | 0.00% | 493.3 | 3307.5 | 4145.5 |

Errors by kind: HTTP 502 6
