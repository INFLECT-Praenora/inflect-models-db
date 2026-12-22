"""Timed targets: values read during a run (a peak, its time, a value on a day)."""

import math

import pytest
import yaml

from inflect_models_db.card import CardError, load_card
from inflect_models_db.validate import measure, timed_checks

T = [0, 1, 2, 3, 4, 5]
Y = [0, 10, 100, 50, 10, 0]


@pytest.mark.parametrize("spec, want", [
    ({"measure": "max"}, 100),
    ({"measure": "max", "log10": True}, 2),
    ({"measure": "max", "after": 3}, 50),
    ({"measure": "time_of_max"}, 2),
    ({"measure": "value_at", "at": 2.5}, 75),
    ({"measure": "fraction_of_max_at", "at": 3}, 0.5),
    ({"measure": "time_rises_to", "level": 55}, 1.5),
    ({"measure": "time_falls_to", "level": 30}, 3.5),
    ({"measure": "time_above", "level": 55}, 2.9 - 1.5),
])
def test_measure(spec, want):
    assert measure(T, Y, spec) == pytest.approx(want)


@pytest.mark.parametrize("spec", [
    {"measure": "value_at", "at": 9},
    {"measure": "value_at", "at": 0, "log10": True},
    {"measure": "time_rises_to", "level": 500},
    {"measure": "max", "after": 9},
])
def test_undefined_measure_fails_the_check(spec):
    assert math.isnan(measure(T, Y, spec))
    check, = timed_checks(T, {"X": Y}, [{"id": "a", "species": "X", "target": 0, "tol": 1e9, **spec}])
    assert not check.ok


def test_missing_species_fails_the_check():
    check, = timed_checks(T, {}, [{"id": "a", "species": "X", "measure": "max", "target": 0, "tol": 1e9}])
    assert not check.ok


def card(tmp_path, scenario, **validation):
    (tmp_path / "model.ant").write_text("model m\nend")
    path = tmp_path / "card.yaml"
    path.write_text(yaml.safe_dump({
        "model": {"file": "model.ant", "species": ["X"]},
        "validation": {"time": {"start": 0, "end": 1, "n_points": 2},
                       "scenarios": [{"name": "s", "initials": {}, **scenario}], **validation}}))
    return load_card(path)


PEAK = {"id": "p", "species": "X", "measure": "max", "target": 1, "tol": 0.1}
END = {"X": {"target": 1, "tol": 0.1}}


@pytest.mark.parametrize("scenario", [
    {"timed": [PEAK]},
    {"expect": END},
    {"timed": [PEAK], "expect": END},
])
def test_scenario_needs_expect_or_timed(tmp_path, scenario):
    sc, = card(tmp_path, scenario).scenarios
    assert len(sc.timed) == len(scenario.get("timed", []))
    assert set(sc.expect) == set(scenario.get("expect", {}))


@pytest.mark.parametrize("scenario", [
    {},
    {"timed": []},
    {"timed": [{**PEAK, "measure": "mean"}]},
    {"timed": [{**PEAK, "measure": "value_at"}]},
    {"timed": [{**PEAK, "level": 3}]},
])
def test_rejected_cards(tmp_path, scenario):
    with pytest.raises(CardError):
        card(tmp_path, scenario)
