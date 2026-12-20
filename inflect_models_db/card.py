"""Model-card schema + loader.

A *model card* (``card.yaml``) is the contract for one curated model: where the
Antimony lives, what published work it was extracted from, and the quantitative
targets its output must reproduce. Everything downstream (running, validating,
reproducing figures, tests) is driven off the card, so adding a model is purely
a matter of dropping a ``model.ant`` + ``card.yaml`` into ``inflect_models_db/models/<slug>/``.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import yaml


class CardError(ValueError):
    """Raised when a card.yaml is missing required structure."""


@dataclasses.dataclass(frozen=True)
class Scenario:
    """One initial-condition scenario and its published targets.

    ``initials`` maps species id -> initial value (overrides the model's own
    initial conditions). ``expect`` maps species id -> {'target', 'tol'}: the
    published steady-state value and the tolerance the run must fall within.
    ``timed`` lists published values read during the run (a peak, its time, a
    value on a given day); see :func:`inflect_models_db.validate.measure`.
    """

    name: str
    initials: dict[str, float]
    expect: dict[str, dict[str, float]]
    description: str = ""
    timed: list[dict[str, Any]] = dataclasses.field(default_factory=list)


@dataclasses.dataclass(frozen=True)
class Threshold:
    """A published bifurcation/threshold the sweep must reproduce.

    ``variable`` is the control parameter swept (e.g. initial pathogen ``P``);
    ``between`` = [lo, hi] brackets the boundary; ``classify_by`` names the
    readout variable and the value below which the outcome is 'healthy'.
    """

    variable: str
    between: list[float]
    classify_by: dict[str, Any]


@dataclasses.dataclass(frozen=True)
class ModelCard:
    slug: str
    title: str
    source: dict[str, Any]
    model_file: str
    model_format: str
    species: list[str]
    time: dict[str, Any]
    scenarios: list[Scenario]
    threshold: Threshold | None
    steady_state: dict[str, Any] | None  # settling guard: {rel_change_below, mode, period}
    oracle: dict[str, Any] | None  # independent cross-check, e.g. {kind, file, nrmse_below}
    figures: list[dict[str, Any]]
    path: Path  # the inflect_models_db/models/<slug>/ directory
    raw: dict[str, Any]

    # --- convenience accessors ---------------------------------------------
    @property
    def model_path(self) -> Path:
        return self.path / self.model_file

    def antimony(self) -> str:
        if self.model_format != "antimony":
            raise CardError(
                f"{self.slug}: only 'antimony' model_format is supported for "
                f"direct text load (got {self.model_format!r})"
            )
        return self.model_path.read_text()

    def scenario(self, name: str) -> Scenario:
        for sc in self.scenarios:
            if sc.name == name:
                return sc
        raise KeyError(f"{self.slug}: no scenario named {name!r}")

    @property
    def steady_state_required(self) -> bool:
        """False only for a card that says why its runs need not settle."""
        return bool((self.steady_state or {}).get("required", True))

    @property
    def scenario_names(self) -> list[str]:
        return [sc.name for sc in self.scenarios]


# What each timed measure needs besides id/species/target/tol.
TIMED_MEASURES = {
    "max": (),
    "time_of_max": (),
    "value_at": ("at",),
    "fraction_of_max_at": ("at",),
    "time_rises_to": ("level",),
    "time_falls_to": ("level",),
    "time_above": ("level",),
}


def _timed(entry: dict, slug: str) -> dict[str, Any]:
    measure = _require(entry, "measure", slug)
    if measure not in TIMED_MEASURES:
        raise CardError(f"{slug}: unknown timed measure {measure!r} (have {sorted(TIMED_MEASURES)})")
    for key in ("id", "species"):
        _require(entry, key, slug)
    numbers = ("target", "tol", *TIMED_MEASURES[measure])
    unknown = set(entry) - {"id", "species", "measure", "log10", "after", *numbers}
    if unknown:
        raise CardError(f"{slug}: timed target {entry['id']!r} has unused keys {sorted(unknown)}")
    out = {**entry, **{k: float(_require(entry, k, slug)) for k in numbers}}
    if "after" in out:
        out["after"] = float(out["after"])
    return out


def _require(d: dict, key: str, slug: str) -> Any:
    if key not in d:
        raise CardError(f"{slug}: card.yaml missing required key {key!r}")
    return d[key]


STEADY_STATE_MODES = ("fixed_point", "periodic")
_STEADY_STATE_KEYS = {"rel_change_below", "mode", "period", "required", "reason"}


def period_steps(time: dict, period: float, slug: str = "card") -> int:
    """Output steps in one ``period``, for a run over ``time``.

    The periodic guard compares the last two cycles sample by sample, so the
    period must be a whole number of output steps and the run must hold at
    least two periods.
    """
    span = float(time["end"]) - float(time["start"])
    step = span / (int(time["n_points"]) - 1)
    steps = period / step
    if abs(steps - round(steps)) > 1e-6 * max(steps, 1.0) or round(steps) < 1:
        raise CardError(
            f"{slug}: steady_state.period {period:g} is {steps:.4g} output steps of "
            f"{step:g}; choose validation.time.n_points so that it is a whole number"
        )
    if span < 2 * period * (1 - 1e-9):
        raise CardError(
            f"{slug}: steady_state.period {period:g} needs a run of at least two "
            f"periods (validation.time spans {span:g})"
        )
    return int(round(steps))


def _steady_state(ss: Any, time: dict, slug: str) -> dict[str, Any] | None:
    """Check the ``validation.steady_state`` block; a typo must not pass silently."""
    if ss is None:
        return None
    if not isinstance(ss, dict):
        raise CardError(f"{slug}: validation.steady_state must be a mapping")
    unknown = set(ss) - _STEADY_STATE_KEYS
    if unknown:
        raise CardError(
            f"{slug}: validation.steady_state has unknown keys {sorted(unknown)} "
            f"(have {sorted(_STEADY_STATE_KEYS)})"
        )
    required = ss.get("required", True)
    if not isinstance(required, bool):
        raise CardError(f"{slug}: steady_state.required must be true or false")
    if not required:
        # The guard is waived, so nothing else in the block would be used.
        if not str(ss.get("reason") or "").strip():
            raise CardError(f"{slug}: steady_state.required: false needs a reason")
        unused = set(ss) - {"required", "reason"}
        if unused:
            raise CardError(
                f"{slug}: steady_state.required: false leaves {sorted(unused)} unused"
            )
        return ss
    if "reason" in ss:
        raise CardError(f"{slug}: steady_state.reason is only used with required: false")
    mode = ss.get("mode", "fixed_point")
    if mode not in STEADY_STATE_MODES:
        raise CardError(
            f"{slug}: unknown steady_state.mode {mode!r} (have {list(STEADY_STATE_MODES)})"
        )
    if "rel_change_below" in ss and not float(ss["rel_change_below"]) > 0:
        raise CardError(f"{slug}: steady_state.rel_change_below must be positive")
    if mode == "periodic":
        if "period" not in ss:
            raise CardError(
                f"{slug}: steady_state.mode periodic needs a period (in validation.time units)"
            )
        if not float(ss["period"]) > 0:
            raise CardError(f"{slug}: steady_state.period must be positive")
        period_steps(time, float(ss["period"]), slug)
    elif "period" in ss:
        raise CardError(f"{slug}: steady_state.period is only used with mode: periodic")
    return ss


def load_card(card_yaml: str | Path) -> ModelCard:
    """Parse and lightly validate a ``card.yaml`` into a :class:`ModelCard`."""
    card_yaml = Path(card_yaml)
    raw = yaml.safe_load(card_yaml.read_text()) or {}
    slug = raw.get("slug", card_yaml.parent.name)

    model = _require(raw, "model", slug)
    model_file = _require(model, "file", slug)
    model_format = model.get("format", "antimony")
    species = list(model.get("species", []))

    time = _require(raw, "validation", slug).get("time", {})
    for k in ("start", "end", "n_points"):
        if k not in time:
            raise CardError(f"{slug}: validation.time missing {k!r}")

    scenarios: list[Scenario] = []
    for sc in raw["validation"].get("scenarios", []):
        if "name" not in sc or "initials" not in sc or not ("expect" in sc or sc.get("timed")):
            raise CardError(
                f"{slug}: each scenario needs name/initials and expect or timed (got "
                f"{sorted(sc)})"
            )
        scenarios.append(
            Scenario(
                name=sc["name"],
                initials={k: float(v) for k, v in sc["initials"].items()},
                expect={
                    s: {"target": float(e["target"]), "tol": float(e["tol"])}
                    for s, e in (sc.get("expect") or {}).items()
                },
                description=sc.get("description", ""),
                timed=[_timed(t, slug) for t in sc.get("timed") or []],
            )
        )
    if not scenarios:
        raise CardError(f"{slug}: validation.scenarios is empty")

    th_raw = raw["validation"].get("threshold")
    threshold = (
        Threshold(
            variable=th_raw["variable"],
            between=[float(x) for x in th_raw["between"]],
            classify_by=th_raw["classify_by"],
        )
        if th_raw
        else None
    )

    model_path = card_yaml.parent / model_file
    if not model_path.exists():
        raise CardError(f"{slug}: model file not found: {model_path}")

    val = raw["validation"]
    steady_state = _steady_state(val.get("steady_state"), time, slug)
    if steady_state and not steady_state.get("required", True):
        # Waiving the guard must not let an end value be read mid-transient.
        if threshold or any(sc.expect or not sc.timed for sc in scenarios):
            raise CardError(
                f"{slug}: without a steady state, every scenario must use timed targets "
                "only (no expect, no threshold)"
            )
    oracle = val.get("oracle")
    if oracle and "file" in oracle:
        oracle_path = card_yaml.parent / oracle["file"]
        if not oracle_path.exists():
            raise CardError(f"{slug}: oracle file not found: {oracle_path}")

    return ModelCard(
        slug=slug,
        title=raw.get("title", slug),
        source=raw.get("source", {}),
        model_file=model_file,
        model_format=model_format,
        species=species,
        time=time,
        scenarios=scenarios,
        threshold=threshold,
        steady_state=steady_state,
        oracle=oracle,
        figures=list(raw.get("figures", [])),
        path=card_yaml.parent,
        raw=raw,
    )
