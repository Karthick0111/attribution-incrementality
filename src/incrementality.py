"""How much of Paid Search's attributed conversion is incremental?

Three analyses on outputs/01_sessions.parquet, each answering a different part:

A. switch_off   Paid Search was switched off on 22 Jan 2021 (natural experiment).
                Did orders fall, and did paid clicks move to organic?
B. matched      Users who clicked a paid ad vs similar users who did not
                (exact stratification on country, device and first-seen week).
C. geo_design   A state-level geo holdout test for the US: placebo-based power
                analysis of what lift a test of a given length could detect.

Data window used: 1 Nov 2020 - 25 Jan 2021. From 26 Jan purchases fall to
near zero while sessions stay normal, an artifact at the end of Google's
sample export, so those days are excluded from every outcome.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from attribution import build_journeys  # noqa: E402

SWITCH_OFF = pd.Timestamp("2021-01-22")
LAST_CLEAN_DAY = pd.Timestamp("2021-01-25")
PRE_START = pd.Timestamp("2021-01-04")  # after the Christmas/New Year holiday weeks
PLACEHOLDER_REGIONS = {"(not set)", "<Other>", "(data deleted)", ""}
Z_ALPHA, Z_POWER = 1.959964, 0.841621  # two-sided 5% test, 80% power


def load() -> pd.DataFrame:
    s = pd.read_parquet(ROOT / "outputs" / "01_sessions.parquet")
    s["orders"] = s["orders"].astype(int)
    return s


def paid_attributed_orders(s: pd.DataFrame) -> pd.DataFrame:
    """Orders credited to Paid Search by last non-direct click, by order date and user."""
    j = build_journeys(s)
    conv = j[j["j_orders"] > 0]
    rows = []
    for jid, g in conv.groupby("journey_id", sort=False):
        touches = [t for t in g["touch"].dropna() if t != "Direct"]
        if touches and touches[-1] == "Paid Search":
            last = g.iloc[-1]
            rows.append((last["user_pseudo_id"], last["session_date"], int(last["j_orders"])))
    return pd.DataFrame(rows, columns=["user_pseudo_id", "date", "orders"])


# --------------------------------------------------------------------------- A
def switch_off(s: pd.DataFrame, paid_attr: pd.DataFrame) -> dict:
    day = s.groupby("session_date").agg(
        sessions=("orders", "size"), orders=("orders", "sum"),
        paid=("channel", lambda c: int((c == "Paid Search").sum())),
        organic=("channel", lambda c: int((c == "Organic Search").sum())),
    )
    pre = day.loc[PRE_START:SWITCH_OFF - pd.Timedelta(days=1)]
    post = day.loc[SWITCH_OFF:LAST_CLEAN_DAY]

    def diff_ci(col: str) -> tuple[float, float, float]:
        d = post[col].mean() - pre[col].mean()
        se = np.sqrt(post[col].var(ddof=1) / len(post) + pre[col].var(ddof=1) / len(pre))
        return d, d - Z_ALPHA * se, d + Z_ALPHA * se

    attr_pre = paid_attr[(paid_attr.date >= PRE_START) & (paid_attr.date < SWITCH_OFF)]["orders"].sum()
    attr_per_day = attr_pre / len(pre)
    d_orders = diff_ci("orders")
    return dict(
        pre_days=len(pre), post_days=len(post),
        pre_orders_per_day=pre["orders"].mean(), post_orders_per_day=post["orders"].mean(),
        orders_change_per_day=d_orders[0], orders_change_lo=d_orders[1], orders_change_hi=d_orders[2],
        pre_paid_sessions_per_day=pre["paid"].mean(), post_paid_sessions_per_day=post["paid"].mean(),
        organic_change_per_day=diff_ci("organic")[0],
        paid_change_per_day=diff_ci("paid")[0],
        paid_attributed_orders_per_day=attr_per_day,
        expected_loss_if_fully_incremental=-attr_per_day,
        ci_halfwidth_over_expected_loss=(d_orders[2] - d_orders[1]) / 2 / max(attr_per_day, 1e-9),
    )


# --------------------------------------------------------------------------- B
def user_table(s: pd.DataFrame) -> pd.DataFrame:
    s = s[s["session_date"] <= LAST_CLEAN_DAY].sort_values(["user_pseudo_id", "start_ts"])
    first = s.groupby("user_pseudo_id").first()
    top = s["country"].value_counts().head(6).index
    u = pd.DataFrame({
        "treated": s.groupby("user_pseudo_id")["channel"].agg(lambda c: (c == "Paid Search").any()),
        "orders": s.groupby("user_pseudo_id")["orders"].sum(),
        "country_group": first["country"].where(first["country"].isin(top), "Other"),
        "device": first["device"],
        "first_week": first["session_date"].dt.to_period("W").astype(str),
        "first_date": first["session_date"],
    })
    # Paid Search was available only before the switch-off.
    return u[u["first_date"] < SWITCH_OFF]


def stratified_att(u: pd.DataFrame, strata: list[str], outcome: str = "orders") -> dict:
    """Average treatment effect on the treated by exact stratification, with analytic SE."""
    g = u.groupby(strata + ["treated"])[outcome].agg(["mean", "var", "size"]).unstack("treated")
    g = g.dropna(subset=[("size", True), ("size", False)])
    g = g[(g[("size", True)] >= 2) & (g[("size", False)] >= 2)]
    n_t = g[("size", True)]
    w = n_t / n_t.sum()
    diff = g[("mean", True)] - g[("mean", False)]
    var = g[("var", True)] / n_t + g[("var", False)] / g[("size", False)]
    att = float((w * diff).sum())
    se = float(np.sqrt((w ** 2 * var).sum()))
    covered = int(n_t.sum())
    return dict(att=att, att_lo=att - Z_ALPHA * se, att_hi=att + Z_ALPHA * se, se=se,
                treated_matched=covered, treated_total=int(u["treated"].sum()),
                naive_diff=float(u.loc[u.treated, outcome].mean() - u.loc[~u.treated, outcome].mean()))


def matched(s: pd.DataFrame, paid_attr: pd.DataFrame) -> dict:
    u = user_table(s)
    r = stratified_att(u, ["country_group", "device", "first_week"])
    attributed = int(paid_attr[paid_attr.user_pseudo_id.isin(u.index[u.treated]) &
                               (paid_attr.date <= LAST_CLEAN_DAY)]["orders"].sum())
    n = r["treated_matched"]
    r.update(
        incremental_orders=r["att"] * n, incremental_lo=r["att_lo"] * n, incremental_hi=r["att_hi"] * n,
        attributed_orders=attributed,
        treated_orders_per_user=float(u.loc[u.treated, "orders"].mean()),
        control_orders_per_user=float(u.loc[~u.treated, "orders"].mean()),
    )
    r["incremental_share_of_attributed"] = r["incremental_orders"] / attributed
    r["incremental_share_lo"] = r["incremental_lo"] / attributed
    r["incremental_share_hi"] = r["incremental_hi"] / attributed
    return r


# --------------------------------------------------------------------------- C
def state_daily(s: pd.DataFrame) -> pd.DataFrame:
    us = s[(s["country"] == "United States") & ~s["region"].isin(PLACEHOLDER_REGIONS)]
    us = us[us["session_date"] < SWITCH_OFF]  # the switch-off is national: keep placebo windows before it
    return us.pivot_table(index="session_date", columns="region", values="orders", aggfunc="sum", fill_value=0)


def ratio_did(daily: pd.DataFrame, test: np.ndarray, pre: slice, post: slice) -> float:
    """Lift in test geos vs control geos: (T_post/T_pre) / (C_post/C_pre) - 1."""
    t_pre, t_post = daily.iloc[pre, test].to_numpy().sum(), daily.iloc[post, test].to_numpy().sum()
    c_pre, c_post = daily.iloc[pre, ~test].to_numpy().sum(), daily.iloc[post, ~test].to_numpy().sum()
    if min(t_pre, c_pre, c_post) == 0:
        return np.nan
    return (t_post / t_pre) / (c_post / c_pre) - 1


def assignment(n_geos: int, sizes: np.ndarray, rng: np.random.Generator, paired: bool) -> np.ndarray:
    """50/50 split of geos; paired=True randomises within pairs of similar-sized geos."""
    test = np.zeros(n_geos, dtype=bool)
    if not paired:
        test[rng.choice(n_geos, n_geos // 2, replace=False)] = True
        return test
    order = np.argsort(-sizes)
    for i in range(0, n_geos - 1, 2):
        test[order[i + rng.integers(2)]] = True
    return test


def geo_power(daily: pd.DataFrame, weeks: list[int], pre_weeks: int, n_sims: int, seed: int) -> pd.DataFrame:
    """Placebo-based minimum detectable effect for a US state geo holdout."""
    rng = np.random.default_rng(seed)
    sizes = daily.sum().to_numpy()
    n_days, n_geos = daily.shape
    rows = []
    for paired in (False, True):
        for L in weeks:
            span = (pre_weeks + L) * 7
            if span > n_days:
                continue
            est = []
            for _ in range(n_sims):
                start = rng.integers(0, n_days - span + 1)
                pre = slice(start, start + pre_weeks * 7)
                post = slice(start + pre_weeks * 7, start + span)
                est.append(ratio_did(daily, assignment(n_geos, sizes, rng, paired), pre, post))
            est = np.array(est)
            est = est[np.isfinite(est)]
            sd = est.std(ddof=1)
            rows.append(dict(design="matched pairs" if paired else "random 50/50", test_weeks=L,
                             pre_weeks=pre_weeks, placebo_sd=sd,
                             false_positive_rate=float(np.mean(np.abs(est) > Z_ALPHA * sd)),
                             mde=(Z_ALPHA + Z_POWER) * sd))
    return pd.DataFrame(rows)


def weeks_needed(mde_at: float, weeks_at: int, target: float) -> float:
    """Test length needed for MDE to fall to target, assuming SD shrinks with sqrt(weeks)."""
    return weeks_at * (mde_at / target) ** 2


# --------------------------------------------------------------------------- run
def main() -> None:
    s = load()
    paid_attr = paid_attributed_orders(s)
    out = ROOT / "outputs"

    daily_all = s.groupby("session_date").agg(
        sessions=("orders", "size"), orders=("orders", "sum"),
        paid_search_sessions=("channel", lambda c: int((c == "Paid Search").sum())),
        organic_search_sessions=("channel", lambda c: int((c == "Organic Search").sum())),
    )
    daily_all.to_csv(out / "incr_A_daily.csv")  # small series for the notebook's charts

    a = switch_off(s, paid_attr)
    pd.Series(a).to_csv(out / "incr_A_switch_off.csv", header=["value"])
    print("A. switch-off\n", pd.Series(a).round(3).to_string(), "\n")

    b = matched(s, paid_attr)
    pd.Series(b).to_csv(out / "incr_B_matched.csv", header=["value"])
    print("B. matched users\n", pd.Series(b).round(4).to_string(), "\n")

    daily = state_daily(s)
    power = geo_power(daily, weeks=[1, 2, 3, 4, 6], pre_weeks=4, n_sims=2000, seed=11)
    share = float(paid_attr[paid_attr.date <= LAST_CLEAN_DAY]["orders"].sum()
                  / s.loc[s.session_date <= LAST_CLEAN_DAY, "orders"].sum())
    best = power[(power.design == "matched pairs") & (power.test_weeks == 4)].iloc[0]
    power["paid_attributed_share"] = share
    power["weeks_to_detect_paid_share"] = power.apply(
        lambda r: weeks_needed(r.mde, r.test_weeks, share), axis=1)
    power.to_csv(out / "incr_C_geo_power.csv", index=False)
    print(f"C. geo design: {daily.shape[1]} US states, {daily.shape[0]} days; "
          f"paid attributed share of orders = {share:.3%}")
    print(power.round(3).to_string())
    print(f"\n4-week matched-pair MDE {best.mde:.1%} -> weeks to detect {share:.2%}: "
          f"{weeks_needed(best.mde, 4, share):,.0f}")


if __name__ == "__main__":
    main()
