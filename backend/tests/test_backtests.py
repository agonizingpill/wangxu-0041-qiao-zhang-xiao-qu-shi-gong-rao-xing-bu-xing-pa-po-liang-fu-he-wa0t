"""Unit checks for the pure backtest verdict logic (no database needed)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from domain.backtests import evaluate, leg_signature  # noqa: E402


def leg(first, last, distance, grade_bp, rise, censored):
    return {
        "first_junction": first, "last_junction": last,
        "signature": leg_signature(first, last),
        "distance_m": distance, "drawing_grade_bp": grade_bp,
        "read_rise_cm": rise, "right_censored": censored,
    }


def calibration_legs(count, offset=0, censored=True):
    legs = []
    for i in range(count):
        prior = 60 + i * 28 + offset
        true_cm = 35 + round(prior * 1.17) + ((i * 23 + offset) % 65 - 32)
        legs.append(leg(f"P{offset}-{i}", f"P{offset}-{i + 1}", 50, prior,
                        min(true_cm, 450), censored and true_cm >= 450))
    return legs


def walk(ref, exceeded, actual):
    return {"walk_ref": ref, "trusted": True, "exceeded": exceeded, "actual_rise_cm": actual}


DETOUR = {"detour": "RIDGE", "origin": "WORTH", "destination": "TARN", "rise_budget_cm": 900}
LEGS = [
    leg("WORTH", "BECK", 40, 500, 200, False),
    leg("BECK", "TARN", 60, 840, 450, True),
]


def test_match_when_both_agree_over_budget():
    result = evaluate(DETOUR, LEGS, calibration_legs(30), [walk("W1", True, 830)])
    assert result["status"] == "accurate"
    assert result["ground_truth_exceeded"] is True
    assert result["predicted_exceeded"] is True
    assert result["matching_samples"] == 1


def test_mismatch_when_estimate_crosses_budget_but_the_walk_does_not():
    # Estimate overshoots 900 cm while the trusted walk measured 830 cm.
    result = evaluate(DETOUR, LEGS, calibration_legs(30), [walk("W1", False, 830)])
    assert result["predicted_exceeded"] is True
    assert result["ground_truth_exceeded"] is False
    assert result["status"] == "inaccurate"


def test_unverified_without_a_full_long_range_walk():
    result = evaluate(DETOUR, LEGS, calibration_legs(30), [])
    assert result["status"] == "unverified"
    assert result["reason_code"] == "no_trusted_walk"


def test_unverified_when_trusted_walks_disagree():
    samples = [walk("W1", True, 830), walk("W2", False, 870)]
    result = evaluate(DETOUR, LEGS, calibration_legs(30), samples)
    assert result["status"] == "unverified"
    assert result["reason_code"] == "ground_truth_conflict"


def test_overlapping_junction_pair_is_never_used_for_fitting():
    peers = calibration_legs(30)
    # Same ramp as the first leg, in the reverse direction, plus a second copy.
    peers += [leg("BECK", "WORTH", 40, 500, 200, False), leg("WORTH", "BECK", 40, 500, 200, False)]
    result = evaluate(DETOUR, LEGS, peers, [walk("W1", True, 830)])
    assert result["excluded_legs"] == 2
    assert result["training_rows"] == 30


def test_unverified_when_overlap_starves_the_fit():
    peers = [leg("WORTH", "BECK", 40, 500, 200, False) for _ in range(20)]
    peers += [leg("TARN", "BECK", 60, 840, 450, True) for _ in range(20)]
    result = evaluate(DETOUR, LEGS, peers, [walk("W1", True, 830)])
    assert result["status"] == "unverified"
    assert result["reason_code"] == "insufficient_training_samples"
    assert result["training_rows"] == 0


def test_unverified_when_route_does_not_reach_destination():
    result = evaluate(DETOUR, LEGS[:1], calibration_legs(30), [walk("W1", True, 830)])
    assert result["reason_code"] == "route_incomplete"


def test_complete_detour_needs_no_fit():
    flat = [leg("WORTH", "BECK", 40, 500, 200, False), leg("BECK", "TARN", 60, 840, 300, False)]
    result = evaluate(DETOUR, flat, [], [walk("W1", False, 830)])
    assert result["predicted_total_cm"] == 500
    assert result["predicted_exceeded"] is False
    assert result["status"] == "accurate"
