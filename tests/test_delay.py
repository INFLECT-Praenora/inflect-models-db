"""Models with delayed terms: ``delay(state, tau)``.

libroadrunner refuses them, so they run in :mod:`inflect_models_db.delay`. These
tests check that runner against exact solutions, its reading of the mathematics
against libroadrunner, what it refuses, and the fidelity grade of a delay model.

The limit on a run is 1e-8, ten times the solver's relative tolerance.
"""

import math

import numpy as np
import pytest
import yaml

from inflect_models_db import delay as D
from inflect_models_db import run as R
from inflect_models_db.bigraph import register_all
from inflect_models_db.card import load_card
from inflect_models_db.grade import _rates, grade_model
from inflect_models_db.validate import reproduce_figures, validate_model

LIMIT = 10 * D.RTOL

ONE = "model one\n species x;\n x = 1;\n tau = 1;\n x' = -delay(x, tau);\nend\n"


def exact_one(t):
    """x'(t) = -x(t-1), x = 1 for t <= 0: a polynomial on every unit interval."""
    n = math.ceil(t) if t > 0 else 0
    return sum((-1) ** k * (t - (k - 1)) ** k / math.factorial(k) for k in range(n + 1))


def test_one_delay_matches_the_exact_solution():
    times, species = D.solve(ONE, 0, 10, 2001)
    assert max(abs(x - exact_one(t)) for t, x in zip(times, species["x"])) < LIMIT


TWO = (
    "model two\n species x;\n x = 1;\n a = 0.5; tau1 = 1; tau2 = 0.6;\n"
    " x' = -delay(x, tau1) - a*delay(x, tau2);\nend\n"
)


def exact_two(n_fifths):
    """x'(t) = -x(t-1) - 0.5*x(t-0.6), x = 1 for t <= 0.

    Both delays are multiples of 0.2, so on every interval of that length the
    delayed values are polynomials already known, and the solution is their
    integral. Returns one polynomial per interval, in the time since its start.
    """
    P = np.polynomial.Polynomial
    pieces: list = []

    def earlier(k):
        return pieces[k] if k >= 0 else P([1.0])

    for k in range(n_fifths):
        slope = -earlier(k - 5) - 0.5 * earlier(k - 3)
        start = pieces[-1](0.2) if pieces else 1.0
        pieces.append(slope.integ() + start)
    return pieces


def test_two_delays_match_the_exact_solution():
    # Delays of 1 and 0.6 put jumps at every sum of the two; the runner cuts its
    # pieces at the sums of up to eight delays and steps over the later ones.
    times, species = D.solve(TWO, 0, 6, 601)
    pieces = exact_two(30)
    worst = 0.0
    for i, x in enumerate(species["x"]):
        k = min(i // 20, 29)
        worst = max(worst, abs(x - pieces[k]((i - 20 * k) * 0.01)))
    assert worst < LIMIT


def test_the_past_is_the_initial_value_wherever_the_run_starts():
    times, species = D.solve(ONE, 5, 15, 1001)
    assert (times[0], times[-1]) == (5.0, 15.0)
    assert max(abs(x - exact_one(t - 5)) for t, x in zip(times, species["x"])) < LIMIT


def test_a_run_shorter_than_the_delay_is_one_piece():
    assert D.breakpoints(0.0, 0.5, [1.0]) == [0.0, 0.5]
    times, species = D.solve(ONE, 0, 0.5, 6)
    assert max(abs(x - (1 - t)) for t, x in zip(times, species["x"])) < LIMIT


def test_a_model_without_a_delay_runs_as_one_ordinary_piece():
    plain = "model plain\n species x, y; x = 1; y = 0; k = 0.5;\n x' = -k*x; y' = k*x;\nend\n"
    times, species = D.solve(plain, 0, 10, 101)
    for t, x, y in zip(times, species["x"], species["y"]):
        assert abs(x - math.exp(-0.5 * t)) < LIMIT and abs(y - 1 + math.exp(-0.5 * t)) < LIMIT


def test_pieces_are_cut_at_the_delays_and_are_no_longer_than_the_smallest():
    cuts = D.breakpoints(0.0, 6.0, [1.0, 0.6])
    assert cuts[0] == 0.0 and cuts[-1] == 6.0
    assert max(b - a for a, b in zip(cuts, cuts[1:])) <= 0.6 * (1 + 1e-12)
    for jump in (0.6, 1.0, 1.2, 1.6, 2.0, 2.2, 3.0):
        assert min(abs(c - jump) for c in cuts) < 1e-12


EVERY_OPERATION = """model operations
 species a, b, c;
 a = 1.5; b = 0.7; c = 2.2;
 k = 0.3; n = 2.5; m = 3;
 f := k*a/(1 + b^n);
 g := f + sqrt(c);
 a' = -g*a + exp(-b)*ln(1 + c) + log10(1 + a) - (-a)*1e-3 + log(1 + b);
 b' = sin(a)*cos(b) + tan(k) + tanh(c) - abs(b - c) + pi*exponentiale/100 + root(3, c);
 c' = (a + b + c)^2/(1 + c^m) - 2*k*c + sinh(k) + cosh(k) + asin(k) + acos(k) + atan(c);
end
"""


def test_the_mathematics_is_read_as_libroadrunner_reads_it():
    import tellurium as te

    rr, model = te.loadAntimonyModel(EVERY_OPERATION), D.read(EVERY_OPERATION)
    assert model.delays == []
    assert sorted(model.parameters) == ["k", "m", "n"]  # f and g are assignment rules
    rng = np.random.default_rng(0)
    for _ in range(20):
        states = {s: float(v) for s, v in zip("abc", rng.uniform(0.1, 3.0, 3))}
        params = {"k": float(rng.uniform(0.1, 0.9)), "n": float(rng.uniform(1, 4)), "m": 3.0}
        want = _rates(rr, 0.0, params, states)
        got = model.rates(states, params, lambda state, length: math.nan)
        for s in "abc":
            assert got[s] == pytest.approx(want[s], rel=1e-12, abs=0)


def test_run_model_sends_a_delay_model_to_the_delay_runner():
    assert D.has_delay(ONE)
    traj = R.run_model(ONE, start=0, end=2, n_points=201)
    assert traj.species_ids == ["x"]
    assert traj.final("x") == pytest.approx(-0.5, abs=LIMIT)  # exact: x(2) = -1/2
    assert R.run_model(ONE, start=0, end=2, n_points=201, initials={"x": 2}).final("x") == pytest.approx(-1.0, abs=LIMIT)


def test_an_ordinary_model_still_runs_in_libroadrunner(monkeypatch, core):
    def no(*_):
        raise AssertionError("the delay runner was used for a model without a delay")

    monkeypatch.setattr(R, "solve_delay", no)
    plain = "model plain\n species x; x = 1; k = 0.5; x' = -k*x; // no delay(x, k) here\nend"
    assert not D.has_delay(plain)
    traj = R.run_model(plain, start=0, end=2, n_points=3, core=core)
    assert traj.final("x") == pytest.approx(math.exp(-1.0), rel=1e-4)


def with_line(line, rate="-delay(x, tau)", tau=1):
    return f"model m\n species x; x = 1; tau = {tau}; k = 2;\n {line}\n x' = {rate};\nend\n"


REACTION = "model m\n species x, y; x = 1; y = 1; tau = 1; k = 2;\n J0: x -> ; k*x;\n y' = -delay(y, tau);\nend\n"


@pytest.mark.parametrize("text, message", [
    (REACTION, "reactions"),
    (with_line("at (x < 0.5): x = 1;"), "events"),
    (with_line("", rate="-delay(k*x, tau)"), "not a state"),
    (with_line("", rate="-delay(k, tau)"), "not a state"),
    (with_line("", rate="-delay(x, x)"), "not a parameter"),
    (with_line("", rate="-delay(x, delay(x, tau))"), "inside the length"),
    (with_line("", tau=0), "not positive"),
    (with_line("", tau=-1), "not positive"),
    (with_line("", rate="-delay(x, tau)*piecewise(1, x > 0.5, 0)"), "not handled"),
    (with_line("", rate="-delay(x, tau)*time"), "explicit time"),
    (with_line("species $s; s = 1;", rate="-delay(x, tau)*s"), "boundary"),
    (with_line("q := r; r := q;", rate="-delay(x, tau)*q"), "[Ll]oop"),
    (with_line("", rate="-delay(x, tau)*w"), "no value"),
    (with_line("x = 2*k;"), "initial assignments"),
    ("function twice(v)\n 2*v;\nend\n" + with_line("", rate="-twice(delay(x, tau))"), "function definitions"),
    (with_line("compartment C = 2; x in C;"), "size"),
])
def test_what_the_delay_runner_does_not_handle_is_refused(text, message):
    with pytest.raises(D.DelayModelError, match=message):
        D.read(text)


def test_a_delay_too_small_for_the_run_is_refused():
    with pytest.raises(D.DelayModelError, match="pieces"):
        D.breakpoints(0.0, 1.0e6, [1.0])


# --- a delay model as an entry: card, validation, bridge, grade ---------------------

LAG = """model lag
 species x, y;
 x = 1; y = 0.5;
 a = 0.8; b = 0.3; tau1 = 1; tau2 = 0.6;
 x' = -a*delay(x, tau1) - b*delay(y, tau2)*x;
 y' = b*delay(x, tau2) - a*y;
end
"""

EXTRACTION = {
    "slug": "lag",
    "state_variables": [{"id": "x"}, {"id": "y"}],
    "equations": [
        {"state": "x", "rhs": "-(b*x*delay(y, tau2) + a*delay(x, tau1))", "source": "Eq. 1"},
        {"state": "y", "rhs": "b*delay(x, tau2) - a*y", "source": "Eq. 2"},
    ],
    "delays": [
        {"id": "tau1", "delayed_states": ["x"], "source": "Eq. 1"},
        {"id": "tau2", "delayed_states": ["y", "x"], "source": "Eqs. 1 and 2"},
    ],
    "history": {"kind": "constant", "source": "Methods: constant before t = 0"},
    "parameters": [
        {"id": "a", "value": 0.8, "source": "Table 1"},
        {"id": "b", "value": 0.3, "source": "Table 1"},
        {"id": "tau1", "value": 1, "source": "Table 1"},
        {"id": "tau2", "value": 0.6, "source": "Table 1"},
    ],
    "initial_conditions": [
        {"state": "x", "value": 1, "source": "Methods"},
        {"state": "y", "value": 0.5, "source": "Methods"},
    ],
    "targets": [{"id": "decay", "source": "Fig. 1"}],
}


def entry(folder, antimony=LAG, extraction=None, validation=None):
    """Write a model entry and return its card."""
    (folder / "model.ant").write_text(antimony, encoding="utf-8")
    if extraction is not None:
        (folder / "extraction.yaml").write_text(yaml.safe_dump(extraction), encoding="utf-8")
    card = {
        "slug": folder.name,
        "source": {"doi": "10.0000/example"},
        "model": {"file": "model.ant", "species": ["x"]},
        "validation": validation or {
            "time": {"start": 0, "end": 10, "n_points": 101},
            "scenarios": [{"name": "s", "initials": {}, "timed": [
                {"id": "t", "species": "x", "measure": "value_at", "at": 1, "target": 0, "tol": 1}]}],
        },
    }
    (folder / "card.yaml").write_text(yaml.safe_dump(card), encoding="utf-8")
    return load_card(folder / "card.yaml")


def test_a_delay_model_validates_from_its_card(tmp_path):
    card = entry(tmp_path, ONE, validation={
        "time": {"start": 0, "end": 40, "n_points": 401},
        "scenarios": [{
            "name": "decay", "initials": {},
            "expect": {"x": {"target": 0.0, "tol": 1e-4}},
            "timed": [
                {"id": "at-1", "species": "x", "measure": "value_at", "at": 1, "target": 0.0, "tol": 1e-8},
                {"id": "at-2", "species": "x", "measure": "value_at", "at": 2, "target": -0.5, "tol": 1e-8},
            ],
        }],
    })
    report = validate_model(card)
    assert report.ok, report.summary()
    assert [c.ok for c in report.convergence] == [True]
    assert reproduce_figures(card, outdir=tmp_path / "figures")[0].is_file()


def test_a_delay_model_has_no_composite(tmp_path):
    card = entry(tmp_path)
    assert register_all([card]) == []
    with pytest.raises(NotImplementedError, match="delay"):
        R.as_vivarium_document(card.antimony())
    with pytest.raises(NotImplementedError, match="delay"):
        R.run_as_module(card.antimony(), duration=1.0)


def failed(card):
    return [c.name for c in grade_model(card).components if not c.ok]


def test_a_faithful_delay_model_passes_the_grade(tmp_path):
    report = grade_model(entry(tmp_path, extraction=EXTRACTION))
    assert [c.name for c in report.components] == [
        "state-coverage", "param-coverage", "param-citation", "initials-citation",
        "target-citation", "param-values", "initial-values", "equations", "delay-terms", "history",
    ]
    assert report.ok, report.summary()
    assert "3 delayed terms included" in report.summary()


@pytest.mark.parametrize("old, new, components", [
    ("delay(y, tau2)*x", "y*x", ["equations", "delay-terms"]),  # a delay dropped
    ("-a*delay(x, tau1)", "-a*delay(x, tau2)", ["equations", "delay-terms"]),  # the wrong delay
    ("delay(y, tau2)*x", "delay(x, tau2)*x", ["equations", "delay-terms"]),  # the wrong state delayed
    ("- a*y", "- a*delay(y, tau1)", ["equations", "delay-terms"]),  # a delay added
    ("tau1 = 1", "tau1 = 1.1", ["param-values"]),
    ("y = 0.5", "y = 0.6", ["initial-values"]),
    ("- a*y", "- a*y^2", ["equations"]),
    ("b*delay(x, tau2) - a*y", "-(a*y) + delay(x, tau2)*b", []),  # the same, rearranged
])
def test_each_error_in_a_delay_model_is_named(tmp_path, old, new, components):
    assert old in LAG
    assert failed(entry(tmp_path, LAG.replace(old, new), EXTRACTION)) == components


def test_delays_that_share_a_value_are_still_told_apart(tmp_path):
    same = LAG.replace("tau2 = 0.6", "tau2 = 1")
    ex = {**EXTRACTION, "parameters": [
        {**p, "value": 1} if p["id"] == "tau2" else p for p in EXTRACTION["parameters"]]}
    assert failed(entry(tmp_path, same, ex)) == []
    wrong = same.replace("-a*delay(x, tau1)", "-a*delay(x, tau2)")
    assert failed(entry(tmp_path, wrong, ex)) == ["equations", "delay-terms"]


@pytest.mark.parametrize("change, components", [
    ({"history": {}}, ["history"]),
    ({"history": {"kind": "constant"}}, ["history"]),  # not cited
    ({"history": {"kind": "function", "source": "Methods"}}, ["history"]),  # not a kind the runner has
    ({"delays": [{"id": "tau1", "delayed_states": ["x"], "source": "Eq. 1"},
                 {"id": "tau2", "delayed_states": ["y", "x"]}]}, ["delay-terms"]),  # not cited
    ({"delays": [{"id": "tau1", "delayed_states": ["x"], "source": "Eq. 1"}]}, ["delay-terms"]),
])
def test_the_extraction_must_declare_and_cite_delays_and_history(tmp_path, change, components):
    assert failed(entry(tmp_path, extraction={**EXTRACTION, **change})) == components


def test_a_delay_the_model_lost_is_still_graded_as_a_delay_model(tmp_path):
    """model.ant has no delay left, the extraction declares two."""
    lost = LAG.replace("delay(x, tau1)", "x").replace("delay(y, tau2)", "y").replace("delay(x, tau2)", "x")
    assert not D.has_delay(lost)
    assert failed(entry(tmp_path, lost, EXTRACTION)) == ["equations", "delay-terms"]
