"""Write notebooks/attribution_incrementality.ipynb from the cells below.

The notebook reads only the committed CSVs in outputs/, so it runs without
BigQuery access. Build, execute and publish:

    uv run python notebooks/build_notebook.py
    uv run jupyter nbconvert --to notebook --execute --inplace notebooks/attribution_incrementality.ipynb
    uv run jupyter nbconvert --to html --no-input notebooks/attribution_incrementality.ipynb --output-dir docs --output index
"""

from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

cells = [
    md("""# Attribution and incrementality: Google Merchandise Store

**Paid Search is credited with 70 orders. At most about 7 of them look incremental.**
And for this store, changing the attribution model moves a channel's credit by at most
5.6 points, while fixing one GA4 setting (self-referral) moves it by 14.2.

Data: `bigquery-public-data.ga4_obfuscated_sample_ecommerce`, Google's obfuscated GA4 sample
for the Google Merchandise Store, 1 Nov 2020 – 31 Jan 2021. That is 360,129 sessions and 4,903
reconciled orders ($339,515).

Code and method: [github.com/Karthick0111/attribution-incrementality](https://github.com/Karthick0111/attribution-incrementality).
Order reconciliation and the self-referral finding come from the companion project,
[ga4-ecommerce-funnel](https://github.com/Karthick0111/ga4-ecommerce-funnel)."""),
    code("""import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.ticker import PercentFormatter

OUT = "../outputs/"
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
BLUE, ORANGE = "#2a78d6", "#eb6834"          # categorical slots 1 and 2 (validated pair)
plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "font.size": 11, "axes.titlesize": 13, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "legend.frameon": False, "figure.dpi": 110,
})"""),
    md("""## 1. Attribution: the model matters less than the measurement setup

Seven models were run over the same 4,903 orders: last touch, last non-direct click, first
touch, linear, time decay (7-day half-life), position-based (40/20/40), and a data-driven
Markov chain (removal effect).

Each bar below spans a channel's lowest to highest share of orders across the seven models.

- **Blue:** the store's self-referral excluded as a touchpoint (corrected).
- **Orange:** self-referral left in, as GA4 was configured.

The blue spans are short. The gaps between blue and orange are wide."""),
    code("""a = pd.read_csv(OUT + "attribution_credit.csv")
order = ["Organic Search", "Obfuscated in sample", "Self-referral", "Direct", "Referral", "Paid Search"]
rng = (a[a.channel.isin(order)].groupby(["touchpoints", "channel"])["share"]
       .agg(["min", "max"]).mul(100).reset_index())

fig, ax = plt.subplots(figsize=(9, 4.6))
for variant, colour, dy, label in [("self_referral_excluded", BLUE, -0.14, "Self-referral excluded (corrected)"),
                                   ("as_configured", ORANGE, 0.14, "As GA4 was configured")]:
    r = rng[rng.touchpoints == variant].set_index("channel").reindex(order).dropna()
    y = [order.index(c) + dy for c in r.index]
    ax.hlines(y, r["min"], r["max"], color=colour, linewidth=7, capstyle="round", label=label)
ax.set_yticks(range(len(order)), order)
ax.invert_yaxis()
ax.xaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_xlabel("Share of orders, range across 7 attribution models")
ax.set_title("Model choice moves credit a little; the GA4 setting moves it a lot")
ax.legend(loc="lower right")
d = rng.set_index(["touchpoints", "channel"])
ax.annotate("Direct: 17–23% across models", (d.loc[("self_referral_excluded", "Direct"), "max"], 3 - 0.14),
            xytext=(8, 0), textcoords="offset points", va="center", color=INK2, fontsize=10)
ax.annotate("3–11% as configured", (d.loc[("as_configured", "Direct"), "max"], 3 + 0.14),
            xytext=(8, 0), textcoords="offset points", va="center", color=INK2, fontsize=10)
ax.grid(axis="y", visible=False)
plt.tight_layout(); plt.show()"""),
    md("""**Why the models agree:** only 23% of converting journeys touch more than one channel.
The other 77% are single-channel, and every model credits them identically.

Share of orders by model, with self-referral excluded and a 95% bootstrap interval:"""),
    code("""x = a[(a.touchpoints == "self_referral_excluded") & a.channel.isin(order)].copy()
x["cell"] = x.apply(lambda r: f"{100*r.share:.1f}  [{100*r.share_lo:.1f}, {100*r.share_hi:.1f}]", axis=1)
cols = ["last_touch", "last_non_direct", "first_touch", "linear", "time_decay", "position_based", "markov"]
x.pivot(index="channel", columns="model", values="cell").reindex([c for c in order if c != "Self-referral"])[cols]"""),
    md("""## 2. Incrementality: how much of Paid Search's credit would have happened anyway?

Attribution says which channel was present before a purchase, not which one caused it.
Three independent angles test Paid Search, which is the bought channel.

### A. Paid Search was switched off on 22 January 2021

From 26 January, purchases in Google's export fall to near zero while sessions stay
normal. That is an artifact of the sample (shaded below), so only four clean days follow
the switch-off."""),
    code("""d = pd.read_csv(OUT + "incr_A_daily.csv", parse_dates=["session_date"]).set_index("session_date").loc["2021-01-01":]
fig, axes = plt.subplots(3, 1, figsize=(9, 7.2), sharex=True)
panels = [("paid_search_sessions", "Paid Search sessions per day"),
          ("organic_search_sessions", "Organic Search sessions per day"),
          ("orders", "Orders per day")]
for ax, (col, title) in zip(axes, panels):
    ax.plot(d.index, d[col], color=BLUE, linewidth=2)
    ax.set_title(title, fontsize=12)
    ax.axvline(pd.Timestamp("2021-01-22"), color=INK2, linewidth=1, linestyle="--")
    ax.axvspan(pd.Timestamp("2021-01-25 12:00"), d.index.max() + pd.Timedelta(hours=12), color=GRID, alpha=0.6, linewidth=0)
    ax.set_ylim(bottom=0)
axes[0].annotate("Paid Search\\nswitched off, 22 Jan", (pd.Timestamp("2021-01-22"), d.paid_search_sessions.max() * 0.7),
                 xytext=(8, 0), textcoords="offset points", ha="left", va="center", color=INK2, fontsize=10)
axes[2].annotate("Export artifact:\\norders missing", (pd.Timestamp("2021-01-28"), d.orders.max() * 0.9),
                 ha="center", va="top", color=INK2, fontsize=10)
axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
plt.tight_layout(); plt.show()"""),
    code("""A = pd.read_csv(OUT + "incr_A_switch_off.csv", index_col=0)["value"]
pd.DataFrame({
    "Before (4–21 Jan)": [A.pre_paid_sessions_per_day, A.pre_orders_per_day],
    "After (22–25 Jan)": [A.post_paid_sessions_per_day, A.post_orders_per_day],
}, index=["Paid Search sessions / day", "Orders / day"]).round(1)"""),
    md("""- **Orders did not fall.** The change was +22 per day, with a 95% interval of −4 to +49.
- **The expected loss was tiny.** If every Paid-Search-attributed order were incremental, the
  switch-off should have cost about **0.56 orders a day**.
- **The test can't separate 0% from 100%.** The interval is about 48 times wider than that
  expected loss.
- **Organic Search rose the same day.** It gained 476 sessions a day against 86 paid sessions
  lost. That is consistent with paid clicks moving to organic, but the rise is too large to
  be substitution alone.

### B. Matched users: clickers vs comparable non-clickers

- **Groups:** 7,608 users with a Paid Search session, each compared against users of the same
  country, device and first-seen week who never clicked a paid ad.
- **What the effect is measured against:** the 70 orders last non-direct click gives these
  users."""),
    code("""B = pd.read_csv(OUT + "incr_B_matched.csv", index_col=0)["value"]
fig, ax = plt.subplots(figsize=(9, 2.4))
ax.hlines(0, B.incremental_lo, B.incremental_hi, color=BLUE, linewidth=3, capstyle="round")
ax.plot(B.incremental_orders, 0, "o", color=BLUE, markersize=9, markeredgecolor=SURFACE, markeredgewidth=2)
ax.axvline(B.attributed_orders, color=ORANGE, linewidth=2)
ax.axvline(0, color=INK2, linewidth=1)
ax.annotate(f"Incremental orders: {B.incremental_orders:.0f}\\n95% CI {B.incremental_lo:.0f} to +{B.incremental_hi:.0f}",
            (B.incremental_orders, 0), xytext=(0, 14), textcoords="offset points", ha="center", va="bottom", fontsize=10)
ax.annotate(f"Attributed by last\\nnon-direct click: {B.attributed_orders:.0f}", (B.attributed_orders, 0),
            xytext=(-8, 0), textcoords="offset points", ha="right", va="center", color=INK2, fontsize=10)
ax.set_yticks([]); ax.set_ylim(-0.6, 1)
ax.set_xlabel("Orders from users who clicked a Paid Search ad")
ax.set_title("Paid clickers bought no more than comparable non-clickers")
ax.grid(axis="y", visible=False)
plt.tight_layout(); plt.show()"""),
    md("""The 95% interval puts the incremental share of attributed Paid Search orders at
**−68% to +10%**: at most about 7 of the 70.

This is observational. Matching cannot remove search intent, which can bias the estimate
either way. It rules out large positive effects; it does not prove zero.

### C. What a proper test would need: a US state geo holdout

- **Design:** randomise 51 US states (states plus DC) into test and control and turn Paid
  Search off in test.
- **Power analysis:** 2,000 placebo tests on real daily state orders before the switch-off,
  with no effect present. The false-positive rate is 4–5%, so the tests are calibrated.
- **Result:** the chart shows the smallest lift each test length could detect (80% power,
  5% significance)."""),
    code("""C = pd.read_csv(OUT + "incr_C_geo_power.csv")
fig, ax = plt.subplots(figsize=(9, 4.2))
for design, colour in [("random 50/50", BLUE), ("matched pairs", ORANGE)]:
    r = C[C.design == design]
    ax.plot(r.test_weeks, 100 * r.mde, "-o", color=colour, linewidth=2, markersize=8,
            markeredgecolor=SURFACE, markeredgewidth=2, label=design.capitalize())
    ax.annotate(f"{100*r.mde.iloc[-1]:.0f}%", (r.test_weeks.iloc[-1], 100 * r.mde.iloc[-1]),
                xytext=(8, 0), textcoords="offset points", va="center", color=INK2, fontsize=10)
share = 100 * C.paid_attributed_share.iloc[0]
ax.axhline(share, color=INK2, linewidth=1.2, linestyle="--")
ax.annotate(f"Paid Search's entire attributed share: {share:.1f}%", (1, share), xytext=(0, 6),
            textcoords="offset points", color=INK2, fontsize=10)
ax.set_ylim(0, 75); ax.set_xlim(0.7, 6.6)
ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_xlabel("Test length (weeks), after a 4-week pre-period")
ax.set_ylabel("Minimum detectable lift")
ax.set_title("A geo test can't see an effect this small")
ax.legend(loc="upper right")
plt.tight_layout(); plt.show()"""),
    md("""- **What a 4-week matched-pair test can detect:** a 33% lift in orders.
- **What Paid Search would have to show:** its entire attributed share, 1.4%. Detecting that
  would take roughly 2,000 weeks, assuming noise shrinks with the square root of test length.
- **The better test:** a user-level holdout run by the ad platform (a conversion lift study).
- **The practical decision:** cap Paid Search spend until such a test shows lift.

## Limitations

- 31–35% of orders sit in "Obfuscated in sample", because Google replaced those source values.
- Paid Search campaign names are obfuscated, so brand and non-brand search can't be separated.
- None of the incrementality analyses is a randomised experiment:
  - A has 4 clean days.
  - B can't control for search intent, and it counts matched users' orders across the
    whole window.
  - C is a design and power calculation, not a test that was run.
- Journeys only see the 92-day export window, so first-touch credit is truncated for users
  acquired before November."""),
]

nb = nbf.v4.new_notebook(cells=cells, metadata={
    # nbconvert uses this as the HTML <title> (browser tab and link previews).
    "title": "Attribution and Incrementality: Google Merchandise Store",
    "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
    "language_info": {"name": "python"},
})
nbf.write(nb, HERE / "attribution_incrementality.ipynb")
print("wrote", HERE / "attribution_incrementality.ipynb")
