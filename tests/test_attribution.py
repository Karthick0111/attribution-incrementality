"""Unit tests for the attribution rules on hand-built paths with known answers."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from attribution import (  # noqa: E402
    DAY_US, RULE_MODELS, build_journeys, markov_removal_shares, touch_weights,
)


def test_weights_sum_to_one_for_every_model():
    w = touch_weights(["Organic Search", "Direct", "Email", "Direct"], [0, DAY_US, 2 * DAY_US, 3 * DAY_US], 3 * DAY_US)
    for m in RULE_MODELS:
        assert sum(w[m].values()) == pytest.approx(1.0)


def test_rule_models_on_known_path():
    path = ["Organic Search", "Referral", "Email", "Direct"]
    w = touch_weights(path, [0, DAY_US, 2 * DAY_US, 3 * DAY_US], 3 * DAY_US)
    assert w["last_touch"] == {"Direct": 1.0}
    assert w["first_touch"] == {"Organic Search": 1.0}
    assert w["last_non_direct"] == {"Email": 1.0}
    assert w["linear"]["Referral"] == pytest.approx(0.25)
    assert w["position_based"]["Organic Search"] == pytest.approx(0.4)
    assert w["position_based"]["Referral"] == pytest.approx(0.1)


def test_time_decay_half_life():
    # Two touches 7 days apart: the older one gets exactly half the weight of the newer.
    w = touch_weights(["A", "B"], [0, 7 * DAY_US], 7 * DAY_US)["time_decay"]
    assert w["A"] / w["B"] == pytest.approx(0.5)


def test_all_self_referral_falls_back_to_direct():
    w = touch_weights([], [], 0)
    assert all(w[m] == {"Direct": 1.0} for m in RULE_MODELS)


def test_journeys_split_after_each_order_and_drop_self_referral():
    s = pd.DataFrame({
        "user_pseudo_id": ["u"] * 4,
        "ga_session_id": [1, 2, 3, 4],
        "start_ts": [1, 2, 3, 4],
        "channel": ["Organic Search", "Self-referral", "Direct", "(not recorded)"],
        "orders": [0, 1, 0, 0],
        "revenue_usd": [0.0, 50.0, 0.0, 0.0],
    })
    j = build_journeys(s)
    assert j["journey_id"].nunique() == 2              # order closes the first journey
    assert j.loc[j.ga_session_id == 2, "touch"].isna().all()
    assert j.loc[j.ga_session_id == 4, "touch"].item() == "Direct"


def test_markov_single_channel_gets_all_credit():
    paths = pd.DataFrame({"path": ["A", "A>B", "B"], "converted": [1, 1, 0], "n": [10, 5, 20]})
    shares = markov_removal_shares(paths, ["A", "B"])
    assert shares.sum() == pytest.approx(1.0)
    # Every conversion passes through A, so A's removal effect is 1 and A dominates.
    assert shares[0] > shares[1]


def test_markov_symmetric_channels_split_evenly():
    paths = pd.DataFrame({"path": ["A", "B"], "converted": [1, 1], "n": [10, 10]})
    assert np.allclose(markov_removal_shares(paths, ["A", "B"]), [0.5, 0.5])
