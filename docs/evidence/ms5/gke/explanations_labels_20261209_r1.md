# Explanations served by the bundle (M5-01.8)

Bundle: `DATA_VERSION container=api profile=label_store reads=labels:labels_20261209_r1@804e25533093,processed:proc_20261209_r1,extractions:ext_doc_v1+ext_doc_v1_d25+ext_doc_v1_d25b+ext_doc_v1_d25c+ext_doc_v1_d25d+ext_doc_v1_inc20261123+ext_doc_v1_vx20261130_r1+ext_doc_v1_vx20261207_r1+ext_doc_v1_vx20261209_r1,predictions:3e0df209cabd,dynamic:8d4a334cb50e,analyst:448864c40b1d,combined:42f7f06f586b,families:3cb103dd3c8e,explanations:7ff1d66cd24a,published_runs:6 writes=- bundle=api_bundle_v1@68a06d5b1dcc`.

Explanations file: {"explanations.jsonl": "7ff1d66cd24a688b23a2c66851a6d4ceee1fa99f0db16371b92d0e47c376ed79"}; lines 16446, kept in the bundle 16428, dropped {"heldout": 17, "not_kind_llm": 1}.

Claims the API shows a probability for: 16906 (no probability shown: 202376 rows).

| explanation served | claims | share |
|---|---|---|
| llm | 15840 | 93.7% |
| template | 1066 | 6.3% |

| probability source | explanation | claims |
|---|---|---|
| base_rate | llm | 15840 |
| base_rate | template | 463 |
| dynamic | template | 603 |

Cached explanations not served, by what changed since they were written (the template is served instead):

| changed | claims |
|---|---|
| as_of + p_fulfilled | 542 |
| as_of | 43 |
| p_fulfilled | 3 |

