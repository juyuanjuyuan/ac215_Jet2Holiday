# 第一档宏观数据：采集范围与时间规则

- 团队授权：2026-10-15，owner 明确批准将第一档宏观数据加入 `claimledger` bucket，未来与其他 columns 一起作为 predictors。记录：[ADR-0009](decisions/ADR-0009-first-tier-macro-acquisition.md)、[工作日志](worklog/juyuanjuyuan/1015.md)、[PR #37](https://github.com/juyuanjuyuan/ac215_Jet2Holiday/pull/37)。
- 原第一档清单共 **27 个指标**；owner 随后明确选择原始官方来源表，批准本次先存其中 **22 项**。UMCSENT、WTI、Baa 利差、VIX、NFCI 这 5 项不在本次运行。第二档 SPF、SEP、CFNAI 等也不在范围。`T10Y2Y` 不单独拉。
- 本文件是共享记录；本机原草稿位于 `ingest_outputs/macro_plan/macro_data_plan_draft.md`，该目录仍被 git 忽略。

## 时间规则

**按发布日对齐,不是按它所指的月份。** 3 月的 CPI 在 4 月中旬才发布,特征只能在发布之后使用。

必须区分 `observation_period`（数据描述的月份/季度/日期）、`release_date` / `available_at`（实际发布或可得时间）、`revision_date` / vintage（该版本何时公开）、`retrieved_at`（本次下载时间）。下载时间不能冒充历史发布时间；月份的第一天不能冒充发布时间。

日频数据同样需要可得时间证据，不能一律按前一交易日收盘处理。例如 [Federal Reserve H.10](https://www.federalreserve.gov/releases/h10/) 按周发布前一周的日频汇率；DFF 是有效利率，不是收盘价。若只有发布日期、没有时刻，未来构造特征时需要保守处理同日数据。该细节尚未编码为特征策略。

## 待决定：修订值如何进入模型（D23）

**TBD / 待决定，当前不训练、不做 claim join。** 预测目标是 claim 在 target period 前能否实现的概率，不是宏观初值发布对市场的即时冲击；团队认为修订后的宏观状态更有价值。因此采集应尽量保留初值和后续版本，不只留下首次发布值。

之后再决定采用预测时点已发布的最新修订、首次发布值作为对照、具体滞后/变换，以及是否需要另设动态预测时点。当前 t0 规则仍然适用：在 t0 之后公布的修订不能倒填为 t0 特征。宏观预测变量的 vintage 政策与 first-reported XBRL 标签不是同一个决定。特征选择只使用开发集。

## 第一档清单

下列 FRED ID 仅标识指标身份；本次直接从原始官方机构获取，未调用 FRED/ALFRED。已采集 22 项，另外 5 项保留为原清单记录。原始机构的单位可能不同，例如 BEA 原表以 millions 保存，未伪称为 FRED 的 billions；映射和原单位在 `src/ingest/config/macro.yaml`。

| 组 | 序列 ID | 内容 | 频率 |
|---|---|---|---|
| 需求/增长 | GDPC1 | 实际 GDP | 季 |
| 需求/增长 | PAYEMS | 非农就业 | 月 |
| 需求/增长 | UNRATE | 失业率 | 月 |
| 需求/增长 | ICSA | 初次申请失业金 | 周 |
| 需求/增长 | INDPRO | 工业产出 | 月 |
| 需求/增长 | RSAFS | 零售销售 | 月 |
| 需求/增长 | PCEC96 | 实际个人消费 | 月 |
| 需求/增长 | UMCSENT | 密歇根消费者信心 | 月 |
| 成本/通胀 | CPIAUCSL | CPI，季调 | 月 |
| 成本/通胀 | CPILFESL | 核心 CPI，季调 | 月 |
| 成本/通胀 | PCEPILFE | 核心 PCE 价格指数 | 月 |
| 成本/通胀 | PPIACO | PPI 全部商品 | 月 |
| 成本/通胀 | CES0500000003 | 全部私营平均时薪 | 月 |
| 成本/通胀 | DCOILWTICO | WTI 原油价格 | 日 |
| 利率/金融 | DFF | 有效联邦基金利率 | 日 |
| 利率/金融 | DGS2 | 2 年期国债收益率 | 日 |
| 利率/金融 | DGS10 | 10 年期国债收益率 | 日 |
| 利率/金融 | T5YIE | 5 年期盈亏平衡通胀 | 日 |
| 利率/金融 | BAA10Y | Baa 信用利差 | 日 |
| 利率/金融 | VIXCLS | VIX | 日 |
| 利率/金融 | NFCI | 芝加哥联储金融状况指数 | 周 |
| 汇率 | DTWEXBGS | 广义美元指数 | 日 |
| 汇率 | DEXCHUS | 人民币/美元 | 日 |
| 汇率 | DEXUSEU | 美元/欧元 | 日 |
| 汇率 | DEXJPUS | 日元/美元 | 日 |
| 资本开支 | NEWORDER | 核心资本品新订单，非国防、不含飞机 | 月 |
| 资本开支 | PNFI | 私人非住宅固定投资 | 季 |

候选下载窗口沿用原草稿：观测期从 2011-01-01，历史版本尽量覆盖 2015-01-01 至下载日。超出窗口的原始整包可保留但不得伪称已完成窗口筛选。缺少版本或发布时间应显式列为缺口，不用当前值回填。

## 来源核对与本次执行状态（2026-10-15）

**已采集并上传：`macro_20261015_r1`。** owner 在 response annotation 1 中明确批准原始官方来源表所列数据入 bucket；该表覆盖 22 项。本次未使用 FRED/ALFRED，无需其 API key。

- `gs://claimledger/raw/macro/`：**52 对象，30,323,837 bytes**，包括 51 个原样响应和 1 份清单。
- 清单：`gs://claimledger/raw/macro/_manifests/macro_20261015_r1/manifest.json`，SHA-256 `52ae67710c60c396a1d97144bd634f3134f7e515793c1d4fb6c21e2c5e654f11`。
- 5 年盈亏平衡通胀单独由代码生成：`gs://claimledger/processed/macro_20261015_r1/macro/t5yie.csv`，**3,947 行，175,448 bytes**。公式是同日 nominal 5Y − real 5Y，单位 percentage points；原始两条收益率均保留，未填补缺失日期。
- **53/53 文件回读 SHA-256 匹配**；上传重跑全部为 `exists`，raw 的 generation/hash/size digest 不变。两个独立 run report 位于 `runs/macro_macro_20261015_r1_e3203b02.json` 和 `runs/macro_macro_20261015_r1_c1662460.json`。
- 共享验证记录：[evidence](evidence/macro/macro_20261015_r1.json)；原始响应和逐对象 HTTP/请求元数据以 bucket 清单为准。raw digest：`b0ce59c66e1d02865660e397f3091ffebf738b01504b09045605f3d5ae9b7848`。

[FRED 官方条款](https://fred.stlouisfed.org/legal/#prohibitions-fred-api) 的 API Prohibitions (k)/(l) 限制机器学习相关访问和缓存/归档；适用范围含 ALFRED。草稿中“免费、公开，因此可直接入 bucket 并训练”的假设不充分。[BAA10Y 官方说明](https://fred.stlouisfed.org/series/BAA10Y) 另有 Moody's 限制。owner 随后已经批准直接从原始官方机构获取选中的 22 项。本次原始来源授权与 bucket 写入均已执行；其余 5 项不在当前运行中。

本次来源：BEA、BLS、Census、DOL、Federal Reserve Board 和 Treasury。没有用其他指标替代未采集的 5 项。完整历史版本仍是缺口，不能把本次快照标成历史 point-in-time 特征表。

## 原始官方来源映射

选中的 22 项已按清单下载；另 5 项仍仅为来源记录。整包保留源格式，其中附带的其他序列不是选定特征。完整历史 vintage 与训练构造均未完成。

| 第一档指标 | 原始机构与入口 | 版本/用途缺口 |
|---|---|---|
| GDPC1、PNFI | BEA [Section 1 XLSX](https://apps.bea.gov/national/Release/XLS/Survey/Section1All_xls.xlsx)；NIPA T10106/A191RX、T10105/A008RC | 最新修订历史；[历史发布档案](https://apps.bea.gov/histdata/histChildLevels.html?HMI=2)待逐期核对 |
| PCEC96、PCEPILFE | BEA [Section 2 XLSX](https://apps.bea.gov/national/Release/XLS/Survey/Section2All_xls.xlsx)；T20806/DPCERX、T20804/DPCCRG | 同上；历史表格行号会变，按 account code/标题识别 |
| PAYEMS、UNRATE、CES0500000003、CPIAUCSL、CPILFESL、PPIACO | [BLS v1 API](https://api.bls.gov/publicAPI/v1/timeseries/data/)；ID 依次 CES0000000001、LNS14000000、CES0500000003、CUSR0000SA0、CUSR0000SA0L1E、WPU00000000 | 无 key，2011–2020 / 2021–2026 分两批；API 是最新历史，未来仍需 [CPI](https://www.bls.gov/bls/news-release/cpi.htm)、[就业](https://www.bls.gov/bls/news-release/empsit.htm)、[PPI](https://www.bls.gov/bls/news-release/ppi.htm)发布档案恢复历史版本 |
| INDPRO | Fed [G.17 完整数据](https://www.federalreserve.gov/releases/g17/Current/ipdisk/alltables.htm)、[发布索引](https://www.federalreserve.gov/releases/g17/default.htm) | 本次保存当前工业产出季调历史包；历史发布索引也已保存，未批量恢复每次 vintage |
| RSAFS | Census [零售历史表](https://www.census.gov/retail/sales.html)、[发布档案](https://www.census.gov/retail/marts/historic_releases.html) | 最新 XLSX 与历史发布分开；Census API 目前需 key，静态文件路径不需要 |
| NEWORDER | Census [New Orders XLSX](https://www.census.gov/manufacturing/m3/prel/historical_data/histshts/naics/naicsnop.xlsx)，NXA 季调；[历史发布](https://www.census.gov/manufacturing/m3/historical_data/index.html) | 整包最新历史，旧发布多为 PDF；不默认为全量 vintage |
| DFF、DGS2、DGS10 | Fed [H.15 XML ZIP](https://www.federalreserve.gov/releases/h15/data/FRB_h15_xml.zip)；DFF 另可用 [NY Fed API](https://markets.newyorkfed.org/static/docs/markets-api.html) EFFR | 发布滞后/历史纠错要保留；完整 vintage 深度未验证 |
| T5YIE | Treasury [名义收益率 XML](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=2011)及[实际收益率 XML](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_real_yield_curve&field_tdr_date_value=2011)的 5Y | 同日 BC_5YEAR − TC_5YEAR 已计算并单独保存为派生数据；无 imputation |
| DTWEXBGS、DEXCHUS、DEXUSEU、DEXJPUS | Fed [H.10 XML ZIP](https://www.federalreserve.gov/releases/h10/data/FRB_h10_xml.zip) | 每周发布上一周的日值；历史 vintage 完整性未验证 |
| ICSA | DOL [national claims](https://oui.doleta.gov/unemploy/claims.asp)、[发布档案](https://oui.doleta.gov/unemploy/claims_arch.asp) | 必须选择国家级季调系列；行政原始报表不能当作 ICSA 替代 |
| NFCI | Chicago Fed [current data](https://www.chicagofed.org/research/data/nfci/current-data) | 全历史重估；完整 vintage 与[用途条款](https://www.chicagofed.org/utilities/legal-notices)需澄清 |
| DCOILWTICO | EIA [价格定义及来源](https://www.eia.gov/dnav/pet/TblDefs/pet_pri_spt_tbldef2.asp) | 来源含 Refinitiv/LSEG，不能直接假定 EIA 通用复用说明覆盖此序列 |
| VIXCLS | Cboe [历史数据](https://www.cboe.com/tradable_products/vix/vix_historical_data) | 共享存储和训练用途权限未核实 |
| UMCSENT | Michigan [tables](https://www.sca.isr.umich.edu/tables.html) | 有版权说明；preliminary/final 历史与用途待核实 |
| BAA10Y | [原序列说明](https://fred.stlouisfed.org/series/BAA10Y)：Moody's Baa 减 10Y Treasury | Moody's 许可障碍，未找到开放原始端点；不替换为另一利差 |

## 采集完成时的验收

1. 原始响应按来源、序列/数据集和下载快照组织，create-only 上传；响应字节不手改。已实现路径：`raw/macro/<provider>/<dataset>/<snapshot>/...`；清单位于 `_manifests/<snapshot>/manifest.json`。
2. 每个对象带原始 URL、许可/引用说明、SHA-256、下载时间、fetcher；观测期和版本范围写入索引/报告。不在 URL、报告、元数据或 git 中保存 key。
3. 报告区分 created / exists / failures / gaps；保留每个序列的覆盖期、版本深度和可得时间证据。最新快照不标为完整 point-in-time 数据。
4. 验证离线测试、缓存重放一致性、create-only 重跑、GDP 至少一项不同修订值、GCS 内容与元数据 hash、一致的 bucket digest。实际数字写入日志、STATUS 和 data_versions.yaml。
5. 本次 22 项采集与发布验证已完成；不得宣称原第一档 27 项齐全，或宏观特征已可直接训练。

## 本次覆盖和已知缺口

| 指标 | 观测起点 | 最后观测期 | 窗口内数值条数 |
|---|---|---|---|
| CES0500000003 | 2011-01-01 | 2026-09-01 | 189 |
| CPIAUCSL | 2011-01-01 | 2026-09-01 | 188 |
| CPILFESL | 2011-01-01 | 2026-09-01 | 188 |
| DEXCHUS | 2011-01-03 | 2026-10-09 | 3946 |
| DEXJPUS | 2011-01-03 | 2026-10-09 | 3946 |
| DEXUSEU | 2011-01-03 | 2026-10-09 | 3946 |
| DFF | 2011-01-01 | 2026-10-13 | 5765 |
| DGS10 | 2011-01-03 | 2026-10-13 | 3946 |
| DGS2 | 2011-01-03 | 2026-10-13 | 3946 |
| DTWEXBGS | 2011-01-03 | 2026-10-09 | 3931 |
| GDPC1 | 2011-01-01 | 2026-04-01 | 62 |
| ICSA | 2011-01-01 | 2026-09-19 | 821 |
| INDPRO | 2011-01-01 | 2026-08-01 | 188 |
| NEWORDER | 2011-01-01 | 2026-08-01 | 188 |
| PAYEMS | 2011-01-01 | 2026-09-01 | 189 |
| PCEC96 | 2011-01-01 | 2026-08-01 | 188 |
| PCEPILFE | 2011-01-01 | 2026-08-01 | 188 |
| PNFI | 2011-01-01 | 2026-04-01 | 62 |
| PPIACO | 2011-01-01 | 2026-09-01 | 189 |
| RSAFS | 2011-01-01 | 2026-08-01 | 188 |
| T5YIE | 2011-01-03 | 2026-10-14 | 3947 |
| UNRATE | 2011-01-01 | 2026-09-01 | 188 |

日期列是**观测期**，不是发布日期。所有序列从 2011 年覆盖至 2026 年，但不是每天/每月都存在值：

- CPI、核心 CPI 和失业率的原始响应中缺 **2025-10**，未填补。日频缺值/非交易日也不填补。
- DOL national claims 查询当前只返回至 **2026-09-19**；零售月度历史至 **2026-08**。零售发布 HTML 另保留 2026-09 的 advance release 信息，未将 HTML 数字自动并入历史表。
- BLS 3 个发布档案索引 HTML 返回 **403**；统计 API 数据成功。缺口写进 manifest；未绕过访问限制。这些是补充发布证据缺口，不是 22 项统计历史缺失。
- BEA GDP vintage workbook 保留 **1,076 条发布估计记录**（当前美元水平与实际增速），例如 2026Q2 实际 GDP 增速第二估计 1.5%、第三估计 2.2%。它**不等于** GDPC1 实际 GDP 水平的全量 vintage。
- H.10 原始 XML 的 Broad 指数 `UNIT` 标签仍写 1997 base；其当前 JRXWTFB_N.B 系列为 2006 起的新指数。原标签原样保留，配置注明来源标签冲突，不能悄悄改写原响应。
- 历史每次 release/vintage 尚未恢复齐全。`historical_vintages_complete=false`，D23 仍 **TBD**；本次未做 claim join、模型训练或留出集评估。
