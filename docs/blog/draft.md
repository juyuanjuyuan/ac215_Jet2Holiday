![Claim Ledger logo: a dark blue square with three light bars of rising height, each with an orange mark above it, beside the name Claim Ledger](../design/logo/claimledger-lockup-light.png)

# Did they deliver? A scoreboard for what companies promise

*The Claim Ledger team, Harvard AC215, December 2026*

Every quarter, public companies tell investors what is coming: "we expect revenue between this and that next quarter." A few months
later the real number arrives, and the promise is mostly forgotten. Nobody keeps a running record of which companies hit their own
targets.

We built Claim Ledger to keep that record.

## The problem

Guidance shapes what analysts, journalists and investors expect. Yet checking it is tedious: the statements are buried in long legal
documents, and the results arrive in a different document months later. By hand, for hundreds of companies over a decade, it does not
happen.

## The solution: a scoreboard for corporate forecasts

Claim Ledger reads the official filings that companies send to the US Securities and Exchange Commission (SEC), finds the
forward-looking statements, and checks each one against what the company itself reported later. It covers 350 Nasdaq companies,
including since-delisted ones, so the record is not limited to today's survivors.

Each company's page in the web app, McCormick's below, shows a track record by topic (revenue, gross margin, capital spending) and
horizon (a quarter or a year), next to the rate for comparable companies, with the number of claims behind it and an uncertainty
range. There is no single "trust score".

![Screenshot of McCormick's page in the Claim Ledger web app: for revenue, capital spending and gross margin guidance over a year, a card shows the share of the company's checked claims that came true beside the rate for all other companies, each with its number of claims and an interval chart comparing the two.](screenshots/app_ledger_mkc.png)

## How it works, in three steps

**1. Read.** A large language model reads each filing and extracts the statements about the future. Every statement
must quote a sentence found in the filing, and a second pass checks the first.

**2. Check.** Each statement becomes a claim with a target and a deadline. After the deadline, it is checked against the numbers the
company later reported, using the first published figure rather than any later correction. The answer is one of four: fulfilled, not
fulfilled, withdrawn, or "cannot tell" when the data are missing; we never fill gaps with guesses.

**3. Forecast.** For claims whose deadline has not arrived, a machine-learning model estimates what the company will report, with a
range rather than a single number, and how likely the target is to be met. The probability is updated every week as new filings
arrive.

All of this runs on Google Cloud. Every code change is tested automatically and, once merged, deployed to a Kubernetes cluster within
minutes; a weekly job collects new filings and updates the ledger.

![Claim Ledger architecture: data, models, product and operations layers](../design/architecture.png)

## What we found

Most guidance is met: of the revenue claims issued from 2025 onward, kept aside until the very end, 88% came true. Specific promises
fare better than vague ones. Among older claims, the most precise kind was met 89% of the time, against 73% for the vaguest.

![Dot-and-interval chart of the share of development revenue claims met, by specificity tier: the most specific tier is met far more often than the two vaguer tiers; a line marks the reweighted rate.](../report/figures/ladder.png)

Our model predicts the revenue a company will report more accurately than the company's own guidance midpoint. Its range is meant to
catch four outcomes out of five; it caught 78% on the held-out claims, and 91% on 44 newer claims whose results arrived only this
autumn.

The probability moves when results arrive, even when the guidance does not. McCormick expected 2026 net sales to grow 13% to 17% and
never changed it; our probability rose from 28% to 79% after its first-quarter report and reached 97% after the third. Pegasystems
never revised its $2.0 billion revenue target, but after a weak first quarter the probability fell from 35% to 9%. The chart replays
our model on what was public each week.

![Line chart of the weekly probability that 2026 revenue guidance is met. McCormick, guidance unchanged all year, jumps from 28% to 79% after its first-quarter report and reaches 97% after the third; Pegasystems, guidance unchanged, falls from 35% to 9% after its first-quarter report and ends near 3%.](../report/figures/dynamic_examples.png)

## The honest part

Some results are negative, and we say so.

- **The early probability adds little.** When guidance is issued, our probability that it will be met is no better than the historical
  rate. A second model that updates weekly does better closer to the reporting date, but does not beat the analysts' consensus.
- **We cannot check everything.** Of the recent revenue claims, 46% cannot be verified by our method, mostly figures that companies
  define themselves. Without assumptions, the true rate over all of them could be anywhere from 48% to 94%.
- **Small samples.** The newest test set has only 44 claims, so its results are fragile.
- **Not a trading signal.** A test we registered in advance found no evidence that our probability predicts stock returns.

Claim Ledger is not investment advice, and a missed target is not an accusation of bad faith: business conditions change.

## Why it matters, and what is next

Guidance is one of the few places where companies put a checkable number on their own future. With Claim Ledger, anyone can open a
company, see how often its past promises came true, and click any verdict to read the sentence it came from.

![Screenshot of a claim page in the Claim Ledger web app: McCormick's October 2022 statement "McCormick expects 2022 sales to range from comparable to 2021 to an increase of 2%", read as revenue growth of 0% to 2% for its 2022 fiscal year and marked fulfilled. A bar shows the guided range with the reported growth inside it and the model's range below, next to the claim as extracted and how the verdict was checked against the first-reported financial data, with a link to the filing.](screenshots/app_claim_mkc_fy2022.png)

Next, we want more kinds of claims and sharper early probabilities.

Try the demo at [the Claim Ledger app](https://8-233-109-244.sslip.io) and read the code and the full report in [our
repository](https://github.com/juyuanjuyuan/ac215_Jet2Holiday).

<!-- review notes -->
## Review notes for the team (not published; not counted)

- Every number is in `docs/report/numbers.md`: 350 `[D1]`, 88% `[H2]`, 89% and 73% `[S8]` `[S6]`, 78% `[H5]`, 91% and 44 `[P5]` `[P2]`,
  46% `[S11]`, 48% to 94% `[S14]`. Claims: A0 vs guidance midpoint `[H3]`; t0 probability vs base rate `[H8]`; dynamic model `[H12]`-`[H14]`,
  consensus `[H15]`; the second model is B2p; trading `[T1]` `[T3]` `[T11]`. "Four outcomes out of five" is the interval's target coverage `[H5]`, written in words.
  The dynamic-probability example: 13% to 17% `[X1]` `[X2]`, 28% `[X4]`, 79% `[X5]`, 97% `[X7]`, $2.0 billion `[X8]`, 35% `[X10]`, 9% `[X11]`
  (two live claims replayed by the served B2p, `dynamic.history`; why these two and the news behind each move:
  `docs/evidence/ms5/blog_dynamic/README.md`). It is a replay, not what the app showed at the time (the app published values from
  2026-11-20; since the ADR-0051 amendment of 2026-12-15 its claim page shows the replay too, labelled); the text and the figure say so.
- Done: the header image is the team logo (`docs/design/logo/claimledger-lockup-light.png`, M5-06.13; use `-dark` on a dark page).
  The repository will be made public before the post goes out (team, 2026-12-13), so its link stays.
- Still to decide before publishing (M5-07.6): (1) the byline: members' names only if each agrees; (2) the demo link: settled, the GKE
  app stays up until the course grades are final (D10 change of 2026-12-14, `docs/deployment.md`), so the link can stay; (3) the
  platform and account. Images on the platform are uploaded from the paths above; the relative paths only work in the repository.
- The 2026-12-10 phone screenshot of the ledger was removed: it showed the app before the home page and black-and-gold redesign merged
  on 2026-12-12. Since 2026-12-15 the post has five figures besides the logo: two screenshots of the app (McCormick's ledger and its
  FY2022 revenue claim page, `docs/blog/screenshots/`), the architecture, the specificity ladder and the dynamic example. The
  screenshots show the live API's answers of 2026-12-15 (`/v1/version` `09a47a45`, label run `labels_20261209_r1`) rendered by the
  deployed frontend code; how they were taken and how to redo them: `docs/evidence/ms5/blog_screenshots/README.md`. Numbers visible
  only in a screenshot are not quoted in the text. The claim shown was issued in 2022 (development set), not a held-out claim.
