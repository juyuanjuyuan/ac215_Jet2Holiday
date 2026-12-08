# Load summary, run 20261208T065008

Target https://8-233-109-244.sslip.io; 24 workers (closed loop); 652 s; started 2026-12-08T06:50:08Z.

Requests per second are over the whole phase (including the time pods were starting or stopping).

| phase | requests | errors | error rate | p50 ms | p95 ms | p99 ms |
|---|---|---|---|---|---|---|
| 1 replica | 4323 | 2 | 0.05% | 573.4 | 3119.1 | 3887.6 |
| scaling to 4 | 1071 | 21 | 1.96% | 409.7 | 4977.9 | 15616.5 |
| 4 replicas | 4085 | 78 | 1.91% | 214.4 | 1097.8 | 8681.6 |
| scaling to 1 | 743 | 4 | 0.54% | 873.7 | 1947.2 | 21441.5 |
| 1 replica (after scale-down) | 4148 | 0 | 0.00% | 531.2 | 3424.5 | 4276.6 |

Errors by kind: HTTP 502 32, IncompleteRead 4, TimeoutError 69
