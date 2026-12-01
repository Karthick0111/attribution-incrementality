"""Estimator checks on synthetic data where the true answer is known."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from incrementality import assignment, ratio_did, stratified_att, weeks_needed  # noqa: E402


def synthetic_users(effect: float, n: int = 40_000, seed: int = 0) -> pd.DataFrame:
    """Treatment probability depends on a stratum that also drives the outcome (confounding)."""
    rng = np.random.default_rng(seed)
    stratum = rng.integers(0, 4, n)
    base = np.array([0.01, 0.02, 0.05, 0.10])[stratum]
    treated = rng.random(n) < np.array([0.05, 0.1, 0.3, 0.5])[stratum]
    orders = rng.poisson(base + effect * treated)
    return pd.DataFrame({"stratum": stratum, "treated": treated, "orders": orders})


@pytest.mark.parametrize("effect", [0.0, 0.02])
def test_stratified_att_recovers_true_effect(effect):
    r = stratified_att(synthetic_users(effect), ["stratum"])
    assert r["att_lo"] <= effect <= r["att_hi"]


def test_stratification_removes_confounding_that_fools_naive_diff():
    r = stratified_att(synthetic_users(0.0), ["stratum"])
    # Treated users sit in high-baseline strata, so the naive gap is large and spurious.
    assert r["naive_diff"] > 0.02
    assert abs(r["att"]) < 0.005


def test_ratio_did_recovers_lift():
    days, geos = 56, 10
    daily = pd.DataFrame(np.full((days, geos), 100.0))
    test = np.array([True] * 5 + [False] * 5)
    daily.iloc[28:, :5] *= 1.10            # +10% in test geos after day 28
    daily.iloc[28:, :] *= 1.30             # a shock that hits every geo
    assert ratio_did(daily, test, slice(0, 28), slice(28, 56)) == pytest.approx(0.10)


def test_paired_assignment_puts_one_geo_from_each_pair_in_test():
    sizes = np.array([100, 90, 50, 45, 10, 9])
    rng = np.random.default_rng(1)
    for _ in range(20):
        t = assignment(6, sizes, rng, paired=True)
        order = np.argsort(-sizes)
        assert all(t[order[i]] != t[order[i + 1]] for i in range(0, 6, 2))


def test_weeks_needed_scales_with_square_of_mde_ratio():
    assert weeks_needed(0.20, 4, 0.10) == pytest.approx(16)
