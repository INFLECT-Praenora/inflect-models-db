"""Unit tests for ConvergenceResult's pass/fail logic across steady-state modes.

Pure logic — no model is simulated here; these pin down how the convergence
gate treats fixed-point vs periodic (oscillatory) cards and non-finite runs.
"""

from inflect_models_db.validate import ConvergenceResult


def test_fixed_point_passes_when_below_threshold():
    r = ConvergenceResult("s", max_rel_change=5e-4, threshold=1e-3)
    assert r.mode == "fixed_point"  # default
    assert r.ok


def test_fixed_point_fails_when_above_threshold():
    r = ConvergenceResult("s", max_rel_change=0.9, threshold=1e-3)
    assert not r.ok
    assert "converged" in str(r)


def test_periodic_passes_despite_large_final_window_change():
    # An oscillator's final-window swing is large by design; the fixed-point
    # gate must not apply.
    r = ConvergenceResult("s", max_rel_change=0.9, threshold=1e-3, mode="periodic")
    assert r.ok
    assert "periodic" in str(r)


def test_periodic_still_fails_on_non_finite():
    r = ConvergenceResult(
        "s", max_rel_change=0.0, threshold=1e-3, mode="periodic", finite=False
    )
    assert not r.ok
    assert "non-finite" in str(r)


def test_fixed_point_fails_on_non_finite_even_if_change_small():
    r = ConvergenceResult("s", max_rel_change=0.0, threshold=1e-3, finite=False)
    assert not r.ok
