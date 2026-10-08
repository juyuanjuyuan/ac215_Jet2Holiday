# processed/ 各表样例行（proc_20261002_r2）

每张表取一行真实数据，列出**全部列**，长文本超过 420 字符会截断。
行是按标识符固定的（不是随机取的），所以可以复现。数据来自本地副本 `ingest_outputs/processed_local/proc_20261002_r2/`，生成日期 2026-10-08。
五张表都用 **CIK** 做公司键，`ticker_2015` 只是一个标签。

| 表 | 行数 | 列数 | 一行代表 |
|---|---|---|---|
| `dim_company` | 50 | 34 | 一家公司 |
| `filings` | 4,059 | 47 | 一份申报（10-K、10-Q 或 8-K） |
| `sentences` | 1,673,158 | 41 | 申报正文里的一个句子 |
| `fin_periods` | 5,739 | 40 | 一家公司的一个财务期间 |
| `filing_context` | 4,059 | 18 | 一份申报在 `t0` 那一刻能知道的历史财务特征 |

---

## 1. dim_company：苹果（50 行中的一行）

要点：
- `gm_resolvable` 是 1.0，表示这家公司的毛利率每个季度都能从 XBRL 解析出来。有 15 家公司整体解析不了（`gm_unresolvable_overall = True`）。
- `former_names`、`exchanges`、`tickers_now` 等是 JSON 文本。

```
cik                        : 0000320193
ticker_2015                : AAPL
universe_rank              : 1
name_sec_now               : Apple Inc.
name_universe              : Apple Inc.
market_cap_usd_snapshot    : 659170000000.0
state_of_incorporation     : CA
sic                        : 3571
sic_description            : Electronic Computers
sic2                       : 35
fiscal_year_end            : 0926
fye_month                  : 9
former_names               : [{"from": "2007-01-10T05:00:00.000Z", "name": "APPLE INC", "to": "2019-08-05T04:00:00.000Z"}, {"from": "1994-01-26T05:00:00.000Z", "name": "APPLE COMPUTER INC", "to": "2007-01-04T05:00:00.000Z"}, {"from": "1997-07-28T04:00:00.000Z", "name": "APPLE COMPUTER INC/ FA", "to": "1997-07-28T04:00:00.000Z"}]
exchanges                  : ["Nasdaq"]
tickers_now                : ["AAPL"]
entity_type                : operating
filer_category             : Large accelerated filer
delisted_from_nasdaq       : False
delisted_from_nasdaq_date  : None
stopped_sec_reporting      : False
stopped_sec_reporting_date : None
valid_until                : None
earnings_8k_available      : True
n_10k                      : 10
n_10q                      : 33
n_8k                       : 44
first_filing_date          : 2016-01-26
last_filing_date           : 2026-07-31
n_out_of_scope             : 0
gm_n_quarters              : 43
gm_n_resolved              : 43
gm_resolvable              : 1.0
gm_unresolvable_reasons    : {}
gm_unresolvable_overall    : False
```

## 2. filings：苹果 2025 财年 10-K（4,059 行中的一行）

要点：
- `published_at_raw` 是 SEC 给的受理时间原文；`t0_date` 是据此算出的纽约日历日。`t0_rule` 为 `utc` 表示原文是真 UTC；有 9 家公司的原文其实是东部时间却标了 `Z`，它们是 `et_labeled_z`。
- `raw_object`、`raw_sha256` 指向 `raw/` 层的原始文件和它的指纹；`text_path` 指向清洗后的正文，`text_sha256` 是该文本的指纹。
- `mdna_char_start/end` 是 MD&A 在正文文件里的字符偏移。
- `source_used`、`source_doc_types`、`n_docs_*`、`dropped_types` 只对 8-K 有意义，10-K 里是 `None`。

```
cik                      : 0000320193
accession                : 0000320193-25-000079
ticker_2015              : AAPL
form                     : 10-K
source_type              : 10-K
filing_date              : 2025-10-31
report_date              : 2025-09-27
items_raw                : None
published_at_raw         : 2025-10-31T10:01:26.000Z
t0_date                  : 2025-10-31
t0_rule                  : utc
t0_basis                 : audit_edgar_index_referee
t0_ne_filing_date        : False
hdr_acceptance_date      : None
fiscal_year              : 2025
fiscal_quarter           : 4
fy_end                   : 2025-09-30
period_end               : 2025-09-27
period_basis             : report_date
in_scope                 : True
scope_note               : None
raw_object               : raw/edgar/0000320193/0000320193-25-000079/aapl-20250927.htm
raw_size                 : 1520326
raw_generation           : 1790640105641068
raw_sha256               : 484550f4d42cee2cd777bced115685226f23a8d1aca30873f9b56cc16c38baec
has_sgml_shell           : False
script_stripped          : True
n_cdn_scripts            : 1.0
n_residual_cdn_scripts   : 0.0
cleaned_sha256           : 548ae59778cf08ee0f2ee088e7ece20d947076c3c01f74d2d65db4c2777e436a
text_sha256              : 2af747f9b39094c4eeccdbd32954600661fcb024aab480e269ccbb5b687b85bb
text_path                : text/0000320193/0000320193-25-000079.txt
n_blocks                 : 1221
n_table_blocks           : 564
n_chars                  : 208727
mdna_method              : item_heading
mdna_char_start          : 104188.0
mdna_char_end            : 122360.0
mdna_char_len            : 18172.0
mdna_flag                : None
cover_reduced_disclosure : False
mdna_note                : None
source_used              : None
source_doc_types         : None
n_docs_total             : None
n_docs_used              : None
dropped_types            : None
```

## 3. sentences：美国航空（AAL）2018-01-25 一份 8-K 里的句子（1,673,158 行中的一行）

要点：
- `sent_id` = SHA-256(`cik|accession|char_start|char_end`) 的前 20 位十六进制；`text` 等于清洗后正文的 `[char_start:char_end]`。
- `pre_tier`：0 = 安全港或没有前瞻信号，或缺指标或方向；1 = 有前瞻信号、指标和方向，时间范围模糊；2 = 再加明确或相对的时间范围；3 = 再加量化幅度。
- 所有特征都是规则法打的，没有人工评估，只能当候选，不能当标签。

**这个样例本身有两处判断是错的，保留它是为了展示规则法的毛病：**
1. `direction_cue = decrease`：句中 "last fall"（去年秋天）里的 "fall" 被当成了"下降"。
2. 它讲的是成本和收入举措，并不是一条营收指引，却拿到了最高的 `pre_tier = 3`。

```
sent_id                    : 465e3f7a4c9f266b6510
cik                        : 0000006201
accession                  : 0000006201-18-000005
form                       : 8-K
t0_date                    : 2018-01-25
fiscal_year                : 2017
fiscal_quarter             : 4
para_id                    : 63
sent_idx                   : 0
block_type                 : table_row
section                    : press_release
source_doc                 : EX-99.1
is_heading                 : False
heading_text               : Ensure Long-Term Financial Strength
char_start                 : 10509
char_end                   : 10795
text                       : • Announced, at American’s Media & Investor Day last fall, $3.9 billion in revenue and cost initiatives expected to be realized by the end of 2021. These projects are on track and are expected to improve the customer experience, drive revenue improvements, and deliver cost efficiencies
n_words                    : 46
fls_cues                   : ['expected', 'projects']
future_time_cue            : ['by the end of', 'year:2021', 'horizon:explicit']
is_safe_harbor             : False
boilerplate_score          : 0.0
is_candidate_fls           : True
metric_candidates          : [{'family': 'revenue', 'hits': array(['revenue'], dtype=object)}]
in_scope_metric            : revenue_growth
direction_cue              : decrease
direction_hits             : ['inc:improve', 'inc:improvements', 'dec:fall']
numbers                    : [{'text': '$3.9 billion', 'value': 3900000000.0, 'unit': 'usd', 'is_range': False, 'low': None, 'high': None, 'is_band': False}]
has_quantified_magnitude   : True
horizon_cue_text           : by the end of 2021
horizon_kind               : explicit
horizon_quarters_heuristic : 16.0
hedge_cues                 : []
booster_cues               : ['on track']
n_hedge_hits               : 0
n_booster_hits             : 1
hedge_proxy                : 0.0
conditional_cues           : []
is_conditional_heuristic   : False
pre_tier                   : 3
level_guidance_flag        : False
```

## 4. fin_periods：苹果 FY2025 第四季（推导值）（5,739 行中的一行）

要点：
- 这一行的 `derived = True`：Q4 = 全年 FY − 前九个月累计 9M YTD。直接披露的 Q4 事实（如有）会被这个推导行替换。
- `*_first_reported` 是最早披露该期间的那份申报里的值（点时判定用这个）；`*_latest` 和 `restated_flag` 只用于诊断，`as_of` 不会返回它们。
- `known_date_*`：每个衍生指标各自"最早什么时候能被知道"，点时查询据此过滤。
- `revenue_concept_suspect`：同一份申报里存在比所选营收概念大 1.5 倍以上的另一个营收概念时置位（CHTR 的 8 行即是如此），这样的行不会被 `as_of` 返回。
- `period_type`：`Q`、`H1_YTD`、`M9_YTD`、`FY`。

```
cik                             : 0000320193
period_start                    : 2025-06-29
period_end                      : 2025-09-27
period_type                     : Q
days                            : 91
fiscal_year                     : 2025
fiscal_quarter                  : 4
derived                         : True
period_status                   : ok
period_note                     : Q4 = FY - 9M YTD
revenue_concept                 : RevenueFromContractWithCustomerExcludingAssessedTax
revenue_first_reported          : 102466000000.0
revenue_first_filed_date        : 2025-10-31
revenue_first_accn              : 0000320193-25-000079
revenue_latest                  : 102466000000.0
revenue_latest_filed_date       : 2026-07-31
revenue_n_reports               : 1
restated_flag                   : False
gp_first_reported               : 48341000000.0
gm_source                       : GrossProfit
gm_concept                      : GrossProfit
gm_first_accn                   : 0000320193-25-000079
gm_first_filed_date             : 2025-10-31
gross_margin                    : 0.47177600374758455
gm_status                       : resolved
gm_reason                       : None
revenue_yoy                     : 0.07938480985989682
revenue_qoq                     : 0.08964651835467263
gm_yoy_delta                    : 0.009551206528581047
gm_qoq_delta                    : 0.006868946875748239
prior_year_value_in_same_filing : None
revenue_yoy_as_presented        : None
revenue_alt_ratio               : 1.0
revenue_concept_suspect         : False
known_date_revenue              : 2025-10-31
known_date_yoy                  : 2025-10-31
known_date_qoq                  : 2025-10-31
known_date_gm                   : 2025-10-31
known_date_gm_yoy               : 2025-10-31
known_date_gm_qoq               : 2025-10-31
```

## 5. filing_context：苹果 2026-07-31 的 10-Q（4,059 行中的一行）

要点：
- 只通过 `as_of(t0_date)` 构建，所以只含 `t0` 当天或之前已公开的数据；`asof_max_known_date` 不会晚于 `t0_date`。
- 窗口不足时对应特征为 null：均值需要 4 个季度，标准差需要 8 个季度（样本标准差，ddof = 1）。
- `n_quarters_history = 73`：我没有核对它具体怎么数。`dim_company` 里苹果只有 43 个毛利率季度，这个数字可能把 2016 年之前的历史也算进去了，使用前请先看代码。

```
cik                             : 0000320193
accession                       : 0000320193-26-000020
form                            : 10-Q
t0_date                         : 2026-07-31
in_scope                        : True
fiscal_year                     : 2026
fiscal_quarter                  : 3
sic2                            : 35
days_since_prev_periodic_filing : 91.0
last_rev_yoy                    : 0.16356501765281384
rev_yoy_mean_last4              : 0.14135654727035846
rev_yoy_std_last8               : 0.05295893522964663
last_gm                         : 0.500562069879452
gm_yoy_delta_last               : 0.035655013007615644
gm_std_last8                    : 0.013745939015112564
n_quarters_history              : 73
last_period_end                 : 2026-06-27
asof_max_known_date             : 2026-07-31
```

---

数据与字段说明的来源：`src/process/README.md` 与这一次对 parquet 文件的直接读取。
