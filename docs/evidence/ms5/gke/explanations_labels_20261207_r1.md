# Explanations served by the bundle (M5-01.8)

Bundle: `DATA_VERSION container=api profile=label_store reads=labels:labels_20261207_r1@6696ec3fa002,processed:proc_20261207_r1,extractions:ext_doc_v1+ext_doc_v1_d25+ext_doc_v1_d25b+ext_doc_v1_d25c+ext_doc_v1_d25d+ext_doc_v1_inc20261123+ext_doc_v1_vx20261130_r1+ext_doc_v1_vx20261207_r1,predictions:9bfa46831c8f,dynamic:c74fe6573b6b,analyst:1891ee5e9a8d,combined:b21eb9bae20a,families:b5fca157a82e,explanations:7ff1d66cd24a writes=- bundle=api_bundle_v1@15958ffe6100`.

Explanations file: {"explanations.jsonl": "7ff1d66cd24a688b23a2c66851a6d4ceee1fa99f0db16371b92d0e47c376ed79"}; lines 16446, kept in the bundle 16428, dropped {"heldout": 17, "not_kind_llm": 1}.

Claims the API shows a probability for: 16905 (no probability shown: 202347 rows).

| explanation served | claims | share |
|---|---|---|
| llm | 15843 | 93.7% |
| template | 1062 | 6.3% |

| probability source | explanation | claims |
|---|---|---|
| base_rate | llm | 15840 |
| base_rate | template | 462 |
| dynamic | llm | 3 |
| dynamic | template | 600 |

Cached explanations not served, by what changed since they were written (the template is served instead):

| changed | claims |
|---|---|
| as_of + p_fulfilled | 518 |
| as_of | 67 |
