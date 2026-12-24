"""Extraction-fidelity grade: *did the Antimony faithfully encode the paper?*

The numeric validation (:mod:`inflect_models_db.validate`) answers a different
question — does the model reproduce the published *numbers*. A model can pass
that while encoding the wrong mechanism (a compensating pair of errors, a
parameter transcribed wrong but masked by the fit). The fidelity grade is the
structural complement: it reconciles the structured reading
(``extraction.yaml``) against the Antimony that was actually written and the
card that drives validation.

The grade is **deterministic** and CI-gating for any model that ships an
``extraction.yaml``:

* **state coverage** — every declared state variable is a species in the model
  and has a transcribed equation; the model has no undeclared species.
* **parameter coverage** — the model's parameters and the declared parameters
  are the same set (auxiliary ``:=`` assignment rules excluded).
* **parameter citation** — every declared parameter cites where in the paper its
  value came from.
* **initial-condition citation** — every state has a cited initial condition.
* **target citation** — every declared validation target cites the paper.
* **parameter values / initial values** — the compiled model holds the numbers
  the extraction declares.
* **equations** — the model's rates equal the extraction's right-hand sides,
  compared numerically at random points.

The last three exist because names alone prove little: a mistyped value or a
changed exponent leaves every name in place.

A model with delayed terms (``delay(x, tau)``) is read by
:mod:`inflect_models_db.delay`, because libroadrunner refuses it. The components
above are computed for it in the same way, and two are added:

* **delay terms** — the model delays the states the extraction declares, by the
  delays it declares, and every delay is cited.
* **history** — the extraction says what the states were before the run starts,
  and cites it.

An optional, **non-gating** LLM-reviewer pass (paper2code's ``eval.py`` idea)
can add a 1–5 faithfulness score; it is wired through the ``INFLECT_LLM_REVIEW_CMD``
environment variable and is skipped — never failed — when unconfigured.
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import random
import re
import subprocess
from statistics import mean

from inflect_models_db.delay import has_delay
from inflect_models_db.extraction import Extraction, extraction_for

# ----------------------------------------------------------------------------
# Antimony symbol table
# ----------------------------------------------------------------------------

_ASSIGN_RULE = re.compile(r"(?m)^\s*(\w+)\s*:=")


def assignment_rule_ids(antimony: str) -> set[str]:
    """Ids defined by an Antimony assignment rule (``name := expr``).

    libroadrunner reports these alongside true parameters in
    ``getGlobalParameterIds``; they are derived quantities, not published
    parameters, so the grade excludes them from parameter reconciliation.
    """
    return set(_ASSIGN_RULE.findall(antimony))


def antimony_symbols(antimony: str) -> tuple[list[str], list[str]]:
    """Return ``(floating_species_ids, parameter_ids)`` for an Antimony model,
    as the model actually compiles — parameters exclude ``:=`` aux variables."""
    import tellurium as te

    model = te.loadAntimonyModel(antimony)
    species = list(model.getFloatingSpeciesIds())
    aux = assignment_rule_ids(antimony)
    params = [p for p in model.getGlobalParameterIds() if p not in aux]
    return species, params


# ----------------------------------------------------------------------------
# Grade data types
# ----------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class GradeComponent:
    name: str
    score: float  # 0..1
    ok: bool
    gating: bool
    detail: str

    def __str__(self) -> str:
        mark = "PASS" if self.ok else ("WARN" if not self.gating else "FAIL")
        gate = "" if self.gating else " (non-gating)"
        return f"[{mark}] {self.name}: {self.score:.0%}{gate} — {self.detail}"


@dataclasses.dataclass(frozen=True)
class LLMReview:
    configured: bool
    score: float | None = None  # 1..5
    notes: str = ""

    def __str__(self) -> str:
        if not self.configured:
            return "[SKIP] llm-review: not configured (set INFLECT_LLM_REVIEW_CMD)"
        s = f"{self.score:.2f}/5" if self.score is not None else "n/a"
        return f"[INFO] llm-review (non-gating): {s} — {self.notes}"


@dataclasses.dataclass(frozen=True)
class FidelityReport:
    slug: str
    components: list[GradeComponent]
    llm: LLMReview | None = None

    @property
    def ok(self) -> bool:
        """Only *gating* components decide pass/fail."""
        return all(c.ok for c in self.components if c.gating)

    @property
    def score(self) -> float:
        return mean(c.score for c in self.components) if self.components else 0.0

    def summary(self) -> str:
        head = f"{self.slug}: fidelity {'OK' if self.ok else 'FAILED'} " \
               f"(score {self.score:.0%})"
        lines = [head] + [f"  {c}" for c in self.components]
        if self.llm is not None:
            lines.append(f"  {self.llm}")
        return "\n".join(lines)


# ----------------------------------------------------------------------------
# Deterministic grading (pure — testable without tellurium)
# ----------------------------------------------------------------------------


def _frac(num: int, den: int) -> float:
    return 1.0 if den == 0 else num / den


def _state_coverage(ex: Extraction, species_ids: list[str]) -> GradeComponent:
    declared = set(ex.state_ids)
    model = set(species_ids)
    with_eq = {s for s in declared if ex.equation_for(s) is not None}
    good = {s for s in declared if s in model and s in with_eq}
    universe = declared | model
    missing_in_model = sorted(declared - model)
    undeclared = sorted(model - declared)
    missing_eq = sorted(declared - with_eq)
    score = _frac(len(good), len(universe))
    problems = []
    if missing_in_model:
        problems.append(f"declared but not a species: {missing_in_model}")
    if undeclared:
        problems.append(f"species not declared: {undeclared}")
    if missing_eq:
        problems.append(f"no equation: {missing_eq}")
    detail = "; ".join(problems) if problems else (
        f"all {len(declared)} states have a species + equation"
    )
    return GradeComponent("state-coverage", score, not problems, True, detail)


def _parameter_coverage(ex: Extraction, param_ids: list[str]) -> GradeComponent:
    declared = set(ex.param_ids)
    model = set(param_ids)
    inter = declared & model
    universe = declared | model
    score = _frac(len(inter), len(universe))
    missing_in_extraction = sorted(model - declared)
    missing_in_model = sorted(declared - model)
    problems = []
    if missing_in_extraction:
        problems.append(f"in model, not extracted: {missing_in_extraction}")
    if missing_in_model:
        problems.append(f"extracted, not in model: {missing_in_model}")
    detail = "; ".join(problems) if problems else (
        f"all {len(model)} parameters reconcile"
    )
    return GradeComponent("param-coverage", score, not problems, True, detail)


def _parameter_citation(ex: Extraction) -> GradeComponent:
    total = len(ex.parameters)
    cited = sum(1 for p in ex.parameters if p.cited)
    score = _frac(cited, total)
    uncited = [p.id for p in ex.parameters if not p.cited]
    detail = (f"uncited: {uncited}" if uncited
              else f"all {total} parameters cite the paper")
    return GradeComponent("param-citation", score, not uncited, True, detail)


def _initials_citation(ex: Extraction) -> GradeComponent:
    states = ex.state_ids
    cited = 0
    missing = []
    for s in states:
        ic = ex.ic_for(s)
        if ic is not None and ic.cited:
            cited += 1
        else:
            missing.append(s)
    score = _frac(cited, len(states))
    detail = (f"missing/uncited IC: {missing}" if missing
              else f"all {len(states)} states have a cited initial condition")
    return GradeComponent("initials-citation", score, not missing, True, detail)


def _target_citation(ex: Extraction) -> GradeComponent:
    total = len(ex.targets)
    if total == 0:
        return GradeComponent(
            "target-citation", 0.0, False, True,
            "no validation targets declared in extraction.yaml",
        )
    cited = sum(1 for t in ex.targets if t.cited)
    score = _frac(cited, total)
    uncited = [t.id for t in ex.targets if not t.cited]
    detail = (f"uncited: {uncited}" if uncited
              else f"all {total} targets cite the paper")
    return GradeComponent("target-citation", score, not uncited, True, detail)


def grade_components(
    ex: Extraction, species_ids: list[str], param_ids: list[str]
) -> list[GradeComponent]:
    """The deterministic components, given the model's resolved symbol table.

    Pure: no simulation, no tellurium — the symbol table is passed in, so this
    is unit-testable with synthetic inputs.
    """
    return [
        _state_coverage(ex, species_ids),
        _parameter_coverage(ex, param_ids),
        _parameter_citation(ex),
        _initials_citation(ex),
        _target_citation(ex),
    ]


# ----------------------------------------------------------------------------
# Values and equations (needs tellurium)
# ----------------------------------------------------------------------------

_POINTS = 200
_RATE_TOL = 1e-6  # relative; far above round-off, far below any transcription error


def _value_component(name: str, pairs: list[tuple[str, float | None, float | None]]) -> GradeComponent:
    """Compare ``(id, extraction value, model value)`` triples."""
    bad = [
        f"{i}: extraction {want}, model {got}"
        for i, want, got in pairs
        if want is None or got is None or not math.isclose(want, got, rel_tol=1e-9)
    ]
    detail = "; ".join(bad) if bad else f"all {len(pairs)} values match"
    return GradeComponent(name, _frac(len(pairs) - len(bad), len(pairs)), not bad, True, detail)


def _reference_text(ex: Extraction) -> str:
    """The extraction's own equations as Antimony, independently of ``model.ant``."""
    for item in [*ex.equations, *ex.auxiliaries]:
        if ";" in item.rhs:
            raise ValueError(f"rhs must be one expression: {item.rhs!r}")
    lines = [f"species {', '.join(ex.state_ids)};"]
    lines += [f"{a.id} := {a.rhs};" for a in ex.auxiliaries]
    lines += [f"{e.state}' = {e.rhs};" for e in ex.equations]
    lines += [f"{s} = 1;" for s in ex.state_ids]
    lines += [f"{p} = 1;" for p in ex.param_ids]
    return "model extraction_reference\n" + "\n".join(lines) + "\nend"


def _undeclared(ex: Extraction, parameter_ids) -> None:
    known = {*ex.param_ids, *(a.id for a in ex.auxiliaries)}
    unknown = sorted(set(parameter_ids) - known)
    if unknown:
        raise ValueError(f"symbols not declared as a state, parameter or auxiliary: {unknown}")


def _reference_model(ex: Extraction):
    """Compile the extraction's own equations, independently of ``model.ant``."""
    import tellurium as te

    ref = te.loadAntimonyModel(_reference_text(ex))
    _undeclared(ex, ref.getGlobalParameterIds())
    return ref


def _rates(rr, time: float, params: dict[str, float], states: dict[str, float]) -> dict[str, float]:
    for k, v in params.items():
        rr.setValue(k, v)
    for k, v in states.items():
        rr.setValue(f"[{k}]", v)
    rr.model.setTime(time)
    arr = rr.getRatesOfChangeNamedArray()
    return {c.rstrip("'"): float(v) for c, v in zip(arr.colnames, arr[0])}


def _does_not_compile(exc: Exception) -> GradeComponent:
    return GradeComponent("equations", 0.0, False, True,
                          f"extraction equations do not compile: {str(exc).strip()[:300]}")


def _compare_rates(ex: Extraction, ids: set[str], want, got, note: str = "") -> GradeComponent:
    """Compare every rate at random points.

    ``want`` and ``got`` map ``(point number, time, params, states)`` to the
    rates of the extraction and of the model.

    Parameters are varied too (zeros become nonzero), so a term switched off by
    a zero, or two parameters swapped that share a value, still shows. Each time
    point is zero or a parameter's value, which lands on the start of any dose
    pulse. ``P^z`` style cutoffs in ``model.ant`` below 1e-4 are not seen.
    """
    rng = random.Random(0)
    worst = {e.state: 0.0 for e in ex.equations}
    for point in range(_POINTS):
        params = {p.id: (p.value or 1.0) * rng.uniform(0.5, 2.0) for p in ex.parameters if p.id in ids}
        states = {s: 10 ** rng.uniform(-4, 6) for s in ex.state_ids}
        time = rng.choice([0.0, *(abs(v) for v in params.values())])
        try:
            a_all, b_all = want(point, time, params, states), got(point, time, params, states)
        except (RuntimeError, KeyError) as exc:  # e.g. a declared state the model lacks
            return GradeComponent("equations", 0.0, False, True, f"cannot compare: {exc}")
        for s in worst:
            a, b = a_all.get(s, math.nan), b_all.get(s, math.nan)
            diff = 0.0 if a == b else abs(a - b) / max(abs(a), abs(b))
            worst[s] = max(worst[s], diff if math.isfinite(diff) else math.inf)
    bad = [f"d{s}/dt differs by up to {w:.1%}" for s, w in worst.items() if w > _RATE_TOL]
    detail = "; ".join(bad) if bad else f"all {len(worst)} rates match at {_POINTS} random points{note}"
    return GradeComponent("equations", _frac(len(worst) - len(bad), len(worst)), not bad, True, detail)


def _equations(ex: Extraction, rr) -> GradeComponent:
    """The model's rates against the extraction's, both compiled by libroadrunner."""
    try:
        ref = _reference_model(ex)
    except Exception as exc:  # noqa: BLE001 — unreadable equations are a grade failure
        return _does_not_compile(exc)
    return _compare_rates(
        ex, set(rr.getGlobalParameterIds()),
        lambda point, time, params, states: _rates(ref, time, params, states),
        lambda point, time, params, states: _rates(rr, time, params, states),
    )


def content_components(ex: Extraction, antimony: str) -> list[GradeComponent]:
    """Does the compiled model hold the extraction's numbers and equations?"""
    import tellurium as te

    rr = te.loadAntimonyModel(antimony)
    params = set(rr.getGlobalParameterIds())
    species = set(rr.getFloatingSpeciesIds())
    return [
        _value_component("param-values", [
            (p.id, p.value, rr.getValue(p.id) if p.id in params else None) for p in ex.parameters]),
        _value_component("initial-values", [
            (i.state, i.value, rr.getValue(f"init([{i.state}])") if i.state in species else None)
            for i in ex.initial_conditions]),
        _equations(ex, rr),
    ]


# ----------------------------------------------------------------------------
# Models with delayed terms (read without libroadrunner)
# ----------------------------------------------------------------------------


def _delayed_value(point: int, state: str, length: float) -> float:
    """What a state was ``length`` ago, at one random point.

    The number is fixed by the state and by the length of the delay. Two
    equations therefore agree only if they delay the same state by the same
    amount: a dropped delay, the wrong delay or the wrong state all show.
    """
    return 10 ** random.Random(f"{point}|{state}|{length:.12g}").uniform(-4, 6)


def _delay_equations(ex: Extraction, model) -> GradeComponent:
    from inflect_models_db.delay import read

    try:
        ref = read(_reference_text(ex))
        _undeclared(ex, ref.parameters)
    except Exception as exc:  # noqa: BLE001 — unreadable equations are a grade failure
        return _does_not_compile(exc)

    def rates_of(m):
        return lambda point, time, params, states: m.rates(
            states, params, lambda state, length: _delayed_value(point, state, length))

    return _compare_rates(ex, set(model.parameters), rates_of(ref), rates_of(model),
                          note=f", {len(model.delays)} delayed terms included")


def _delay_terms(ex: Extraction, model) -> GradeComponent:
    declared = {(s, d.id) for d in ex.delays for s in d.delayed_states}
    found = set(model.delays)
    problems = []
    if declared - found:
        problems.append(f"declared, not in the model: {sorted(declared - found)}")
    if found - declared:
        problems.append(f"in the model, not declared: {sorted(found - declared)}")
    uncited = [d.id for d in ex.delays if not d.cited]
    if uncited:
        problems.append(f"uncited: {uncited}")
    detail = "; ".join(problems) if problems else (
        f"all {len(found)} delayed terms are declared and cited: "
        + ", ".join(f"{s} by {d}" for s, d in sorted(found))
    )
    return GradeComponent("delay-terms", _frac(len(declared & found), len(declared | found)),
                          not problems, True, detail)


def _history(ex: Extraction) -> GradeComponent:
    """The states before the run starts. The delay runner knows one kind: every
    state at its initial value."""
    kind, cited = ex.history.get("kind"), bool(str(ex.history.get("source", "")).strip())
    ok = kind == "constant" and cited
    detail = ("constant history (the initial values), cited" if ok else
              f"a model with delays needs history: {{kind: constant, source: ...}}; found {ex.history!r}")
    return GradeComponent("history", 1.0 if ok else 0.0, ok, True, detail)


def delay_components(ex: Extraction, antimony: str) -> list[GradeComponent]:
    """Every component for a model with delayed terms."""
    from inflect_models_db.delay import read

    model = read(antimony)
    return grade_components(ex, model.states, list(model.parameters)) + [
        _value_component("param-values", [
            (p.id, p.value, model.parameters.get(p.id)) for p in ex.parameters]),
        _value_component("initial-values", [
            (i.state, i.value, model.initial.get(i.state)) for i in ex.initial_conditions]),
        _delay_equations(ex, model),
        _delay_terms(ex, model),
        _history(ex),
    ]


# ----------------------------------------------------------------------------
# Optional LLM reviewer (non-gating)
# ----------------------------------------------------------------------------


def build_review_package(card, ex: Extraction) -> dict:
    """The inputs an external reviewer (human or LLM) needs to judge whether the
    Antimony faithfully encodes the paper."""
    return {
        "slug": card.slug,
        "source": card.source,
        "rubric": {
            "scale": "1-5",
            "5": "every equation term and parameter matches the paper exactly",
            "3": "minor transcription issues that do not change the dynamics",
            "1": "the model encodes a materially different mechanism",
            "report": "severity-tagged issues + a single 1-5 score",
        },
        "extraction": ex.raw,
        "antimony": card.antimony(),
    }


def run_llm_review(card, ex: Extraction) -> LLMReview:
    """Run the optional LLM reviewer if ``INFLECT_LLM_REVIEW_CMD`` is set.

    The command receives the review package as JSON on stdin and must print
    JSON ``{"score": <1-5>, "notes": "<text>"}`` on stdout. Always non-gating:
    any failure (unset, bad output, non-zero exit) yields an unconfigured/empty
    review rather than failing the grade.
    """
    cmd = os.environ.get("INFLECT_LLM_REVIEW_CMD")
    if not cmd:
        return LLMReview(configured=False)
    try:
        proc = subprocess.run(
            cmd, shell=True, input=json.dumps(build_review_package(card, ex)),
            capture_output=True, text=True, timeout=300, check=False,
        )
        data = json.loads(proc.stdout)
        score = float(data["score"])
        return LLMReview(configured=True, score=score, notes=str(data.get("notes", "")))
    except Exception as exc:  # noqa: BLE001 — reviewer is non-gating by design
        return LLMReview(configured=True, score=None, notes=f"review failed: {exc}")


# ----------------------------------------------------------------------------
# Top-level entry
# ----------------------------------------------------------------------------


def grade_model(card, *, llm: bool = False) -> FidelityReport | None:
    """Grade one model's extraction fidelity, or ``None`` if it has no
    ``extraction.yaml`` (such models are skipped, not failed)."""
    ex = extraction_for(card)
    if ex is None:
        return None
    antimony = card.antimony()
    if ex.delays or has_delay(antimony):
        components = delay_components(ex, antimony)
    else:
        species_ids, param_ids = antimony_symbols(antimony)
        components = grade_components(ex, species_ids, param_ids)
        components += content_components(ex, antimony)
    review = run_llm_review(card, ex) if llm else None
    return FidelityReport(slug=card.slug, components=components, llm=review)
