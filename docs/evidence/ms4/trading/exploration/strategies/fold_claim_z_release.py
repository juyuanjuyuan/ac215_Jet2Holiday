"""Claim level: p as a z-score against the earlier claims of its own family and issue year, against the release return."""
NAME = "fold_claim_z_release"
FAMILY = "fold_aware_release"
KIND = "slope"
SEEN = "V6b of the trading test (Test 1 within family), seen on all development rows of 2019 to 2024: the same signal with the yearly level of p removed"
PARENT = "ref_claim_p_within_family"
DESCRIPTION = """
Unit: one claim. Signal: the claim's probability p (M4-15's kept model) as a z-score against the earlier claims of its own family
AND its own issue year (the fold: the model is refitted and recalibrated per issue year, so the level of p shifts with the year);
every claim of that family and year with a strictly earlier t0 date, at least 30 of them. The first claims of a family in a year
have no signal (865 of the 14,050 search claims, most of them issued in January). Primary: the slope of the three-day
three-factor abnormal return at the claim's resolving release (`car`, realised on `day2`) on that z-score, with the size control
`log_revenue_q`, errors clustered by company. Expected sign, written before the first run: POSITIVE (a more credible claim is
followed by a better release). Secondary: the same slope within the calendar month of the outcome (fe="M"); with the
market-adjusted return `car_mkt` (plain and within the month); without the size control; on the two halves of lab.early; and,
to read the change against the reference line on equal rows, the plain within-family z (all earlier claims of the family, at
least 50, as in ref_claim_p_within_family) on the rows that have the fold-aware z. The long-short alpha of this signal is the
primary of fold_claim_legs_alpha and is not repeated here. The signal is probability columns only and the outcome is the
release: it relates to the seen V6b.
"""

# Why it should work: p summarises, from what is public at t0, how often guidance of this kind was met. If investors take
# guidance at face value and do not discount the less credible claims, the surprise at the release goes with p. Within one
# issue year all p come from one fit, so the z against the same family and year compares like with like; the plain z of the
# reference also carries the recalibration level of the year, which is a calendar effect and not a ranking of claims.


def run(lab):
    c = lab.claims
    c["fold"] = c.t0_date.dt.year
    c["z"] = lab.pit_standardize(c, "p", by=["family", "fold"], kind="z", min_history=30)
    c["z_plain"] = lab.pit_standardize(c, "p", by="family", kind="z", min_history=50)
    early = lab.early(c)
    size = ["log_revenue_q"]
    same_rows = c[c.z.notna()]
    return {
        "primary": lab.slope(c, "car", "z", realized="day2", controls=size),
        "secondary": {
            "within_month": lab.slope(c, "car", "z", realized="day2", controls=size, fe="M"),
            "car_mkt": lab.slope(c, "car_mkt", "z", realized="day2", controls=size),
            "car_mkt_within_month": lab.slope(c, "car_mkt", "z", realized="day2", controls=size, fe="M"),
            "no_control": lab.slope(c, "car", "z", realized="day2"),
            "early_half": lab.slope(c[early], "car", "z", realized="day2", controls=size),
            "late_half": lab.slope(c[~early], "car", "z", realized="day2", controls=size),
            "plain_z_same_rows": lab.slope(same_rows, "car", "z_plain", realized="day2", controls=size),
        },
    }
