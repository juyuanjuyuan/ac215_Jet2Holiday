# Explanations served by the bundle (M5-01.8)

Bundle: `DATA_VERSION container=api profile=label_store reads=labels:labels_20261209_r1@804e25533093,processed:proc_20261209_r1,extractions:ext_doc_v1+ext_doc_v1_d25+ext_doc_v1_d25b+ext_doc_v1_d25c+ext_doc_v1_d25d+ext_doc_v1_inc20261123+ext_doc_v1_vx20261130_r1+ext_doc_v1_vx20261207_r1+ext_doc_v1_vx20261209_r1,predictions:3e0df209cabd,dynamic:8d4a334cb50e,analyst:448864c40b1d,combined:42f7f06f586b,families:3cb103dd3c8e,explanations:f4c6ee363245,published_runs:6 writes=- bundle=api_bundle_v1@68a06d5b1dcc`.

Explanations file: {"explanations.jsonl": "f4c6ee3632455166433c17954cdb80f7cbbfe70abd1930c926abcf4273c9834b"}; lines 16460, kept in the bundle 16460, dropped {}.

Claims the API shows a probability for: 16906 (no probability shown: 202376 rows).

| explanation served | claims | share |
|---|---|---|
| llm | 16460 | 97.4% |
| template | 446 | 2.6% |

| probability source | explanation | claims |
|---|---|---|
| base_rate | llm | 15857 |
| base_rate | template | 446 |
| dynamic | llm | 603 |

Cached explanations not served, by what changed since they were written (the template is served instead):

| changed | claims |
|---|---|
| none | 0 |
