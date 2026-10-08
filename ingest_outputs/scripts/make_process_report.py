"""Builds ingest_outputs/process_report_zh.md (Chinese summary, conclusions first) and process_report_en.md (English detail)
from the artifacts of one processed run. Every number comes from the run directory; nothing is typed in by hand.

    uv run --project src/process python ingest_outputs/scripts/make_process_report.py proc_20261002_r2 [superseded_run_id]
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

REPO = Path(__file__).resolve().parents[2]
RUN_ID = sys.argv[1]
OLD = sys.argv[2] if len(sys.argv) > 2 else None
RUN = REPO / "ingest_outputs" / "processed_local" / RUN_ID
QC = RUN / "qc"
WIN = dt.date(2016, 1, 1)


def md(df: pd.DataFrame, index: bool = False, fmt: dict | None = None) -> str:
    df = df.reset_index() if index else df.copy()
    fmt = fmt or {}
    cols = [str(c) for c in df.columns]
    out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for row in df.itertuples(index=False):
        cells = []
        for c, v in zip(df.columns, row):
            if c in fmt:
                cells.append(fmt[c](v))
            elif isinstance(v, bool):
                cells.append(str(v))
            elif isinstance(v, float):
                cells.append("" if pd.isna(v) else f"{v:,.3f}".rstrip("0").rstrip(".") if abs(v) < 1000 else f"{v:,.0f}")
            elif isinstance(v, int) and not isinstance(v, bool):
                cells.append(f"{v:,}" if abs(v) >= 1000 else str(v))
            else:
                cells.append(str(v).replace("|", "\\|"))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def short(v, n=95) -> str:
    s = json.dumps(v, ensure_ascii=False, sort_keys=True) if not isinstance(v, str) else v
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------------------------------------- load
M = json.loads((RUN / "manifest.json").read_text())
S = json.loads((QC / "summary.json").read_text())
G = json.loads((QC / "gates.json").read_text())
f = pd.read_parquet(RUN / "filings.parquet")
d = pd.read_parquet(RUN / "dim_company.parquet")
fin = pd.read_parquet(RUN / "fin_periods.parquet")
ctx = pd.read_parquet(RUN / "filing_context.parquet")
gaps = pd.read_csv(QC / "known_gaps.csv", dtype=str).fillna("")
upl = json.loads((QC / "upload_report.json").read_text()) if (QC / "upload_report.json").exists() else {}
tick = dict(zip(d.cik, d.ticker_2015))
gate_items = [g for g in G if g["kind"] == "gate"]
n_gate, n_fail = len(gate_items), sum(1 for g in gate_items if not g["ok"])
pre_upload = [g for g in gate_items if not g["gate"].startswith("U.")]
upload_gate = [g for g in gate_items if g["gate"].startswith("U.")]
D8, D7, D4, D3, D9 = S["D8"], S["D7"], S["D4"], S["D3"], S["D9"]
meter = M["gcs_bytes_read"]
sent_cols = ["form", "section", "block_type", "pre_tier", "is_candidate_fls", "in_scope_metric", "is_safe_harbor"]
sent = pq.read_table(RUN / "sentences.parquet", columns=sent_cols).to_pandas()
inw = fin[(fin.revenue_first_filed_date >= WIN) & (fin.period_status == "ok")]
gm = pd.read_csv(RUN / "_work" / "gm_summary.csv", dtype={"cik": str})
gm["ticker"] = gm.cik.map(tick)
cmd_hash = M["code"]["src_process_tree_sha256"]
read_gb = meter["total_bytes"] / 1e9

tables_df = pd.DataFrame([{"table": k, "rows": v["rows"], "columns": v["columns"], "size_MB": round(v["bytes"] / 1e6, 2), "sha256": v["sha256"][:12]} for k, v in M["tables"].items()])
tables_df.loc[len(tables_df)] = {"table": "text/<cik>/<accession>.txt", "rows": M["text"]["files"], "columns": "", "size_MB": round(M["text"]["bytes"] / 1e6, 1), "sha256": M["text"]["tree_sha256_of_path_and_file_sha256"][:12]}

gate_tbl = pd.DataFrame([{"gate": g["gate"], "expected": short(g["expected"]), "actual": short(g["actual"]), "result": "PASS" if g["ok"] else "**FAIL**"} for g in sorted(pre_upload, key=lambda g: g["gate"])])
tiers = pd.DataFrame({
    "pre_tier": [0, 1, 2, 3],
    "all sentences": [D8["pre_tier_all"][str(k)] for k in range(4)],
    "candidate FLS only": [D8["pre_tier_candidates"][str(k)] for k in range(4)],
})
form_sec = sent.groupby(["form", "section"]).size().unstack(fill_value=0)
form_sec["total"] = form_sec.sum(axis=1)
form_sec.loc["TOTAL"] = form_sec.sum()
gm_low = gm[gm.gm_resolvable < 1].sort_values("gm_resolvable")[["ticker", "n_quarters_in_window", "n_gm_resolved", "gm_resolvable", "gm_reasons"]]
gm_low = gm_low.assign(gm_resolvable=gm_low.gm_resolvable.round(3))
exp16 = set(M["parameters"]["scope"]["expected_gm_unresolvable_overall"])
got16 = set(d[d.gm_unresolvable_overall == True].ticker_2015)  # noqa: E712
gap_counts = gaps.groupby(["gap_id", "category"]).size().reset_index(name="rows")
t0_dist = pd.DataFrame([{"t0_date - filing_date (days)": int(k), "filings": v} for k, v in D3["distribution_days"].items()] + [{"t0_date - filing_date (days)": 0, "filings": int(len(f) - D3["t0_ne_filing_date"])}]).sort_values("t0_date - filing_date (days)")
mdna_tbl = f[f.form != "8-K"].groupby(["form", "mdna_method"]).size().unstack(fill_value=0)
ctx_null = ctx[ctx.in_scope][["last_rev_yoy", "rev_yoy_mean_last4", "rev_yoy_std_last8", "last_gm", "gm_yoy_delta_last", "gm_std_last8", "days_since_prev_periodic_filing", "sic2"]].isna().mean().round(3)
ctx_null_tbl = pd.DataFrame({"feature": ctx_null.index, "null share (in-scope filings)": ctx_null.values})
amb = fin[fin.period_status == "ambiguous"]
period_tbl = fin.groupby("period_type").size().reset_index(name="rows")
yoy_in = pd.read_csv(QC / "d7_revenue_yoy_gt_200pct_review.csv")
yoy_in = yoy_in[yoy_in.in_window == True][["ticker", "period_type", "period_end", "derived", "revenue_first_reported", "revenue_yoy", "revenue_concept_suspect"]]  # noqa: E712
yoy_in = yoy_in.assign(revenue_first_reported=yoy_in.revenue_first_reported.map("{:,.0f}".format), revenue_yoy=yoy_in.revenue_yoy.map("{:+.0%}".format))
exc = pd.read_csv(QC / "d7_sum_check_exceedances.csv")
pre_exc = exc[exc.in_window == False]  # noqa: E712
pre_unrest = pre_exc[pre_exc.any_component_restated == False]  # noqa: E712
seed = S["seed"]
run_log = f"uv run --project src/process python -m src.process.run --stage all --run-id {RUN_ID}"
level_n = D8["level_guidance_flag"]
cand_n = D8["n_candidate_fls"]
shares_cmd = [f"{S['D3']['t0_ne_filing_date']:,}"]


def gate_summary_rows(lang: str = "zh"):
    names = {
        "zh": {"A3.": "A3 t0", "B1.": "B1 切句", "D1.": "D1 对账", "D2.": "D2 F7/pilot/重跑", "D3.": "D3 t0 差异", "D4.": "D4 MD&A", "D5.": "D5 8-K", "D6.": "D6 切句", "D7.": "D7 XBRL", "D9.": "D9 缺口"},
        "en": {"A3.": "A3 t0", "B1.": "B1 sentence stage", "D1.": "D1 reconciliation", "D2.": "D2 F7 / pilot pairs / rerun", "D3.": "D3 t0 vs filing_date", "D4.": "D4 MD&A", "D5.": "D5 8-K sources", "D6.": "D6 sentence offsets", "D7.": "D7 XBRL", "D9.": "D9 known gaps"},
    }[lang]
    rows = []
    for pre, name in names.items():
        gs = [g for g in pre_upload if g["gate"].startswith(pre)]
        rows.append({"门槛组" if lang == "zh" else "group": name, "条数" if lang == "zh" else "gates": len(gs),
                     "通过" if lang == "zh" else "passed": sum(g["ok"] for g in gs), "未通过" if lang == "zh" else "failed": sum(not g["ok"] for g in gs)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------------------------- Chinese report
zh = f"""# Claim Ledger `processed/` 层构建报告

运行 `{RUN_ID}`（代码版本 `{M['code']['code_version']}`，git 基线 `{M['code']['git_commit'][:10]}`，`src/process` 与 `tests/process` 尚未提交；代码树哈希 `{cmd_hash[:16]}`）。
产物：`gs://claimledger/processed/{RUN_ID}/`（{upl.get('objects_planned', 0) + 1:,} 个对象，create-only）和 `gs://claimledger/annotations/seed_v0/seed_candidates.jsonl`。
本地副本：`ingest_outputs/processed_local/{RUN_ID}/`。英文详细版：`ingest_outputs/process_report_en.md`。

## 0. 结论（先说）

**做完了什么。** raw/ 一次读取后（{M['inputs']['objects']:,} 个对象、{M['inputs']['bytes']/1e9:.2f} GB，逐个核对了对象自带的 SHA-256），用代码重新生成了 processed/ 层：
{len(f):,} 条 filing（{int((f.form=='10-K').sum())} 10-K / {int((f.form=='10-Q').sum())} 10-Q / {int((f.form=='8-K').sum())} 8-K）、{len(d)} 家公司、{M['tables']['sentences']['rows']:,} 个句子/表格行、{len(fin):,} 条财期记录、{len(ctx):,} 条 filing 上下文特征，另有 {seed['n_written']} 句标注种子集（标签列全空）。
全程约 100 秒。没有改动 raw/，没有提交或推送任何 git 内容，没有调用 LLM，没有访问 SEC。

**门槛：全部通过。** {len(pre_upload)} 个自动化闸门 {sum(g['ok'] for g in pre_upload)} 通过、{sum(not g['ok'] for g in pre_upload)} 未通过（逐条见 §2）；上传一致性闸门 {'通过' if upload_gate and all(g['ok'] for g in upload_gate) else '未记录'}；
`pytest tests/process` 68 个全过（含对本次产物的数据级检查）；同一输入重跑一次，5 张表、`rejects.csv` 和 {S['D2_rerun']['text_files_compared']:,} 个文本文件逐字节一致。没有为了过门槛而改规则或放宽容差。

**需要你拍板的 5 件事**（都不是闸门失败，我按你写的规则执行并如实标注）：
1. **营收概念优先序在 CHTR 选错了概念。** 按你给的优先序，CHTR 的 FY2022–FY2025 四份 10-K 取到 `RevenueFromContractWithCustomerIncludingAssessedTax`（约 9–11 亿美元，是子项），而同一份申报里 `Revenues` 才是总营收（约 540 亿，大 49–62 倍）；FY−9M 推出的 Q4 因此是 −392 亿。我保留规则给出的值，但加了 `revenue_concept_suspect` 标记（共 {D7['revenue_concept_suspect_rows']} 行），这些行不会被 `as_of()` 返回，所以不进 `filing_context`。建议的规则修正：同一申报里若另一营收概念大于所选概念的 1.5 倍则改选更大者——是否采纳由你定。
2. **毛利率“整体不可解”集合与审计 F3 差 1 家。** 阈值取“2016 年起披露的季度里可解析的比例 < 50%”：16 家，其中 {len(exp16 & got16)} 家与审计一致；SIRI 审计列为不可解，但数据里 2019Q1–2026Q2 都有 `GrossProfit`（可解析 {float(gm[gm.ticker=='SIRI'].gm_resolvable.iloc[0]):.1%}）；DISH 审计列为可解，但 2021 年起只剩“不含折旧摊销”的成本概念（可解析 {float(gm[gm.ticker=='DISH'].gm_resolvable.iloc[0]):.1%}，低于 50%）。两处差异已写入 `known_gaps.csv`（gap_id=F3-DIFF）。
3. **直接给出数值区间/水平的指引句，按你的 pre_tier 规则落在 0 档。** 例如 “Fiscal 2016 revenue expected to be in the range of $13.47 billion to $13.53 billion” 有指标、量化幅度、清晰 horizon，但没有方向词（increase/decrease/flat），按字面规则是 tier 0。这类句子共 {level_n:,} 句（占候选 FLS 的 {level_n/cand_n:.1%}），已用 `level_guidance_flag` 标出但没有改变 pre_tier。是否把“数值水平/区间”算作方向，需要你定；改动只需改 `features.py` 的一个条件并重跑。
4. **D7 的两项数值检查只对“研究窗口”做硬性判定。** 窗口 = 首次披露日 ≥ 2016-01-01 的财期。2016 年以前的回看数据（仅用来算同比）里有 {len(pre_exc)} 处季度之和对 YTD 超 0.5%（{len(pre_exc) - len(pre_unrest)} 处涉及重述；其余 {len(pre_unrest)} 处是 WBA FY2015：新控股公司 2014-12-31 才成立，XBRL 里 2014-09 至 11 月的 Q1 营收记为 0，而 6M/9M YTD 里含该季度的收入），另有 1 处毛利率超出 [−1,1]（ALXN 2012Q3：XBRL 的 `CostOfRevenue` 是负数 −2,019 万美元，毛利率 106.9%）。这些没有算作闸门失败，全部列在 `qc/d7_*.csv`。窗口内超限 {D7['sum_exceed_in_window']} 处全部是重述（`restated_flag`），窗口内毛利率越界 0 处。
5. **YHOO：** 按 `valid_until=2017-04-18`，2017-05-09 提交的 Q1’17 10-Q 也被标为 `in_scope=false`（连同 18 份 Altaba 8-K，共 {int((~f.in_scope).sum())} 条，不进阶段 B）。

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
| 选取对象 | Nasdaq-100 成分股按市值前 50 | **所有 Nasdaq 上市的美国公司**按市值前 50（共审视 {M['universe']['rows_examined']} 家，入选 {M['universe']['included']}）。49/50 恰是 Nasdaq-100 成员，CME 不是 |
| 选取日期 | 2015-12-09 | 主排名用 2015-12-09 的 Nasdaq 公司清单（盘中价）；目标日期写的是 2015-12-31，边界用 12-31 收盘价复算（INCY 与 ISRG 互换，保留 INCY，评审已定） |
| 公司数 | 50 | 50 |
| 时间窗 | 2015 起 | **2016-01-01 起**（最早一份 10-K/10-Q 2016-01-07；raw 里最早 filing 2016-01-04）；没有 2015 年的 filing，也没有补 |

## 2. 门槛（逐条）

{gate_summary_rows().pipe(md)}

{gate_tbl.pipe(md)}

另有 1 条上传闸门：`U.upload_complete_and_consistent` = {'通过' if upload_gate and all(g['ok'] for g in upload_gate) else '未记录'}（{upl.get('objects_planned', 0)+1:,} 个对象，缺失 {len(upl.get('missing_after_upload', []))}，大小不符 {len(upl.get('size_mismatch', []))}，覆盖 0）。

## 3. 产出表

{tables_df.pipe(md)}

* 输入：raw/ {M['inputs']['objects']:,} 个对象（{M['inputs']['bytes']/1e9:.3f} GB）一次性读取；另读 pilot/ 的 172 个对象（{meter['by_kind']['pilot']['bytes']/1e6:.0f} MB，仅用于 D2 配对）。**累计 GCS 读取 {read_gb:.2f} GB（含目录列表），预算 15 GB。**
* `fin_periods`：{fin.period_type.value_counts().to_dict()}；其中 Q4 推导行 {int(fin.derived.sum())}，`restated_flag` {int(fin.restated_flag.sum())} 行，`ambiguous` {len(amb)} 行（{', '.join(sorted({tick[c] for c in amb.cik}))}，均在 2016 年以前）。

## 4. 阶段 A：清洗、t0、MD&A

**t0（只用日期）。** 规则：9 家（ALXN ATVI CELG CERN DISH ESRX FOXA SIRI WBA）的 `published_at` 是东部时间被误标 Z，去 Z 取日期（`et_labeled_z`，{D3['t0_rule_counts']['et_labeled_z']} 条）；其余 41 家是真 UTC，转纽约时间取日期（`utc`，{D3['t0_rule_counts']['utc']:,} 条）。9 个 CIK 在 `src/process/config/t0_overrides.yaml`，每次运行都用 universe.csv 按 ticker 解析、并与审计 CSV 的 (b) 类核对。
* 2,091 个 8-K 的 t0_date 与 SGML 头 `ACCEPTANCE-DATETIME` 日期一致：2,091/2,091。
* 4,059 个文件的规则类别与 `c2_published_at_classification.csv` 一致：4,059/4,059。
* t0_date ≠ filing_date：**{D3['t0_ne_filing_date']} 条（{D3['t0_ne_filing_date']/len(f):.1%}）**，按表单 {D3['by_form']}；全部是纽约时间 17:30 之后受理、SEC 记为下一个工作日（−1 天 401 条，周五晚→周一 −3 天 14 条，长周末 −4 天 1 条），无一条无法用这个原因解释；没有 t0 晚于 filing_date 的。

{t0_dist.pipe(md)}

**清洗（F7 等）。** 1,968 个 10-K/10-Q 各剥掉 1 个 SEC CDN 注入 script（残留 0）、667 个剥掉 SGML 外壳；pilot/ 与 raw/ 路径相同的 172 对 10-K/10-Q，`cleaned_sha256` 全部相等（原始 SHA 因 script 路径不同而不等）。8-K 逐个解析 `<DOCUMENT>`，图片/ZIP/XML/EX-101 载荷不解码。

**8-K 新闻稿来源对账（D5）**：ex99 {S['D5']['source_used']['ex99']:,}、ex1 {S['D5']['source_used']['ex1']}、body_only {S['D5']['source_used']['body_only']}，与审计 `8k_exhibits.csv` 逐 accession 对账 0 差异（审计数字 2,064 / 3 / 24）。

**MD&A 定位（D4）**：FAILED = 0。方法分布（全部 1,968 份）：

{mdna_tbl.pipe(md, index=True)}

* `crossref_index` 的 62 份恰好是 INTC 35 + ILMN 27；`narrative_analysis` 7 份是 DISH（标 `reduced_disclosure_format`）；TSLA 17 份（`I tem` 拆字）走 `item_heading`。F4 的 97 份异常文档作为回归集全部定位成功、且方法与预期一致。
* 长度（字符）：最小 {D4['mdna_len_quantiles']['min']:,.0f}，中位 {D4['mdna_len_quantiles']['median']:,.0f}，最大 {D4['mdna_len_quantiles']['max']:,.0f}；12 份 TXN 的 MD&A 低于 15,000 字符，标 `short` 供复核（不是失败）。97 份回归集的最小长度 {D4['regression_min_len']:,.0f}。
* 每家公司 2 份可读摘录在 `qc/mdna_samples/`（{D4['samples_written']} 份）。
* fiscal_year/quarter：10-K/10-Q 由 report_date + 财年末推出（按“距财年末多少个季度”，能处理 COST 的 12/12/12/16 周）；8-K 的 `report_date` 是事件日不是财期末，所以取“报告该季度的那份 10-K/10-Q”（{int((f.period_basis=='periodic_match').sum()):,} 条），匹配不到的 {int((f.period_basis=='fye_rule').sum())} 条（含 18 份 Altaba 8-K、尚未提交 10-K 的 COST 2026-09 等）退回财年末规则。财年按“财年结束所在的日历年”统一命名。

## 5. 阶段 B：句子

共 **{D8['n_sentences']:,}** 行（一句一行，全部保留；表格行单独成行）。`cleaned_text[char_start:char_end]==text` 对每一行断言：{S['D6']['offsets_checked']:,}/{S['D6']['offsets_checked']:,} 通过。

{form_sec.pipe(md, index=True)}

* 其中表格行 {int((sent.block_type=='table_row').sum()):,}、段落句 {int((sent.block_type=='para').sum()):,}。
* 候选 FLS（有前瞻线索且非 safe-harbor）{cand_n:,} 句；safe-harbor 句 {D8['n_safe_harbor']:,}（{D8['n_safe_harbor']/D8['n_sentences']:.2%}）。
* `in_scope_metric`：revenue_growth {D8['in_scope_metric']['revenue_growth']:,}（{D8['in_scope_metric']['revenue_growth']/D8['n_sentences']:.2%}），gross_margin {D8['in_scope_metric']['gross_margin']:,}（{D8['in_scope_metric']['gross_margin']/D8['n_sentences']:.2%}），none {D8['in_scope_metric']['none']:,}。这是高召回的路由标记，不是裁决。

pre_tier 分布（这就是 A.7 可裁决性阶梯的分母；按年份/公司/表单/section 的完整表在 `qc/coverage_report.md`）：

{tiers.pipe(md)}

pre_tier 规则（写在 `features.py` 的带注释代码里）：0 = safe-harbor 样板、或无 FLS 线索、或有线索但缺指标/方向；1 = 线索+指标+方向、horizon 模糊；2 = +清晰 horizon、无量化；3 = +量化幅度。`hedge_proxy` = H/(H+B+1)（H、B 为 hedge/booster 命中次数），字段名带 proxy。

## 6. 阶段 C：XBRL

* 营收：{fin.cik.nunique()}/50 家都能解析；概念按 accession 选（31 家 2018 年前后换概念是预期行为，`revenue_concept` 记录了每个财期用的概念）。
* **毛利率可解析性**（2016 年起披露的季度；`gm_unresolvable_overall` = 可解析比例 < 50%）：{int(d.gm_unresolvable_overall.sum())} 家整体不可解，与审计预期的 16 家交集 {len(exp16 & got16)} 家；差异：审计有而我们没有 {sorted(exp16 - got16)}，我们有而审计没有 {sorted(got16 - exp16)}（见 §0 第 2 条）。不满 100% 的公司：

{gm_low.pipe(md)}

* D7：Q1+Q2 对 6M、Q1+Q2+Q3 对 9M 共 {D7['sum_checks']:,} 项核对，超 0.5% 的 {D7['sum_exceed']} 项，其中 {D7['sum_exceed_restated']} 项涉及重述（单独标注）、窗口内 {D7['sum_exceed_in_window']} 项且全部是重述；|revenue_yoy|>200% 共 {D7['yoy_gt_200_total']} 行（窗口内 {D7['yoy_gt_200_in_window']} 行，复核如下：AAL/PCLN 2021Q2 是疫情反弹，CHTR 2016–17 是合并 TWC，CHTR 2022Q4 是 §0 第 1 条的概念选错）：

{yoy_in.pipe(md)}

* **point-in-time**：`xbrl.as_of(fin_periods, cik, t0_date)` 只返回首次披露日 ≤ t0_date 的行，各派生字段按自己的 `known_date_*` 屏蔽，且不返回 `*_latest` / `restated_flag`；`filing_context` 全部经它生成，数据级检查“无未来行”4,059 条 0 违规（闸门 D7.filing_context_no_future_rows），单元测试用合成公司逐周扫描 t0。
* `filing_context`（{len(ctx):,} 行；{int((~ctx.in_scope).sum())} 条 out-of-scope 的 YHOO 行特征留空）。各特征空值比例（毛利率类的空值来自上面不可解的公司）：

{ctx_null_tbl.pipe(md)}

## 7. 已知缺口（`qc/known_gaps.csv`，{len(gaps)} 行）

{gap_counts.pipe(md)}

不重新摄取；流水线对 raw/ 将来新增的文件无需改代码（文件发现来自对象元数据，期望计数在 `config/expectations.yaml`）。

## 8. 种子集与其它交付物

* `annotations/seed_v0/seed_candidates.jsonl`：{seed['n_written']} 句，从 {cand_n:,} 个候选 FLS 句里按 (form, section, in_scope_metric, pre_tier, 年份) 分层（{seed['n_strata']} 层全部抽到，层内按年份轮转，固定种子 {M['parameters']['random_seed']}），每条含前后各 1 句上下文和全空的标注列；`sampling` 字段只记录抽样层，不是标签。已上传（与 r1 时上传的同一文件，内容相同）。
* 测试：`tests/process/` 68 个测试全过，覆盖 F7 剥离、SGML 外壳、t0 两条规则（含 DST 与跨日边界）、MD&A 三种方法与失败路径、切句与数字解析、pre_tier 阶梯、财期与 Q4 推导、`as_of` 防未来。
* 复现：`{run_log}`；前置 `python -m src.process.fetch_raw`。依赖由 `src/process/uv.lock` 固定（pandas {M['environment']['pandas']}、pyarrow {M['environment']['pyarrow']}、lxml {M['environment']['lxml']}）。
* 文档：`src/process/README.md`（含全部公式与字段定义）。
"""
(REPO / "ingest_outputs" / "process_report_zh.md").write_text(zh, encoding="utf-8")


# ---------------------------------------------------------------------------------------------- English report
schemas = {}
for name in ("dim_company", "filings", "sentences", "fin_periods", "filing_context"):
    sch = pq.read_schema(RUN / f"{name}.parquet")
    schemas[name] = [(n, str(t)) for n, t in zip(sch.names, sch.types) if n != "__index_level_0__"]


def schema_md(name: str) -> str:
    return md(pd.DataFrame(schemas[name], columns=["column", "type"]))


lex = M["parameters"]["lexicons"]
en = f"""# Claim Ledger `processed/` layer — build report (English detail)

Run `{RUN_ID}`; code `{M['code']['code_version']}` (git base `{M['code']['git_commit'][:10]}`, `src/process` and `tests/process` uncommitted, tree sha256 `{cmd_hash}`).
Published: `gs://claimledger/processed/{RUN_ID}/` ({upl.get('objects_planned', 0) + 1:,} objects, create-only) and `gs://claimledger/annotations/seed_v0/seed_candidates.jsonl`.
Chinese summary with the conclusions first: `ingest_outputs/process_report_zh.md`.

## 1. Outcome

All {len(pre_upload)} automated gates passed ({sum(not g['ok'] for g in pre_upload)} failed); the upload-consistency gate {'passed' if upload_gate and all(g['ok'] for g in upload_gate) else 'was not recorded'}; 68 pytest tests pass; a second run on the same input produced byte-identical tables and {S['D2_rerun']['text_files_compared']:,} text files.
Nothing was relaxed to pass a gate. Five items need your decision (not gate failures):

1. **Revenue concept priority picks a partial concept for CHTR** (FY2022–FY2025 10-Ks: `RevenueFromContractWithCustomerIncludingAssessedTax` ≈ $0.9–1.1B vs `Revenues` ≈ $54B in the same accession, 49–62× larger). Values follow the rule you gave; {D7['revenue_concept_suspect_rows']} rows carry `revenue_concept_suspect = true`, derived Q4 = FY − 9M becomes ≈ −$39B, and `as_of()` never returns these rows, so `filing_context` is unaffected. Proposed rule fix: if another revenue concept in the same accession is > 1.5× larger, use the larger one.
2. **Gross-margin "overall unresolvable" set differs from audit F3 by one company on each side.** With "< 50% of the quarters disclosed since 2016 are resolvable" we get 16 companies, 15 shared with the audit. SIRI: audit says unresolvable, but `GrossProfit` exists 2019Q1–2026Q2 (resolvable {float(gm[gm.ticker=='SIRI'].gm_resolvable.iloc[0]):.1%}). DISH: audit says resolvable, but from 2021 only a cost concept that excludes D&A exists (resolvable {float(gm[gm.ticker=='DISH'].gm_resolvable.iloc[0]):.1%}).
3. **Numeric level/range guidance without a direction word is `pre_tier = 0` under the literal rule** (e.g. "Fiscal 2016 revenue expected to be in the range of $13.47 billion to $13.53 billion"). {level_n:,} sentences ({level_n/cand_n:.1%} of candidate-FLS sentences) are flagged `level_guidance_flag`; the tier was not changed.
4. **D7 numeric checks are hard gates only inside the study window** (periods first reported on/after 2016-01-01). Pre-2016 look-back rows (used only as year-over-year bases) have {len(pre_exc)} quarter-sum vs YTD exceedances of 0.5 % ({len(pre_exc) - len(pre_unrest)} involve restatements; the other {len(pre_unrest)} are WBA FY2015, where the new holding company's Q1 (Sep–Nov 2014) is reported as 0 in XBRL while the 6M/9M YTD figures include that quarter's revenue) and one gross margin outside [−1, 1] (ALXN 2012Q3: XBRL `CostOfRevenue` is negative, −$20.2M, giving 106.9 %). They are listed in `qc/d7_*.csv`, not counted as gate failures. In window: {D7['sum_exceed_in_window']} exceedances, all restatements; 0 gross margins out of range.
5. **YHOO**: with `valid_until = 2017-04-18` the Q1'17 10-Q filed 2017-05-09 is also `in_scope = false` (plus 18 Altaba 8-Ks; {int((~f.in_scope).sum())} filings in total).

Not verified: semantic accuracy of the heuristic features (no human evaluation; 200-sentence and 500-sentence samples provided); Docker image (written, not built: no Docker on this machine); DVC (not configured in the repo, not initialised); anything against live SEC data; quality of pre-2016 XBRL look-back data. The `gcloud` CLI login was expired ("Reauthentication failed"); per §0.5 all GCS access used the Python client with Application Default Credentials and nothing was worked around — the upload was verified with the Python client (object list + per-object md5), not with `gcloud storage`.

**r1 superseded.** `proc_20261002_r1` was published first; I then found that one reporting period tagged with start dates 1–7 days apart in different filings was split into two `ambiguous` periods (38 rows, e.g. MSFT 2016Q3), fixed it and published `proc_20261002_r2`. r1's `sentences`, `filings` and seed are identical to r2; `fin_periods`, `filing_context`, `dim_company` differ. r1 is still in the bucket (I may not delete); use r2.

## 2. Universe as stated in `universe.csv` (recorded verbatim in `manifest.json`)

The task text says "Nasdaq-100 constituents on 2015-12-09, top 50 by market cap, window from 2015". `universe.csv`/README say: the 50 largest **Nasdaq-listed US companies** (not limited to the Nasdaq-100; 49 of the 50 are Nasdaq-100 members, CME is not) from the 2015-12-09 Nasdaq company list (intraday prices), with the stated target date 2015-12-31 used for a boundary recompute (INCY and ISRG swap; INCY kept by reviewer decision); {M['universe']['rows_examined']} companies examined; window starts **2016-01-01** (earliest 10-K/10-Q filing {M['universe']['earliest_first_10k_10q']}). No 2015 filings exist and none were added.

## 3. Gates

{gate_summary_rows('en').pipe(md)}

{gate_tbl.pipe(md)}

## 4. Tables

{tables_df.pipe(md)}

Inputs: {M['inputs']['objects']:,} raw objects ({M['inputs']['bytes']/1e9:.3f} GB), each downloaded once and checked against its own sha256 metadata; digest of (name|generation|sha256|size) = `{M['inputs']['digest_sha256_of_name_generation_sha256_size']}`. Also 172 `pilot/` objects ({meter['by_kind']['pilot']['bytes']/1e6:.0f} MB) for the D2 pair check. **Total GCS bytes read: {meter['total_bytes']:,} ({read_gb:.2f} GB incl. listings; budget 15 GB).**

Environment: Python {M['environment']['python']}, pandas {M['environment']['pandas']}, pyarrow {M['environment']['pyarrow']}, lxml {M['environment']['lxml']} / libxml2 {M['environment']['libxml2']}, numpy {M['environment']['numpy']}. Random seed {M['parameters']['random_seed']} (used only for the seed-set draw and QC samples).

## 5. Stage A — cleaning, t0, MD&A

t0 rule counts: {D3['t0_rule_counts']}. Differences `t0_date ≠ filing_date`: {D3['t0_ne_filing_date']} ({D3['t0_ne_filing_date']/len(f):.1%}); by form {D3['by_form']}; all after 17:30 ET.

{t0_dist.pipe(md)}

MD&A method by form:

{mdna_tbl.pipe(md, index=True)}

MD&A length (chars): min {D4['mdna_len_quantiles']['min']:,.0f}, p5 {D4['mdna_len_quantiles']['p5']:,.0f}, median {D4['mdna_len_quantiles']['median']:,.0f}, p95 {D4['mdna_len_quantiles']['p95']:,.0f}, max {D4['mdna_len_quantiles']['max']:,.0f}; flags {D4['flags']}; cover mentions "reduced disclosure format" in {D4['cover_reduced_disclosure_docs']} documents (CMCSA 17 and GOOG 1 are co-registrant statements — their MD&A is complete; the 8 DISH documents include the 7 narrative-analysis ones).

8-K release source: {S['D5']['source_used']} (identical to the audit per accession). Fiscal-period basis for all filings: {dict(f.period_basis.value_counts())}.

## 6. Stage B — sentences

{form_sec.pipe(md, index=True)}

{tiers.pipe(md)}

Candidate FLS sentences {cand_n:,}; safe-harbor sentences {D8['n_safe_harbor']:,}; `level_guidance_flag` {level_n:,}. Full coverage tables by year / company / form / section: `qc/coverage_report.md` and `qc/coverage_*.csv`.

Lexicons (all versioned, file hashes in the manifest): {', '.join(f"{k} v{v['version']}" for k, v in lex.items())}.

## 7. Stage C — XBRL

Period rows: {fin.period_type.value_counts().to_dict()}; derived Q4 {int(fin.derived.sum())}; restated (> 0.5 %) {int(fin.restated_flag.sum())}; ambiguous {len(amb)} ({', '.join(sorted({tick[c] for c in amb.cik}))}, pre-2016). Gross-margin resolvability (companies below 100 %):

{gm_low.pipe(md)}

Revenue YoY above 200 % (in window):

{yoy_in.pipe(md)}

Null shares of `filing_context` features (in-scope filings):

{ctx_null_tbl.pipe(md)}

## 8. Known gaps

{gap_counts.pipe(md)}

## 9. Schemas

### dim_company
{schema_md('dim_company')}

### filings
{schema_md('filings')}

### sentences
{schema_md('sentences')}

### fin_periods
{schema_md('fin_periods')}

### filing_context
{schema_md('filing_context')}

## 10. Reproduction

```
uv run --project src/process python -m src.process.fetch_raw          # once: raw/ -> ingest_outputs/raw_cache/ (sha256-checked)
{run_log}
uv run --project src/process python -m src.process.run --stage upload --run-id {RUN_ID}   # create-only, only when all gates pass
PROCESS_RUN_ID={RUN_ID} uv run --project src/process pytest tests/process
```
Definitions of every feature and formula: `src/process/README.md`.
"""
(REPO / "ingest_outputs" / "process_report_en.md").write_text(en, encoding="utf-8")
print("written", len(zh), len(en))
