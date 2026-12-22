"""Unit tests for the settling guard across steady-state modes.

Pure logic — no model is simulated here; these pin down how the convergence
gate treats fixed-point vs periodic (oscillatory) cards and non-finite runs,
and what the card loader accepts in ``validation.steady_state``.
"""

import math

import pytest
import yaml

from inflect_models_db.card import CardError, load_card, period_steps
from inflect_models_db.validate import ConvergenceResult, cycle_change, window_change


def test_fixed_point_passes_when_below_threshold():
    r = ConvergenceResult("s", max_rel_change=5e-4, threshold=1e-3)
    assert r.mode == "fixed_point"  # default
    assert r.ok


def test_fixed_point_fails_when_above_threshold():
    r = ConvergenceResult("s", max_rel_change=0.9, threshold=1e-3)
    assert not r.ok
    assert "converged" in str(r)


def test_periodic_passes_when_the_last_two_cycles_agree():
    r = ConvergenceResult("s", max_rel_change=5e-4, threshold=1e-3, mode="periodic", period=24)
    assert r.ok
    assert "periodic, period 24" in str(r)


def test_periodic_fails_when_the_last_two_cycles_differ():
    # Periodic mode is a guard, not a waiver: a rhythm that has not settled fails.
    r = ConvergenceResult("s", max_rel_change=0.2, threshold=1e-3, mode="periodic", period=24)
    assert not r.ok
    assert "last two cycles" in str(r)


# --- the two measures -----------------------------------------------------------

STEPS = 10  # output steps per period


def wave(n_cycles, amplitude=lambda t: 1.0, period=STEPS):
    return [
        5 + amplitude(i) * math.sin(2 * math.pi * i / period)
        for i in range(n_cycles * STEPS + 1)
    ]


def test_an_oscillator_fails_the_fixed_point_measure_but_not_the_periodic_one():
    y = wave(6)
    assert window_change(y, STEPS) > 0.1  # the swing an oscillator has by design
    assert cycle_change(y, STEPS) < 1e-12  # yet it repeats exactly


def test_cycle_change_sees_a_rhythm_that_is_still_settling():
    growing = wave(6, amplitude=lambda i: 1 - math.exp(-i / 40))
    assert cycle_change(growing, STEPS) > 1e-2


def test_cycle_change_sees_a_wrong_period():
    assert cycle_change(wave(6, period=13), STEPS) > 0.1


def test_cycle_change_sees_a_drifting_baseline():
    drifting = [v + 0.01 * i for i, v in enumerate(wave(6))]
    assert cycle_change(drifting, STEPS) > 1e-2


def test_cycle_change_is_zero_at_a_fixed_point():
    assert cycle_change([3.0] * 41, STEPS) == 0


def test_cycle_change_needs_two_cycles():
    with pytest.raises(ValueError):
        cycle_change(wave(1), STEPS)


# --- what the card may say ------------------------------------------------------


def card(tmp_path, steady_state, time=None):
    (tmp_path / "model.ant").write_text("model m\n  species A; A = 1;\nend\n")
    raw = {
        "slug": "toy",
        "model": {"file": "model.ant"},
        "validation": {
            "time": time or {"start": 0, "end": 240, "n_points": 101},
            "scenarios": [{"name": "s", "initials": {}, "expect": {"A": {"target": 1, "tol": 0.1}}}],
            "steady_state": steady_state,
        },
    }
    (tmp_path / "card.yaml").write_text(yaml.safe_dump(raw))
    return load_card(tmp_path / "card.yaml")


@pytest.mark.parametrize("steady_state", [
    None,
    {"rel_change_below": 1e-3},
    {"mode": "fixed_point"},
    {"mode": "periodic", "period": 24},
    {"mode": "periodic", "period": 24, "rel_change_below": 1e-4},
])
def test_accepted_steady_state_blocks(tmp_path, steady_state):
    assert card(tmp_path, steady_state).steady_state == steady_state


@pytest.mark.parametrize("steady_state, why", [
    ({"mode": "periodc", "period": 24}, "unknown steady_state.mode"),
    ({"rel_change_bellow": 1e-3}, "unknown keys"),
    ({"mode": "periodic"}, "needs a period"),
    ({"period": 24}, "only used with mode: periodic"),
    ({"mode": "periodic", "period": 0}, "must be positive"),
    ({"rel_change_below": 0}, "must be positive"),
    ({"mode": "periodic", "period": 25}, "whole number"),  # 10.42 output steps
    ({"mode": "periodic", "period": 168}, "at least two periods"),  # 240 h holds 1.4
    ("periodic", "must be a mapping"),
])
def test_rejected_steady_state_blocks(tmp_path, steady_state, why):
    with pytest.raises(CardError, match=why):
        card(tmp_path, steady_state)


def test_period_steps():
    assert period_steps({"start": 0, "end": 2400, "n_points": 1001}, 24) == 10
    with pytest.raises(CardError, match="whole number"):
        period_steps({"start": 0, "end": 3600, "n_points": 1001}, 24)  # 6.67 steps


def test_periodic_still_fails_on_non_finite():
    r = ConvergenceResult(
        "s", max_rel_change=0.0, threshold=1e-3, mode="periodic", finite=False
    )
    assert not r.ok
    assert "non-finite" in str(r)


def test_fixed_point_fails_on_non_finite_even_if_change_small():
    r = ConvergenceResult("s", max_rel_change=0.0, threshold=1e-3, finite=False)
    assert not r.ok
