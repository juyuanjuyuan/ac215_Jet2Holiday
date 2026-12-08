# Load summary, run 20261208T064501

Target https://8-233-109-244.sslip.io; 4 workers (closed loop); 288 s; started 2026-12-08T06:45:04Z.

Requests per second are over the whole phase (including the time pods were starting or stopping).

| phase | requests | errors | error rate | p50 ms | p95 ms | p99 ms |
|---|---|---|---|---|---|---|
| steady on 094f6b90dc49 | 789 | 0 | 0.00% | 97.3 | 397.3 | 461.4 |
| rollout to 06343f28b546 | 745 | 0 | 0.00% | 104.2 | 524.2 | 2098.3 |
| undo to 094f6b90dc49 | 354 | 0 | 0.00% | 74.3 | 624.2 | 5301.9 |
| forward to 06343f28b546 | 707 | 0 | 0.00% | 117.9 | 510.8 | 3163.6 |
| rollout restart | 590 | 0 | 0.00% | 99.5 | 531.1 | 3926.1 |
| scale to 2 | 332 | 0 | 0.00% | 84.5 | 665.2 | 1597.1 |
| delete one api pod (2 replicas) | 867 | 0 | 0.00% | 72.4 | 485.9 | 1826.4 |
| scale back to 1 | 1278 | 0 | 0.00% | 91.2 | 418.4 | 506.3 |
