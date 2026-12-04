# Assumptions register

Every number in this repository is labelled `observed`, `estimated` or
`simulated`. This file records the ones that are not observed: what they are,
where they came from, what they affect, and what would make them wrong.

| # | Parameter | Value | Range tested | Label | Used in |
|---|---|---|---|---|---|
| A1 | LGD, retail unsecured | 0.75 | 0.60 – 0.90 | `estimated` | B8 |
| A2 | Margin per performing loan | 0.05 | 0.03 – 0.08 | `estimated` | B8 |
| A3 | EAD proxy | `AMT_CREDIT` | — | `observed` | B8 |

---

## A1 — Loss given default, 0.75

**Basis.** Home Credit is consumer and point-of-sale lending, largely
unsecured. Without collateral, recovery depends on collections alone, so loss
given default is high. 0.75 is a structural midpoint for that exposure class.

**Why there is no figure to look up.** Under the Basel framework, banks using
the IRB approach must estimate LGD themselves for retail exposures: CRE36.16
requires own estimates of PD, LGD and EAD for each retail pool, and the
supervisory LGD values of the foundation approach are available only for
corporate, sovereign and bank exposures. There is no prescribed retail LGD.
Every retail credit modeller is in this position.

**Confidence: medium.** This rests on the structural argument above, not on a
published recovery study. To raise it, cite a consumer lender's annual report
or a supervisory publication and relabel as `observed (source: …)`.

**What would make it wrong.** A secured or partly secured book; a jurisdiction
with faster or slower collections; a portfolio where defaults cluster in
larger loans.

## A2 — Margin per performing loan, 0.05

**Basis.** Net interest margin per loan after funding cost and operating cost.

**Confidence: low.** Highly dependent on product and market. Treat as a dial,
not a fact.

**What would make it wrong.** A different product mix, a different funding
environment, or fee income not captured in a simple spread.

## A3 — EAD proxy

`AMT_CREDIT` is used directly as exposure at default. This assumes full
drawdown and no amortisation before default. For an instalment loan the true
EAD at the time of default is lower, so losses here are overstated. The
dataset carries no balance-at-default field.

---

## What these assumptions drive

Only the **ratio** of A2 to A1 sets the optimal threshold:

    PD* = margin / (margin + LGD)

Exposure cancels, so loan size does not enter. Elasticity of `PD*` is
`+L/(m+L)` with respect to margin and `-L/(m+L)` with respect to LGD — equal in
magnitude, so neither assumption deserves more scrutiny than the other.

At the base case `PD*` = 0.0625.

## Review triggers

- A1 or A2 move outside their tested range
- The book becomes secured, or the product mix changes materially
- A published recovery figure becomes available for this exposure class
- B4 adds bureau data, changing the PD distribution and therefore the
  approval rate implied by any given threshold

## Change log

| Date | Change |
|---|---|
| 2026-12-03 | Register created; A1, A2, A3 set for B8 |