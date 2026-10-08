# Claim Ledger `processed/` 层构建报告

运行 `proc_20261002_r2`（代码版本 `process-0.1.0`，git 基线 `f206be6cb5`，`src/process` 与 `tests/process` 尚未提交；代码树哈希 `c862c09901b7d571`）。
产物：`gs://claimledger/processed/proc_20261002_r2/`（4,193 个对象，create-only）和 `gs://claimledger/annotations/seed_v0/seed_candidates.jsonl`。
本地副本：`ingest_outputs/processed_local/proc_20261002_r2/`。英文详细版：`ingest_outputs/process_report_en.md`。

## 0. 结论（先说）

**做完了什么。** raw/ 一次读取后（4,192 个对象、7.81 GB，逐个核对了对象自带的 SHA-256），用代码重新生成了 processed/ 层：
4,059 条 filing（498 10-K / 1470 10-Q / 2091 8-K）、50 家公司、1,673,158 个句子/表格行、5,739 条财期记录、4,059 条 filing 上下文特征，另有 500 句标注种子集（标签列全空）。
全程约 100 秒。没有改动 raw/，没有提交或推送任何 git 内容，没有调用 LLM，没有访问 SEC。

**门槛：全部通过。** 34 个自动化闸门 34 通过、0 未通过（逐条见 §2）；上传一致性闸门 通过；
`pytest tests/process` 68 个全过（含对本次产物的数据级检查）；同一输入重跑一次，5 张表、`rejects.csv` 和 4,059 个文本文件逐字节一致。没有为了过门槛而改规则或放宽容差。

**需要你拍板的 5 件事**（都不是闸门失败，我按你写的规则执行并如实标注）：
1. **营收概念优先序在 CHTR 选错了概念。** 按你给的优先序，CHTR 的 FY2022–FY2025 四份 10-K 取到 `RevenueFromContractWithCustomerIncludingAssessedTax`（约 9–11 亿美元，是子项），而同一份申报里 `Revenues` 才是总营收（约 540 亿，大 49–62 倍）；FY−9M 推出的 Q4 因此是 −392 亿。我保留规则给出的值，但加了 `revenue_concept_suspect` 标记（共 8 行），这些行不会被 `as_of()` 返回，所以不进 `filing_context`。建议的规则修正：同一申报里若另一营收概念大于所选概念的 1.5 倍则改选更大者——是否采纳由你定。
2. **毛利率“整体不可解”集合与审计 F3 差 1 家。** 阈值取“2016 年起披露的季度里可解析的比例 < 50%”：16 家，其中 15 家与审计一致；SIRI 审计列为不可解，但数据里 2019Q1–2026Q2 都有 `GrossProfit`（可解析 69.8%）；DISH 审计列为可解，但 2021 年起只剩“不含折旧摊销”的成本概念（可解析 47.5%，低于 50%）。两处差异已写入 `known_gaps.csv`（gap_id=F3-DIFF）。
3. **直接给出数值区间/水平的指引句，按你的 pre_tier 规则落在 0 档。** 例如 “Fiscal 2016 revenue expected to be in the range of $13.47 billion to $13.53 billion” 有指标、量化幅度、清晰 horizon，但没有方向词（increase/decrease/flat），按字面规则是 tier 0。这类句子共 2,051 句（占候选 FLS 的 1.4%），已用 `level_guidance_flag` 标出但没有改变 pre_tier。是否把“数值水平/区间”算作方向，需要你定；改动只需改 `features.py` 的一个条件并重跑。
4. **D7 的两项数值检查只对“研究窗口”做硬性判定。** 窗口 = 首次披露日 ≥ 2016-01-01 的财期。2016 年以前的回看数据（仅用来算同比）里有 17 处季度之和对 YTD 超 0.5%（15 处涉及重述；其余 2 处是 WBA FY2015：新控股公司 2014-12-31 才成立，XBRL 里 2014-09 至 11 月的 Q1 营收记为 0，而 6M/9M YTD 里含该季度的收入），另有 1 处毛利率超出 [−1,1]（ALXN 2012Q3：XBRL 的 `CostOfRevenue` 是负数 −2,019 万美元，毛利率 106.9%）。这些没有算作闸门失败，全部列在 `qc/d7_*.csv`。窗口内超限 5 处全部是重述（`restated_flag`），窗口内毛利率越界 0 处。
5. **YHOO：** 按 `valid_until=2017-04-18`，2017-05-09 提交的 Q1’17 10-Q 也被标为 `in_scope=false`（连同 18 份 Altaba 8-K，共 19 条，不进阶段 B）。

**没有验证的事项**（别把它们当成已验证）：
* 语义准确率：FLS 线索、方向、horizon、pre_tier 全是规则启发式，**没有做人工评估**。只给了 200 句可读样本（`qc/d6_sentence_sample_200.csv`）和 500 句种子集供你看。我自己抽看时发现 tier 1 里有不少“estimate/will”类非指引句（召回优先的代价）。
* Docker：写了 `src/process/Dockerfile`（repo 里没有 ingest 的 Dockerfile 可复用），**本机没有 docker，没有构建也没有运行**。
* DVC：repo 未配置，按你的要求没有初始化，也没有登记。
* gcloud CLI 登录已过期（`Reauthentication failed`）。你在 §0.5 里写明 Python 客户端用 ADC、与 CLI 登录是两套凭证、优先沿用 ingest 的认证方式，所以全部 GCS 读写走 Python 客户端 + ADC，没有换账号或绕开认证；上传后的核对也是用 Python 客户端做的（对象清单 + 逐个 md5），没有用 `gcloud storage`。
* 与 SEC 现网数据的对照（t0 的正确性依赖审计结论 + 8-K 头与 EDGAR index 一致的两项闸门，我自己没有再访问 SEC）。
* 8-K 新闻稿文本 = 全部 `EX-99.*` 合并（含 EX-99.2/99.3 的幻灯片/补充表），没有评估这部分噪声。
* 句子在 PDF 式分页处会被页眉页脚截断（MD&A 里偶见句子以小写开头）。
* 窗口前（2016 以前）的 XBRL 回看数据质量不作保证；COST 2009 年有 2 行 `ambiguous`。

**r1 被取代。** 我先发布了 `proc_20261002_r1`，随后发现同一财期因起始日差 1–7 天被拆成两个 `ambiguous` 财期（影响 38 行，例如 MSFT 2016Q3 的 07-01 与 07-02），修复后重跑发布为 `proc_20261002_r2`（r1 的 `sentences`、`filings`、种子集与 r2 完全相同，只有 `fin_periods`、`filing_context`、`dim_company` 不同）。**r1 仍留在 bucket 里，我无权删除；请以 r2 为准，需要的话由你清理 r1。**

## 1. 与任务描述的口径核对（原样记入 manifest，未修改）

| 项 | 任务描述 | `data/universe/universe.csv` 实际 |
|---|---|---|
| 选取对象 | Nasdaq-100 成分股按市值前 50 | **所有 Nasdaq 上市的美国公司**按市值前 50（共审视 135 家，入选 50）。49/50 恰是 Nasdaq-100 成员，CME 不是 |
| 选取日期 | 2015-12-09 | 主排名用 2015-12-09 的 Nasdaq 公司清单（盘中价）；目标日期写的是 2015-12-31，边界用 12-31 收盘价复算（INCY 与 ISRG 互换，保留 INCY，评审已定） |
| 公司数 | 50 | 50 |
| 时间窗 | 2015 起 | **2016-01-01 起**（最早一份 10-K/10-Q 2016-01-07；raw 里最早 filing 2016-01-04）；没有 2015 年的 filing，也没有补 |

## 2. 门槛（逐条）

| 门槛组 | 条数 | 通过 | 未通过 |
|---|---|---|---|
| A3 t0 | 2 | 2 | 0 |
| B1 切句 | 1 | 1 | 0 |
| D1 对账 | 7 | 7 | 0 |
| D2 F7/pilot/重跑 | 7 | 7 | 0 |
| D3 t0 差异 | 1 | 1 | 0 |
| D4 MD&A | 6 | 6 | 0 |
| D5 8-K | 3 | 3 | 0 |
| D6 切句 | 2 | 2 | 0 |
| D7 XBRL | 3 | 3 | 0 |
| D9 缺口 | 2 | 2 | 0 |

| gate | expected | actual | result |
|---|---|---|---|
| A3.8k_t0_equals_sgml_header_date | 2091 of 2091 | 2091 of 2091 | PASS |
| A3.class_matches_audit_c2 | 4059 of 4059 | 4059 of 4059 | PASS |
| B1.sentence_stage_errors | 0 | 0 | PASS |
| D1.accession_unique | true | true | PASS |
| D1.filings_by_form | {"10-K": 498, "10-Q": 1470, "8-K": 2091} | {"10-K": 498, "10-Q": 1470, "8-K": 2091} | PASS |
| D1.filings_rows | 4059 | 4059 | PASS |
| D1.n_companies | 50 | 50 | PASS |
| D1.periodic_rows | 1968 | 1968 | PASS |
| D1.raw_files_unexplained | 0 | 0 | PASS |
| D1.rejects_have_reason | all rejects carry a reason | 0 rejects | PASS |
| D2.f7_every_periodic_doc_had_one | 1968 | 1968 | PASS |
| D2.f7_files_with_injected_script | 0 | 0 | PASS |
| D2.f7_residual_cdn_script_in_cleaned_html | 0 | 0 | PASS |
| D2.pilot_raw_cleaned_sha256_equal | 172 of 172 | 172 of 172 | PASS |
| D2.pilot_raw_pairs_count | 172 | 172 | PASS |
| D2.rerun_all_table_and_text_hashes_identical | identical | {"dim_company": true, "filing_context": true, "filings": true, "fin_periods": true, "rejects.c… | PASS |
| D2.sgml_shell_docs | 667 | 667 | PASS |
| D3.t0_ne_filing_date_explained_by_cutoff | all differences are after-17:30-ET acceptances | 0 unexplained of 416 | PASS |
| D4.mdna_failed | 0 | 0 | PASS |
| D4.reduced_format_flagged | 7 narrative-analysis docs, all flagged | 7 docs, 7 flagged | PASS |
| D4.regression_by_ticker | {"CHTR": 3, "CMCSA": 1, "DISH": 7, "ILMN": 27, "INTC": 35, "MDLZ": 1, "MNST": 2, "MSFT": 1, "T… | {"CHTR": 3, "CMCSA": 1, "DISH": 7, "ILMN": 27, "INTC": 35, "MDLZ": 1, "MNST": 2, "MSFT": 1, "T… | PASS |
| D4.regression_expected_method | {"DISH": "narrative_analysis", "ILMN": "crossref_index", "INTC": "crossref_index", "TSLA": "it… | 0 mismatches | PASS |
| D4.regression_failed | 0 | 0 | PASS |
| D4.regression_set_found | 97 | 97 | PASS |
| D5.every_8k_has_source_used | all | 0 missing | PASS |
| D5.source_used_counts_vs_audit | {"body_only": 24, "ex1": 3, "ex99": 2064} | {"body_only": 24, "ex1": 3, "ex99": 2064} | PASS |
| D5.source_used_per_accession_vs_audit | 0 differences | 0 differences, 0 not in audit table | PASS |
| D6.offsets_roundtrip | 1673158 of 1673158 | 1673158 of 1673158 | PASS |
| D6.sent_id_unique | true | true | PASS |
| D7.filing_context_no_future_rows | 0 | 0 | PASS |
| D7.gross_margin_in_range_in_window | 0 | 0 | PASS |
| D7.sum_checks_in_window_unrestated_exceedances | 0 | 0 | PASS |
| D9.aal_ir_updates | 18, none in raw/ | 18 found | PASS |
| D9.f2_accessions | 7 accessions, none in raw/ | 7 listed, 0 present in raw/ | PASS |

另有 1 条上传闸门：`U.upload_complete_and_consistent` = 通过（4,193 个对象，缺失 0，大小不符 0，覆盖 0）。

## 3. 产出表

| table | rows | columns | size_MB | sha256 |
|---|---|---|---|---|
| dim_company | 50 | 34 | 0.03 | 54768a368097 |
| filing_context | 4,059 | 18 | 0.16 | 3172e9de67ac |
| filings | 4,059 | 47 | 0.71 | 6c7d5dbe0657 |
| fin_periods | 5,739 | 40 | 0.49 | d70aae5899a7 |
| sentences | 1,673,158 | 48 | 87.87 | b377e79e927d |
| text/<cik>/<accession>.txt | 4,059 |  | 560.1 | 42c80d6ec66e |

* 输入：raw/ 4,192 个对象（7.806 GB）一次性读取；另读 pilot/ 的 172 个对象（477 MB，仅用于 D2 配对）。**累计 GCS 读取 8.29 GB（含目录列表），预算 15 GB。**
* `fin_periods`：{'Q': 3267, 'FY': 857, 'H1_YTD': 819, 'M9_YTD': 796}；其中 Q4 推导行 787，`restated_flag` 274 行，`ambiguous` 2 行（COST，均在 2016 年以前）。

## 4. 阶段 A：清洗、t0、MD&A

**t0（只用日期）。** 规则：9 家（ALXN ATVI CELG CERN DISH ESRX FOXA SIRI WBA）的 `published_at` 是东部时间被误标 Z，去 Z 取日期（`et_labeled_z`，457 条）；其余 41 家是真 UTC，转纽约时间取日期（`utc`，3,602 条）。9 个 CIK 在 `src/process/config/t0_overrides.yaml`，每次运行都用 universe.csv 按 ticker 解析、并与审计 CSV 的 (b) 类核对。
* 2,091 个 8-K 的 t0_date 与 SGML 头 `ACCEPTANCE-DATETIME` 日期一致：2,091/2,091。
* 4,059 个文件的规则类别与 `c2_published_at_classification.csv` 一致：4,059/4,059。
* t0_date ≠ filing_date：**416 条（10.2%）**，按表单 {'10-K': 91, '10-Q': 310, '8-K': 15}；全部是纽约时间 17:30 之后受理、SEC 记为下一个工作日（−1 天 401 条，周五晚→周一 −3 天 14 条，长周末 −4 天 1 条），无一条无法用这个原因解释；没有 t0 晚于 filing_date 的。

| t0_date - filing_date (days) | filings |
|---|---|
| -4 | 1 |
| -3 | 14 |
| -1 | 401 |
| 0 | 3,643 |

**清洗（F7 等）。** 1,968 个 10-K/10-Q 各剥掉 1 个 SEC CDN 注入 script（残留 0）、667 个剥掉 SGML 外壳；pilot/ 与 raw/ 路径相同的 172 对 10-K/10-Q，`cleaned_sha256` 全部相等（原始 SHA 因 script 路径不同而不等）。8-K 逐个解析 `<DOCUMENT>`，图片/ZIP/XML/EX-101 载荷不解码。

**8-K 新闻稿来源对账（D5）**：ex99 2,064、ex1 3、body_only 24，与审计 `8k_exhibits.csv` 逐 accession 对账 0 差异（审计数字 2,064 / 3 / 24）。

**MD&A 定位（D4）**：FAILED = 0。方法分布（全部 1,968 份）：

| form | crossref_index | item_heading | narrative_analysis |
|---|---|---|---|
| 10-K | 16 | 480 | 2 |
| 10-Q | 46 | 1,419 | 5 |

* `crossref_index` 的 62 份恰好是 INTC 35 + ILMN 27；`narrative_analysis` 7 份是 DISH（标 `reduced_disclosure_format`）；TSLA 17 份（`I tem` 拆字）走 `item_heading`。F4 的 97 份异常文档作为回归集全部定位成功、且方法与预期一致。
* 长度（字符）：最小 11,950，中位 56,102，最大 194,982；12 份 TXN 的 MD&A 低于 15,000 字符，标 `short` 供复核（不是失败）。97 份回归集的最小长度 14,270。
* 每家公司 2 份可读摘录在 `qc/mdna_samples/`（100 份）。
* fiscal_year/quarter：10-K/10-Q 由 report_date + 财年末推出（按“距财年末多少个季度”，能处理 COST 的 12/12/12/16 周）；8-K 的 `report_date` 是事件日不是财期末，所以取“报告该季度的那份 10-K/10-Q”（2,061 条），匹配不到的 30 条（含 18 份 Altaba 8-K、尚未提交 10-K 的 COST 2026-09 等）退回财年末规则。财年按“财年结束所在的日历年”统一命名。

## 5. 阶段 B：句子

共 **1,673,158** 行（一句一行，全部保留；表格行单独成行）。`cleaned_text[char_start:char_end]==text` 对每一行断言：1,673,158/1,673,158 通过。

| form | body_only | mdna | press_release | press_release_outlook | safe_harbor | total |
|---|---|---|---|---|---|---|
| 10-K | 0 | 266,961 | 0 | 0 | 6,631 | 273,592 |
| 10-Q | 0 | 633,946 | 0 | 0 | 16,127 | 650,073 |
| 8-K | 1,541 | 0 | 698,873 | 31,835 | 17,244 | 749,493 |
| TOTAL | 1,541 | 900,907 | 698,873 | 31,835 | 40,002 | 1,673,158 |

* 其中表格行 702,739、段落句 970,419。
* 候选 FLS（有前瞻线索且非 safe-harbor）145,546 句；safe-harbor 句 40,002（2.39%）。
* `in_scope_metric`：revenue_growth 120,203（7.18%），gross_margin 16,751（1.00%），none 1,536,204。这是高召回的路由标记，不是裁决。

pre_tier 分布（这就是 A.7 可裁决性阶梯的分母；按年份/公司/表单/section 的完整表在 `qc/coverage_report.md`）：

| pre_tier | all sentences | candidate FLS only |
|---|---|---|
| 0 | 1,655,274 | 127,662 |
| 1 | 13,602 | 13,602 |
| 2 | 2,072 | 2,072 |
| 3 | 2,210 | 2,210 |

pre_tier 规则（写在 `features.py` 的带注释代码里）：0 = safe-harbor 样板、或无 FLS 线索、或有线索但缺指标/方向；1 = 线索+指标+方向、horizon 模糊；2 = +清晰 horizon、无量化；3 = +量化幅度。`hedge_proxy` = H/(H+B+1)（H、B 为 hedge/booster 命中次数），字段名带 proxy。

## 6. 阶段 C：XBRL

* 营收：50/50 家都能解析；概念按 accession 选（31 家 2018 年前后换概念是预期行为，`revenue_concept` 记录了每个财期用的概念）。
* **毛利率可解析性**（2016 年起披露的季度；`gm_unresolvable_overall` = 可解析比例 < 50%）：16 家整体不可解，与审计预期的 16 家交集 15 家；差异：审计有而我们没有 ['SIRI']，我们有而审计没有 ['DISH']（见 §0 第 2 条）。不满 100% 的公司：

| ticker | n_quarters_in_window | n_gm_resolved | gm_resolvable | gm_reasons |
|---|---|---|---|---|
| AAL | 43 | 0 | 0 | {"partial_cost_only": 43} |
| TMUS | 43 | 0 | 0 | {"concept_discontinued_after_2013": 43} |
| CMCSA | 43 | 0 | 0 | {"no_cost_concept": 43} |
| CME | 43 | 0 | 0 | {"no_cost_concept": 43} |
| CHTR | 43 | 0 | 0 | {"no_cost_concept": 43} |
| CTSH | 42 | 0 | 0 | {"partial_cost_only": 42} |
| YHOO | 6 | 0 | 0 | {"concept_discontinued_after_2012": 6} |
| FOXA | 13 | 0 | 0 | {"no_cost_concept": 13} |
| PYPL | 45 | 0 | 0 | {"no_cost_concept": 45} |
| FISV | 43 | 0 | 0 | {"partial_cost_only": 43} |
| REGN | 43 | 0 | 0 | {"concept_discontinued_after_2021": 22, "gap_within_resolvable_range": 1, "partial_cost_only": 20} |
| PCLN | 43 | 9 | 0.209 | {"concept_discontinued_after_2018": 34} |
| INTU | 43 | 14 | 0.326 | {"concept_discontinued_after_2020": 24, "gap_within_resolvable_range": 5} |
| ATVI | 31 | 12 | 0.387 | {"concept_discontinued_after_2020": 14, "gap_within_resolvable_range": 5} |
| SBUX | 43 | 18 | 0.419 | {"concept_discontinued_after_2020": 25} |
| DISH | 40 | 19 | 0.475 | {"concept_discontinued_after_2020": 21} |
| SIRI | 43 | 30 | 0.698 | {"partial_cost_only": 13} |
| ALXN | 22 | 16 | 0.727 | {"gap_within_resolvable_range": 6} |
| INCY | 42 | 33 | 0.786 | {"partial_cost_only": 9} |
| AMGN | 43 | 37 | 0.86 | {"partial_cost_only": 6} |
| CELG | 16 | 14 | 0.875 | {"gap_within_resolvable_range": 2} |
| ROST | 43 | 38 | 0.884 | {"partial_cost_only": 5} |
| VRTX | 43 | 38 | 0.884 | {"partial_cost_only": 5} |
| ADP | 43 | 40 | 0.93 | {"gap_within_resolvable_range": 3} |
| COST | 32 | 30 | 0.938 | {"partial_cost_only": 2} |
| BIIB | 42 | 40 | 0.952 | {"gap_within_resolvable_range": 2} |
| GILD | 43 | 41 | 0.953 | {"gap_within_resolvable_range": 2} |

* D7：Q1+Q2 对 6M、Q1+Q2+Q3 对 9M 共 1,554 项核对，超 0.5% 的 22 项，其中 20 项涉及重述（单独标注）、窗口内 5 项且全部是重述；|revenue_yoy|>200% 共 40 行（窗口内 6 行，复核如下：AAL/PCLN 2021Q2 是疫情反弹，CHTR 2016–17 是合并 TWC，CHTR 2022Q4 是 §0 第 1 条的概念选错）：

| ticker | period_type | period_end | derived | revenue_first_reported | revenue_yoy | revenue_concept_suspect |
|---|---|---|---|---|---|---|
| AAL | Q | 2021-06-30 | False | 7,478,000,000 | +361% | False |
| CHTR | Q | 2016-09-30 | False | 10,037,000,000 | +310% | False |
| CHTR | Q | 2016-12-31 | True | 10,275,000,000 | +309% | False |
| CHTR | Q | 2017-03-31 | False | 10,164,000,000 | +302% | False |
| CHTR | Q | 2022-12-31 | True | -39,248,000,000 | -397% | True |
| PCLN | Q | 2021-06-30 | False | 2,160,000,000 | +243% | False |

* **point-in-time**：`xbrl.as_of(fin_periods, cik, t0_date)` 只返回首次披露日 ≤ t0_date 的行，各派生字段按自己的 `known_date_*` 屏蔽，且不返回 `*_latest` / `restated_flag`；`filing_context` 全部经它生成，数据级检查“无未来行”4,059 条 0 违规（闸门 D7.filing_context_no_future_rows），单元测试用合成公司逐周扫描 t0。
* `filing_context`（4,059 行；19 条 out-of-scope 的 YHOO 行特征留空）。各特征空值比例（毛利率类的空值来自上面不可解的公司）：

| feature | null share (in-scope filings) |
|---|---|
| last_rev_yoy | 0 |
| rev_yoy_mean_last4 | 0.002 |
| rev_yoy_std_last8 | 0.009 |
| last_gm | 0.221 |
| gm_yoy_delta_last | 0.225 |
| gm_std_last8 | 0.233 |
| days_since_prev_periodic_filing | 0.026 |
| sic2 | 0.003 |

## 7. 已知缺口（`qc/known_gaps.csv`，71 行）

| gap_id | category | rows |
|---|---|---|
| C1-SUSPECT | revenue_priority_rule_picked_partial_concept | 8 |
| F2 | earnings_8k_not_in_raw | 7 |
| F2-AAL | ir_update_8k_not_in_raw | 18 |
| F2-DISH | no_earnings_8k | 1 |
| F3 | gross_margin_unresolvable | 16 |
| F3-DIFF | gm_unresolvable_set_differs_from_audit | 2 |
| F6-YHOO | yhoo_truncation | 19 |

不重新摄取；流水线对 raw/ 将来新增的文件无需改代码（文件发现来自对象元数据，期望计数在 `config/expectations.yaml`）。

## 8. 种子集与其它交付物

* `annotations/seed_v0/seed_candidates.jsonl`：500 句，从 145,546 个候选 FLS 句里按 (form, section, in_scope_metric, pre_tier, 年份) 分层（54 层全部抽到，层内按年份轮转，固定种子 20261002），每条含前后各 1 句上下文和全空的标注列；`sampling` 字段只记录抽样层，不是标签。已上传（与 r1 时上传的同一文件，内容相同）。
* 测试：`tests/process/` 68 个测试全过，覆盖 F7 剥离、SGML 外壳、t0 两条规则（含 DST 与跨日边界）、MD&A 三种方法与失败路径、切句与数字解析、pre_tier 阶梯、财期与 Q4 推导、`as_of` 防未来。
* 复现：`uv run --project src/process python -m src.process.run --stage all --run-id proc_20261002_r2`；前置 `python -m src.process.fetch_raw`。依赖由 `src/process/uv.lock` 固定（pandas 3.0.6、pyarrow 25.0.1、lxml 6.1.3）。
* 文档：`src/process/README.md`（含全部公式与字段定义）。
