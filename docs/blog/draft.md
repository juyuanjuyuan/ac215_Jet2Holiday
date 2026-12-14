![Claim Ledger logo: a dark blue square with three light bars of rising height, each with an orange mark above it, beside the name Claim Ledger](../design/logo/claimledger-lockup-light.png)

# Did they deliver? A scoreboard for what companies promise

*The Claim Ledger team, Harvard AC215, December 2026*

Every quarter, public companies tell investors what is coming: "we expect revenue between this and that next quarter." A few months
later the real number arrives in another filing, and the promise is mostly forgotten. Nobody keeps a running record of which companies
hit their own targets, and whether vague promises fare differently from precise ones.

We built Claim Ledger to keep that record.

## The problem

Company guidance shapes what analysts, journalists and ordinary investors expect. Yet checking it is tedious: the statements are buried
in long legal documents and worded in many ways, and the results arrive in a different document, sometimes a year later. By hand, for
hundreds of companies over a decade, it does not happen.

## The solution: a scoreboard for corporate forecasts

Claim Ledger reads the official filings that companies send to the US Securities and Exchange Commission (SEC), finds the
forward-looking statements, and checks each one against what the company itself reported later. It covers 350 Nasdaq companies,
including since-delisted ones, so the record is not limited to today's survivors.

For every company, the web app shows a track record by topic (revenue, gross margin, capital spending) and horizon (a quarter or a
year), next to the rate for comparable companies, with the number of claims behind it and a range of uncertainty. There is
deliberately no single "trust score".

![Claim Ledger architecture: data, models, product and operations layers](../design/architecture.png)

## How it works, in three steps

**1. Read.** A large language model reads each filing and extracts the statements about the future. Every statement
must quote a sentence that really appears in the filing, and a second pass checks the first.

**2. Check.** Each statement becomes a claim with a target and a deadline. After the deadline, it is checked against the numbers the
company later reported, using the first published figure rather than any later correction. The answer is one of four: fulfilled, not fulfilled, withdrawn, or "cannot tell". When the data are missing, the answer is
"cannot tell"; we never fill gaps with guesses.

**3. Forecast.** For claims whose deadline has not arrived, a machine-learning model estimates what the company will report and how
likely the target is to be met, with a range rather than a single number. It is retrained as new filings arrive and replaced only when
the new version is at least as good.

All of this runs on Google Cloud. Every code change is tested automatically and, once merged, deployed to a Kubernetes cluster within
minutes; a weekly job collects new filings and updates the ledger.

## What we found

Most guidance is met: of the revenue claims issued from 2025 onward, which we kept aside until the very end, 88% came true. Specific promises
fare better than vague ones. Among older claims, the most precise kind was met 89% of the time, against 73% for the vaguest.

![Dot-and-interval chart of the share of development revenue claims met, by specificity tier: the most specific tier is met far more often than the two vaguer tiers; a line marks the reweighted rate.](../report/figures/ladder.png)

Our model predicts the revenue a company will report more accurately than the company's own guidance midpoint. Its range is meant to
catch four outcomes out of five; it caught 78% on the held-out claims, and 91% on 44 newer claims whose results arrived only this
autumn.

## The honest part

Some results are negative, and we say so.

- **The early probability adds little.** When guidance is issued, our probability that it will be met is no better than the
  historical rate. A second model that updates as new filings arrive does better closer to the reporting date, but it does not beat
  the analysts' consensus.
- **We cannot check everything.** Of the recent revenue claims, 46% cannot be verified by our method, mostly figures that companies
  define themselves. Without assumptions, the true rate over all of them could be anywhere from 48% to 94%.
- **Small samples.** The newest test set has only 44 claims, so its results are fragile.
- **Not a trading signal.** A test we registered in advance found no evidence that our probability predicts stock returns.

Claim Ledger is not investment advice, and a missed target is not an accusation of bad faith: business conditions change.

![Screenshot of the deployed company ledger for Apple on a phone: the track record per metric family and horizon, each next to the peer base rate with its sample size and an uncertainty interval.](../evidence/ms5/showcase_phone/1_ledger.jpg)

## Why it matters, and what is next

Guidance is one of the few places where companies put a checkable number on their own future. With Claim Ledger, anyone can open a
company, see how often its past promises came true, and click any verdict to read the sentence it came from. Investors, journalists
and students can judge guidance on evidence rather than memory. Next, we want more kinds of claims and sharper early probabilities.

Try the demo at [the Claim Ledger app](https://8-233-109-244.sslip.io) and read the code and the full report in [our
repository](https://github.com/juyuanjuyuan/ac215_Jet2Holiday).

<!-- review notes -->
## Review notes for the team (not published; not counted)

- Every number is in `docs/report/numbers.md`: 350 `[D1]`, 88% `[H2]`, 89% and 73% `[S8]` `[S6]`, 78% `[H5]`, 91% and 44 `[P5]` `[P2]`,
  46% `[S11]`, 48% to 94% `[S14]`. Claims: A0 vs guidance midpoint `[H3]`; t0 probability vs base rate `[H8]`; dynamic model `[H12]`-`[H14]`,
  consensus `[H15]`; the second model is B2p; trading `[T1]` `[T3]` `[T11]`. "Four outcomes out of five" is the interval's target coverage `[H5]`, written in words.
- Done: the header image is the team logo (`docs/design/logo/claimledger-lockup-light.png`, M5-06.13; use `-dark` on a dark page).
  The repository will be made public before the post goes out (team, 2026-12-13), so its link stays.
- Still to decide before publishing (M5-07.6): (1) the byline: members' names only if each agrees; (2) the demo link: the cluster is
  torn down on 12-16 (`docs/deployment.md`), so the post should say so or link the video; (3) the platform and account. Images on the
  platform are uploaded from the paths above; the relative paths only work in the repository.
- Screenshot numbers are from the live app and not in `numbers.md`: the text does not quote them.
