"""Multi-touch attribution over GA4 conversion paths.

Input: outputs/01_sessions.parquet (one row per session, from sql/01_sessions.sql).

Journeys
    Sessions are ordered per user. A journey runs from the session after the
    user's previous order up to and including the session with the next order.
    Sessions after a user's last order (or all sessions of non-buyers) form a
    non-converting journey, which only the Markov model uses.

Touchpoint rules (stated, not hidden)
    * 'Self-referral' sessions are dropped: P1 showed they are the store
      referring to itself, not a marketing touch.
    * '(not recorded)' sessions are treated as 'Direct', which is how GA4
      labels a session with no source.
    * A converting journey left with no touchpoint after the drop is credited
      to 'Direct', GA4's fallback.

Models (credit per order; revenue credit uses the same weights)
    last_touch, last_non_direct, first_touch, linear,
    time_decay (7-day half-life, GA4's documented setting),
    position_based (40% first / 40% last / 20% spread over the middle),
    markov (first-order Markov chain removal effect, data-driven).

Uncertainty
    Poisson bootstrap over journeys (B resamples) for every model, reporting
    the 2.5th-97.5th percentile of each channel's share of orders.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DAY_US = 24 * 3600 * 1_000_000
HALF_LIFE_DAYS = 7.0
RULE_MODELS = ["last_touch", "last_non_direct", "first_touch", "linear", "time_decay", "position_based"]


# --------------------------------------------------------------------------- journeys
def build_journeys(sessions: pd.DataFrame, keep_self_referral: bool = False) -> pd.DataFrame:
    """Return one row per session with journey_id, touch channel and journey outcome.

    keep_self_referral=True reproduces GA4 as the store had it configured, with
    the store's own domain counted as a 'Self-referral' touchpoint.
    """
    s = sessions.sort_values(["user_pseudo_id", "start_ts"]).copy()
    s["orders"] = s["orders"].astype(int)
    prior_orders = s.groupby("user_pseudo_id")["orders"].cumsum() - s["orders"]
    s["journey_id"] = s["user_pseudo_id"].astype(str) + "#" + prior_orders.astype(str)
    s["touch"] = s["channel"].replace({"(not recorded)": "Direct"})
    if not keep_self_referral:
        s.loc[s["channel"] == "Self-referral", "touch"] = None
    outcome = s.groupby("journey_id").agg(j_orders=("orders", "sum"), j_revenue=("revenue_usd", "sum"),
                                          conv_ts=("start_ts", "max"))
    s = s.join(outcome, on="journey_id")
    return s


def touch_weights(path: list[str], ts: list[int], conv_ts: int) -> dict[str, dict[str, float]]:
    """Per-model credit weights (summing to 1) for one converting path."""
    n = len(path)
    out: dict[str, dict[str, float]] = {m: {} for m in RULE_MODELS}

    def add(model: str, ch: str, w: float) -> None:
        out[model][ch] = out[model].get(ch, 0.0) + w

    if n == 0:  # every touch was self-referral: GA4 falls back to Direct
        for m in RULE_MODELS:
            add(m, "Direct", 1.0)
        return out

    add("last_touch", path[-1], 1.0)
    add("first_touch", path[0], 1.0)
    non_direct = [c for c in path if c != "Direct"]
    add("last_non_direct", non_direct[-1] if non_direct else "Direct", 1.0)
    for c in path:
        add("linear", c, 1.0 / n)

    ages = np.array([(conv_ts - t) / DAY_US for t in ts], dtype=float)
    decay = np.power(0.5, ages / HALF_LIFE_DAYS)
    decay /= decay.sum()
    for c, w in zip(path, decay):
        add("time_decay", c, float(w))

    if n == 1:
        add("position_based", path[0], 1.0)
    elif n == 2:
        add("position_based", path[0], 0.5)
        add("position_based", path[1], 0.5)
    else:
        add("position_based", path[0], 0.4)
        add("position_based", path[-1], 0.4)
        for c in path[1:-1]:
            add("position_based", c, 0.2 / (n - 2))
    return out


def rule_credit_matrix(s: pd.DataFrame) -> tuple[dict[str, np.ndarray], np.ndarray, np.ndarray, list[str]]:
    """Credit weights per converting journey: {model: journeys x channels}, plus orders and revenue."""
    conv = s[s["j_orders"] > 0]
    channels = sorted(c for c in s["touch"].dropna().unique())
    if "Direct" not in channels:
        channels.append("Direct")
    idx = {c: i for i, c in enumerate(channels)}
    groups = conv.groupby("journey_id", sort=False)
    mats = {m: np.zeros((groups.ngroups, len(channels))) for m in RULE_MODELS}
    orders = np.zeros(groups.ngroups)
    revenue = np.zeros(groups.ngroups)
    for j, (_, g) in enumerate(groups):
        t = g[g["touch"].notna()]
        w = touch_weights(t["touch"].tolist(), t["start_ts"].tolist(), int(g["conv_ts"].iloc[0]))
        for m in RULE_MODELS:
            for ch, val in w[m].items():
                mats[m][j, idx[ch]] = val
        orders[j] = g["j_orders"].iloc[0]
        revenue[j] = g["j_revenue"].iloc[0]
    return mats, orders, revenue, channels


# --------------------------------------------------------------------------- markov
def path_table(s: pd.DataFrame) -> pd.DataFrame:
    """Unique touch paths with how many journeys took them and how many converted."""
    t = s[s["touch"].notna()]
    paths = t.groupby("journey_id")["touch"].agg(lambda x: ">".join(x))
    j = s.groupby("journey_id").agg(converted=("j_orders", lambda x: int(x.iloc[0] > 0)))
    j = j.join(paths.rename("path"))
    j["path"] = j["path"].fillna("Direct")  # journeys made only of self-referral sessions
    return j.groupby(["path", "converted"]).size().rename("n").reset_index()


def markov_removal_shares(paths: pd.DataFrame, channels: list[str], counts: np.ndarray | None = None) -> np.ndarray:
    """Share of conversions credited to each channel by first-order Markov removal effect."""
    states = ["(start)"] + channels
    k = len(states)
    si = {c: i for i, c in enumerate(states)}
    trans = np.zeros((k, k))
    conv = np.zeros(k)
    null = np.zeros(k)
    n = paths["n"].to_numpy() if counts is None else counts
    for (path, converted), w in zip(paths[["path", "converted"]].itertuples(index=False), n):
        if w == 0:
            continue
        seq = [si["(start)"]] + [si[c] for c in path.split(">")]
        for a, b in zip(seq[:-1], seq[1:]):
            trans[a, b] += w
        (conv if converted else null)[seq[-1]] += w
    totals = trans.sum(1) + conv + null
    totals[totals == 0] = 1
    Q = trans / totals[:, None]
    R = conv / totals

    def p_convert(Qm: np.ndarray) -> float:
        return float(np.linalg.solve(np.eye(k) - Qm, R)[0])

    base = p_convert(Q)
    effects = []
    for c in channels:
        Qr = Q.copy()
        Qr[:, si[c]] = 0.0  # traffic into the removed channel drops to null
        effects.append(max(0.0, 1 - p_convert(Qr) / base))
    effects = np.array(effects)
    return effects / effects.sum()


# --------------------------------------------------------------------------- run
def summarise(sessions: pd.DataFrame, n_boot: int, seed: int, keep_self_referral: bool = False) -> pd.DataFrame:
    s = build_journeys(sessions, keep_self_referral)
    mats, orders, revenue, channels = rule_credit_matrix(s)
    rng = np.random.default_rng(seed)
    rows = []

    for m in RULE_MODELS:
        credit_orders = mats[m].T @ orders
        credit_rev = mats[m].T @ revenue
        boot = np.empty((n_boot, len(channels)))
        for b in range(n_boot):
            w = rng.poisson(1.0, size=len(orders)) * orders
            c = mats[m].T @ w
            boot[b] = c / c.sum()
        for i, ch in enumerate(channels):
            rows.append(dict(model=m, channel=ch, orders=credit_orders[i], revenue_usd=credit_rev[i],
                             share=credit_orders[i] / orders.sum(),
                             share_lo=np.percentile(boot[:, i], 2.5), share_hi=np.percentile(boot[:, i], 97.5)))

    paths = path_table(s)
    shares = markov_removal_shares(paths, channels)
    boot = np.array([markov_removal_shares(paths, channels, rng.poisson(paths["n"].to_numpy()))
                     for _ in range(n_boot)])
    for i, ch in enumerate(channels):
        rows.append(dict(model="markov", channel=ch, orders=shares[i] * orders.sum(),
                         revenue_usd=shares[i] * revenue.sum(), share=shares[i],
                         share_lo=np.percentile(boot[:, i], 2.5), share_hi=np.percentile(boot[:, i], 97.5)))
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--boot", type=int, default=500)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    sessions = pd.read_parquet(ROOT / "outputs" / "01_sessions.parquet")
    frames = []
    for keep, label in [(False, "self_referral_excluded"), (True, "as_configured")]:
        out = summarise(sessions, args.boot, args.seed, keep_self_referral=keep)
        out.insert(0, "touchpoints", label)
        frames.append(out)
        wide = out.pivot(index="channel", columns="model", values="share")[RULE_MODELS + ["markov"]]
        print(f"\n== {label} (share of orders, %) ==")
        print((wide * 100).round(1).sort_values("last_touch", ascending=False).to_string())
    pd.concat(frames).to_csv(ROOT / "outputs" / "attribution_credit.csv", index=False)


if __name__ == "__main__":
    main()
