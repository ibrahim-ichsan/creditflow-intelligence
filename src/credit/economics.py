"""Decision-threshold economics: turning a PD into an approve/decline decision.

This module produces no observed figures. Every economic parameter (margin,
LGD) is a user-set assumption and must be recorded in docs/assumptions.md
with its label.

Known limitations:
- The Home Credit PD is default within the dataset's observation window, not
  annual default. Margin is normally quoted annually. The two quantities are
  NOT on the same horizon; the resulting threshold is therefore biased too
  tight. The dataset carries no default dates, so this cannot be corrected,
  only recorded.
- Defaulted loans are assumed to earn no margin at all. In reality some
  instalments are paid before default, so net loss here is slightly
  pessimistic.
- The cost of a wrong decline is forgone margin only. Reputational cost,
  customer lifetime value and discrimination risk are excluded.
"""

import numpy as np
import pandas as pd


def optimal_threshold(margin: float, lgd: float) -> float:
    """PD threshold that maximises expected value.

    For one applicant with exposure EAD, margin m and LGD L:

        expected value = EAD * [ (1 - PD) * m  -  PD * L ]

    Approve while that is positive, which gives:

        PD* = m / (m + L)

    Note that EAD cancels out: the optimal threshold does not depend on loan
    size, only on the ratio of m to L.

    Elasticities are equal in magnitude -- +L/(m+L) with respect to m and
    -L/(m+L) with respect to L -- so neither assumption deserves more
    scrutiny than the other.

    Args:
        margin: margin per performing loan, as a fraction of exposure
            (0.05 = 5%).
        lgd: loss given default, as a fraction of exposure (0.75 = 75%).

    Returns:
        The PD threshold. Applicants with PD <= threshold are approved.

    Raises:
        ValueError: if margin <= 0, or lgd lies outside (0, 1].
    """
    # Written as `not x > 0` rather than `x <= 0` deliberately: every
    # comparison against NaN returns False, so `x <= 0` would let a NaN
    # through and silently return a NaN threshold that declines everyone.
    if not margin > 0:
        raise ValueError("margin must be greater than 0")
    if not 0 < lgd <= 1:
        raise ValueError("lgd must lie within (0, 1]")
    return margin / (margin + lgd)


def decision_table(
    y_true,
    y_prob,
    exposure,
    thresholds,
    margin: float,
    lgd: float,
) -> pd.DataFrame:
    """Business outcomes at each candidate threshold.

    For each threshold t, an applicant is approved if y_prob <= t.

    Columns returned, one row per threshold, indexed by 'threshold':
        n_approved      : number of applicants approved
        approval_rate   : n_approved / total applicants
        bad_rate        : mean of y_true among the approved;
                          NaN when nobody is approved
        exposure_total  : total approved exposure
        margin_earned   : margin * exposure of approved applicants who PERFORM
        realised_loss   : lgd * exposure of approved applicants who DEFAULT
                          (uses y_true -- the backtest, what actually happened)
        expected_loss   : lgd * sum(exposure * y_prob) among the approved
                          (uses y_prob -- what the model THOUGHT would happen)
        net             : margin_earned - realised_loss

    The gap between realised_loss and expected_loss is a calibration test in
    money: a well-calibrated model keeps the two close.

    Note that `net` is the business objective and has an interior optimum,
    whereas net per unit of exposure decreases monotonically in the approval
    rate -- maximising the latter would mean lending to almost nobody.

    Args:
        y_true: actual binary labels, 1 = default.
        y_prob: predicted PD.
        exposure: EAD per applicant (in Home Credit: AMT_CREDIT).
        thresholds: the sequence of PD thresholds to evaluate.
        margin: see optimal_threshold.
        lgd: see optimal_threshold.

    Raises:
        ValueError: if y_true, y_prob and exposure differ in length, or if
            y_prob or exposure contain NaN.
    """
    y_true = np.asarray(y_true)
    y_prob = np.asarray(y_prob)
    exposure = np.asarray(exposure)

    n_total = len(y_true)
    if len(y_prob) != n_total or len(exposure) != n_total:
        raise ValueError("y_true, y_prob and exposure must have the same length")

    # Both guards catch silent failures rather than loud ones. A NaN PD is
    # excluded by `y_prob <= t` without warning, so it would be counted as a
    # decline; a NaN exposure turns every money column into NaN.
    if np.isnan(y_prob).any():
        raise ValueError(
            f"y_prob contains {int(np.isnan(y_prob).sum())} NaN; a missing PD would "
            "be silently treated as a decline"
        )
    if np.isnan(exposure).any():
        raise ValueError(
            f"exposure contains {int(np.isnan(exposure).sum())} NaN; every money "
            "column would become NaN"
        )

    # Weighted exposures are computed once and masked per threshold, which is
    # equivalent to masking first and weighting after, but avoids repeating
    # the multiplication for every threshold.
    good_exposure = exposure * (1 - y_true)
    bad_exposure = exposure * y_true
    expected_exposure = exposure * y_prob
    rows = []

    for threshold in thresholds:
        approved = y_prob <= threshold
        n_approved = int(np.count_nonzero(approved))
        approval_rate = n_approved / n_total if n_total else np.nan
        # Guarded explicitly: the mean of an empty array is NaN plus a
        # RuntimeWarning that would clutter the output.
        bad_rate = y_true[approved].mean() if n_approved else np.nan
        exposure_total = exposure[approved].sum()
        margin_earned = margin * good_exposure[approved].sum()
        realised_loss = lgd * bad_exposure[approved].sum()
        expected_loss = lgd * expected_exposure[approved].sum()
        rows.append(
            (
                threshold,
                n_approved,
                approval_rate,
                bad_rate,
                exposure_total,
                margin_earned,
                realised_loss,
                expected_loss,
                margin_earned - realised_loss,
            )
        )

    return pd.DataFrame.from_records(
        rows,
        columns=[
            "threshold",
            "n_approved",
            "approval_rate",
            "bad_rate",
            "exposure_total",
            "margin_earned",
            "realised_loss",
            "expected_loss",
            "net",
        ],
    ).set_index("threshold")


def sensitivity_grid(
    y_true,
    y_prob,
    exposure,
    margins,
    lgds,
) -> pd.DataFrame:
    """Optimal threshold and its outcome across every combination of assumptions.

    For each (margin, lgd) pair, compute PD* via optimal_threshold and then
    evaluate a single decision_table row at that threshold.

    Columns: margin, lgd, pd_star, approval_rate, bad_rate, net.
    One row per combination.

    This is B8's core table. It holds no single recommendation but a map of
    where the recommendation moves.

    Note that `net` at each cell's own optimum is positive by construction:
    the average approved applicant has a PD below PD*, which is exactly the
    break-even PD. This grid therefore cannot show an unprofitable
    portfolio, and absence of a negative cell is not evidence of safety.
    """
    y_true = np.asarray(y_true)
    y_prob = np.asarray(y_prob)
    exposure = np.asarray(exposure)
    rows = []

    for margin in margins:
        for lgd in lgds:
            pd_star = optimal_threshold(margin, lgd)
            result = decision_table(
                y_true,
                y_prob,
                exposure,
                thresholds=[pd_star],
                margin=margin,
                lgd=lgd,
            ).iloc[0]
            rows.append(
                (
                    margin,
                    lgd,
                    pd_star,
                    result["approval_rate"],
                    result["bad_rate"],
                    result["net"],
                )
            )

    return pd.DataFrame.from_records(
        rows,
        columns=["margin", "lgd", "pd_star", "approval_rate", "bad_rate", "net"],
    )