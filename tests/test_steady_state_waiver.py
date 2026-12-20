"""Waiving the steady-state guard for a paper that publishes only a transient."""

import pytest
import yaml

from inflect_models_db.card import CardError, load_card
from inflect_models_db.validate import validate_model

GROWTH = "model m\n species X; X' = 0.5*X; X = 1;\nend"  # never settles
PEAK = {"id": "p", "species": "X", "measure": "max", "target": 2.718, "tol": 0.01}
END = {"X": {"target": 2.718, "tol": 0.01}}
WAIVED = {"required": False, "reason": "only a transient is published"}


def card(tmp_path, scenario, **validation):
    (tmp_path / "model.ant").write_text(GROWTH)
    path = tmp_path / "card.yaml"
    path.write_text(yaml.safe_dump({
        "model": {"file": "model.ant", "species": ["X"]},
        "validation": {"time": {"start": 0, "end": 2, "n_points": 21},
                       "scenarios": [{"name": "s", "initials": {}, **scenario}], **validation}}))
    return load_card(path)


def test_steady_state_is_required_by_default(tmp_path):
    assert card(tmp_path, {"timed": [PEAK]}).steady_state_required
    assert card(tmp_path, {"timed": [PEAK]}, steady_state={"rel_change_below": 1e-3}).steady_state_required
    assert card(tmp_path, {"timed": [PEAK]}, steady_state={"required": True}).steady_state_required


def test_waiver_with_reason_and_timed_targets(tmp_path):
    assert not card(tmp_path, {"timed": [PEAK]}, steady_state=WAIVED).steady_state_required


@pytest.mark.parametrize("scenario, validation, why", [
    ({"timed": [PEAK]}, {"steady_state": {"required": False}}, "needs a reason"),
    ({"timed": [PEAK]}, {"steady_state": {"required": False, "reason": " "}}, "needs a reason"),
    ({"timed": [PEAK]}, {"steady_state": {"required": "no", "reason": "x"}}, "true or false"),
    ({"timed": [PEAK]}, {"steady_state": {**WAIVED, "rel_change_below": 1e-3}}, "unused"),
    ({"timed": [PEAK]}, {"steady_state": {**WAIVED, "mode": "periodic", "period": 1}}, "unused"),
    ({"timed": [PEAK]}, {"steady_state": {"reason": "x"}}, "only used with required: false"),
    ({"timed": [PEAK], "expect": END}, {"steady_state": WAIVED}, "timed targets"),
    ({"expect": END}, {"steady_state": WAIVED}, "timed targets"),
    ({"timed": [PEAK]},
     {"steady_state": WAIVED,
      "threshold": {"variable": "X", "between": [1, 2],
                    "classify_by": {"variable": "X", "healthy_below": 1}}},
     "timed targets"),
])
def test_rejected_waivers(tmp_path, scenario, validation, why):
    with pytest.raises(CardError, match=why):
        card(tmp_path, scenario, **validation)


def test_the_guard_fails_a_transient_and_the_waiver_skips_it(tmp_path, core):
    plain = validate_model(card(tmp_path, {"timed": [PEAK]}), core=core)
    assert all(s.ok for s in plain.scenarios)
    assert not plain.ok and not plain.convergence[0].ok

    waived = validate_model(card(tmp_path, {"timed": [PEAK]}, steady_state=WAIVED), core=core)
    assert waived.ok and waived.convergence == []
    assert waived.steady_state_waived == WAIVED["reason"]
    assert "[SKIP] steady state not required" in waived.summary()


def test_a_waiver_does_not_excuse_a_missed_target(tmp_path, core):
    missed = {**PEAK, "target": 5.0}
    report = validate_model(card(tmp_path, {"timed": [missed]}, steady_state=WAIVED), core=core)
    assert not report.ok
