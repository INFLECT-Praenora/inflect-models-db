"""Run a model that has delayed terms: ``delay(state, tau)`` in its Antimony.

libroadrunner refuses such a model ("Unable to support delay differential
equations"), so :func:`inflect_models_db.run.run_model` sends it here instead.
The model file itself is what runs. Its text goes through Antimony's own parser
to SBML, libsbml reads the rate rules, and each ``delay(x, tau)`` becomes a
delayed value handed to a method-of-steps integrator built on scipy.

**The method.** The run is cut into pieces no longer than the smallest delay.
Inside one piece every delayed argument ``t - tau`` lies in an earlier piece or
in the past, so the piece is an ordinary differential equation with a known
forcing term, and scipy integrates it. Delayed values are read from the dense
output kept for the earlier pieces. Pieces start where the derivatives of the
solution jump: at the multiples of each delay and at their low-order sums.

**The past.** For ``t <= start`` every state has its initial value. Antimony
cannot say anything else.

**What a delay model may hold.** Species with rate rules, parameters, assignment
rules, arithmetic, powers and the smooth elementary functions. Everything else is
refused, not ignored: reactions, events, initial assignments, function
definitions, algebraic rules, boundary species, compartments of a size other
than 1, ``piecewise``, comparisons and explicit ``time`` (this integrator does
not locate the jumps they cause), a delay of anything but a state, and a delay
whose length is not a positive expression of parameters alone.
"""

from __future__ import annotations

import bisect
import dataclasses
import functools
import re
from typing import Callable

METHOD = "Radau"  # implicit, so that a stiff model does not stall
RTOL = 1e-9
ATOL = 1e-16
JUMP_ORDER = 8  # pieces also start at sums of up to this many delays
MAX_PIECES = 100_000

_DELAY_CALL = re.compile(r"\bdelay\s*\(")
_DELAY_SYMBOL = "http://www.sbml.org/sbml/symbols/delay"


class DelayModelError(ValueError):
    """The model holds something the delay runner does not handle."""


def _sbml(antimony_text: str) -> str:
    import antimony

    antimony.clearPreviousLoads()
    if antimony.loadAntimonyString(antimony_text) < 0:
        raise DelayModelError("Antimony: " + antimony.getLastError())
    return antimony.getSBMLString(antimony.getMainModuleName())


@functools.lru_cache(maxsize=64)
def has_delay(antimony_text: str) -> bool:
    """True if the model has a delayed term.

    Text without ``delay(`` is answered without parsing it, so an ordinary model
    costs one regular-expression search.
    """
    if not _DELAY_CALL.search(antimony_text):
        return False
    return _DELAY_SYMBOL in _sbml(antimony_text)


# ----------------------------------------------------------------------------
# From SBML mathematics to Python
# ----------------------------------------------------------------------------


class _Code:
    """Straight-line code for a set of expressions.

    Every operation becomes one assignment to a new local name, so a long sum
    does not nest, and an operation written twice is computed once. The source
    holds only names made here, indices and the operators below; no text of the
    model reaches it.
    """

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.names: dict[str, str] = {}
        self.constants: list[float] = []

    def constant(self, value: float) -> str:
        if value not in self.constants:
            self.constants.append(value)
        return f"c[{self.constants.index(value)}]"

    def let(self, expression: str) -> str:
        if expression not in self.names:
            self.names[expression] = f"v{len(self.names)}"
            self.lines.append(f"    {self.names[expression]} = {expression}")
        return self.names[expression]

    def function(self, arguments: str, results: list[str]) -> Callable:
        import numpy as np

        source = "\n".join(
            [f"def f({arguments}):", *self.lines, f"    return ({''.join(r + ', ' for r in results)})"]
        )
        scope = {
            "__builtins__": {},
            "exp": np.exp, "log": np.log, "log10": np.log10, "sqrt": np.sqrt, "abs_": np.abs,
            "sin": np.sin, "cos": np.cos, "tan": np.tan, "sinh": np.sinh, "cosh": np.cosh,
            "tanh": np.tanh, "arcsin": np.arcsin, "arccos": np.arccos, "arctan": np.arctan,
        }
        exec(compile(source, "<delay model>", "exec"), scope)  # noqa: S102 - see class docstring
        return scope["f"]


_FUNCTIONS = {
    "exp": "exp", "ln": "log", "abs": "abs_", "sin": "sin", "cos": "cos", "tan": "tan",
    "sinh": "sinh", "cosh": "cosh", "tanh": "tanh",
    "arcsin": "arcsin", "arccos": "arccos", "arctan": "arctan",
}
_CONSTANTS = {"pi": 3.141592653589793, "exponentiale": 2.718281828459045}


def _translate(node, code: _Code, name: Callable[[str], str], delayed: Callable) -> str:
    """Emit code for one libsbml syntax tree; return the name that holds its value.

    ``name(id)`` gives the code for a model symbol, ``delayed(state node, length
    node)`` the code for a delayed term. Either may refuse.

    The tree is read through libsbml's predicates and names, never through
    ``getType()``: when tellurium is imported after libsbml, that call returns
    an opaque object instead of a number (seen with python-libsbml 5.21.2 and
    tellurium 2.2.13).
    """
    import libsbml

    kids = [node.getChild(i) for i in range(node.getNumChildren())]
    url = node.getDefinitionURLString()

    def sub(k) -> str:
        return _translate(k, code, name, delayed)

    def refuse():
        return DelayModelError(f"not handled in a delay model: {libsbml.formulaToL3String(node)!r}")

    if node.isNumber():
        return code.constant(float(node.getValue()))
    if node.isOperator():
        sign = node.getCharacter()
        if sign in ("+", "*"):
            if not kids:
                return code.constant(0.0 if sign == "+" else 1.0)
            out = sub(kids[0])
            for k in kids[1:]:
                out = code.let(f"{out} {sign} {sub(k)}")
            return out
        if sign == "-" and len(kids) == 1:
            return code.let("-" + sub(kids[0]))
        if sign in ("-", "/") and len(kids) == 2:
            return code.let(f"{sub(kids[0])} {sign} {sub(kids[1])}")
        if sign == "^" and len(kids) == 2:
            return code.let(f"{sub(kids[0])} ** {sub(kids[1])}")
        raise refuse()
    if node.isName():
        if url.endswith("/time"):
            raise DelayModelError("a delay model may not use explicit time")
        if url:
            raise refuse()  # Avogadro's number
        return name(node.getName())
    if node.isConstant() and node.getName() in _CONSTANTS:
        return code.constant(_CONSTANTS[node.getName()])
    if node.isFunction():
        function = node.getName()
        if url:
            if url == _DELAY_SYMBOL and len(kids) == 2:
                return delayed(kids[0], kids[1])
            raise refuse()
        if function == "power" and len(kids) == 2:
            return code.let(f"{sub(kids[0])} ** {sub(kids[1])}")
        if function == "root" and len(kids) == 1:
            return code.let(f"sqrt({sub(kids[0])})")
        if function == "root" and len(kids) == 2:  # (degree, argument)
            inverse = code.let(f"{code.constant(1.0)} / {sub(kids[0])}")
            return code.let(f"{sub(kids[1])} ** {inverse}")
        if function == "log" and len(kids) == 1:
            return code.let(f"log10({sub(kids[0])})")
        if function == "log" and len(kids) == 2:  # (base, argument)
            top, bottom = code.let(f"log({sub(kids[1])})"), code.let(f"log({sub(kids[0])})")
            return code.let(f"{top} / {bottom}")
        if function in _FUNCTIONS and len(kids) == 1:
            return code.let(f"{_FUNCTIONS[function]}({sub(kids[0])})")
    raise refuse()


# ----------------------------------------------------------------------------
# The model
# ----------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class DelayModel:
    """A model read from Antimony, with its delayed terms kept apart.

    ``delays`` lists each distinct delayed term once, as ``(state, length)``
    with the length as the model writes it (``tau_I``). ``parameters`` excludes
    the symbols that an assignment rule defines, as the fidelity grade does.
    """

    states: list[str]
    initial: dict[str, float]
    parameters: dict[str, float]
    delays: list[tuple[str, str]]
    _rates: Callable = dataclasses.field(repr=False)
    _lengths: Callable = dataclasses.field(repr=False)
    _constants: tuple = dataclasses.field(repr=False)

    def _p(self, params: dict[str, float] | None):
        import numpy as np

        values = {**self.parameters, **(params or {})}
        return np.array([values[k] for k in self.parameters], dtype=float)

    def lengths(self, params: dict[str, float] | None = None) -> list[float]:
        """The length of every delay in ``delays``, at the given parameter values."""
        import numpy as np

        with np.errstate(all="ignore"):
            return [float(v) for v in self._lengths(self._p(params), self._constants)]

    def rates(self, states: dict[str, float], params: dict[str, float] | None,
              delayed: Callable[[str, float], float]) -> dict[str, float]:
        """Every rate at one point. ``delayed(state, length)`` supplies the
        value that state had ``length`` ago."""
        import numpy as np

        p = self._p(params)
        z = [delayed(s, tau) for (s, _), tau in zip(self.delays, self.lengths(params))]
        y = np.array([states[s] for s in self.states], dtype=float)
        with np.errstate(all="ignore"):
            out = self._rates(y, p, np.array(z, dtype=float), self._constants)
        return {s: float(v) for s, v in zip(self.states, out)}


def _refuse_extras(model) -> None:
    for what, n in [
        ("reactions", model.getNumReactions()),
        ("events", model.getNumEvents()),
        ("initial assignments", model.getNumInitialAssignments()),
        ("function definitions", model.getNumFunctionDefinitions()),
    ]:
        if n:
            raise DelayModelError(f"a delay model may not hold {what} (found {n})")
    for c in model.getListOfCompartments():
        if c.isSetSize() and c.getSize() != 1.0:
            raise DelayModelError(f"compartment {c.getId()} has size {c.getSize()!r}, not 1")


@functools.lru_cache(maxsize=64)
def read(antimony_text: str) -> DelayModel:
    """Parse the Antimony text of a model made of rate rules, with or without delays."""
    import libsbml
    import numpy as np

    model = libsbml.readSBMLFromString(_sbml(antimony_text)).getModel()
    _refuse_extras(model)

    rate, assigned = {}, {}
    for rule in model.getListOfRules():
        if rule.isRate():
            rate[rule.getVariable()] = rule.getMath()
        elif rule.isAssignment():
            assigned[rule.getVariable()] = rule.getMath()
        else:
            raise DelayModelError("a delay model may not hold an algebraic rule")

    states, initial = [], {}
    for s in model.getListOfSpecies():
        sid = s.getId()
        if sid in assigned:
            continue  # a derived quantity, not a state
        if s.getBoundaryCondition() or s.getConstant():
            raise DelayModelError(f"species {sid} is a boundary or constant species")
        if s.isSetInitialConcentration():
            initial[sid] = s.getInitialConcentration()
        elif s.isSetInitialAmount():
            initial[sid] = s.getInitialAmount()
        else:
            raise DelayModelError(f"species {sid} has no initial value")
        states.append(sid)
    for v in rate:
        if v not in initial:
            raise DelayModelError(f"rate rule on {v}, which is not a species")

    parameters = {}
    for p in model.getListOfParameters():
        if p.getId() in assigned:
            continue
        if not p.isSetValue():
            raise DelayModelError(f"parameter {p.getId()} has no value")
        parameters[p.getId()] = p.getValue()
    index_y = {s: i for i, s in enumerate(states)}
    index_p = {k: i for i, k in enumerate(parameters)}

    # Delay lengths: parameters and numbers only.
    lengths = _Code()

    def length_name(sid: str) -> str:
        if sid not in index_p:
            raise DelayModelError(
                f"the length of a delay depends on {sid}, which is not a parameter"
            )
        return f"p[{index_p[sid]}]"

    def no_delay(*_):
        raise DelayModelError("a delay inside the length of a delay")

    code = _Code()
    code.constants = lengths.constants  # one table of numbers for both functions
    delays: list[tuple[str, str]] = []
    length_results: list[str] = []
    building: list[str] = []
    built: dict[str, str] = {}

    def name(sid: str) -> str:
        if sid in index_y:
            return f"y[{index_y[sid]}]"
        if sid in index_p:
            return f"p[{index_p[sid]}]"
        if sid in assigned:
            if sid in building:
                raise DelayModelError(f"assignment rules refer to one another in a loop: {sid}")
            if sid not in built:
                building.append(sid)
                built[sid] = _translate(assigned[sid], code, name, delayed)
                building.pop()
            return built[sid]
        raise DelayModelError(f"symbol {sid} is not a state, a parameter or an assignment rule")

    def delayed(what, length) -> str:
        if not what.isName() or what.getDefinitionURLString() or what.getName() not in index_y:
            raise DelayModelError(
                f"delay of {libsbml.formulaToL3String(what)!r}, which is not a state"
            )
        key = (what.getName(), libsbml.formulaToL3String(length))
        if key not in delays:
            delays.append(key)
            length_results.append(_translate(length, lengths, length_name, no_delay))
        return f"z[{delays.index(key)}]"

    zero = code.constant(0.0)
    results = [
        _translate(rate[s], code, name, delayed) if s in rate else zero for s in states
    ]

    out = DelayModel(
        states=states,
        initial=initial,
        parameters=parameters,
        delays=delays,
        _rates=code.function("y, p, z, c", results),
        _lengths=lengths.function("p, c", length_results),
        _constants=tuple(np.float64(v) for v in code.constants),
    )
    bad = [f"{s} by {t} = {v!r}" for (s, t), v in zip(delays, out.lengths()) if not v > 0]
    if bad:
        raise DelayModelError(f"a delay that is not positive: {'; '.join(bad)}")
    return out


# ----------------------------------------------------------------------------
# Method of steps
# ----------------------------------------------------------------------------


def breakpoints(start: float, end: float, delays: list[float], order: int = JUMP_ORDER) -> list[float]:
    """Where the pieces start and end.

    A jump in a derivative at ``start`` reappears, one derivative higher, a delay
    later. So the pieces are cut at every multiple of every delay, and at the sums
    of up to ``order`` delays. No piece is longer than the smallest delay.
    """
    span = end - start
    delays = sorted(set(delays))
    if span / delays[0] > MAX_PIECES:
        raise DelayModelError(
            f"a delay of {delays[0]:g} over a run of {span:g} needs more than {MAX_PIECES} pieces"
        )
    offsets = {0.0}
    for d in delays:
        offsets.update(k * d for k in range(1, int(span / d) + 1))
    level = {0.0}
    for _ in range(order):
        level = set({round(x + d, 12): x + d for x in level for d in delays if x + d < span}.values())
        offsets.update(level)
    out: list[float] = []
    for x in sorted(o for o in offsets if o < span):
        if out and x - out[-1] < 1e-10 * max(1.0, span):
            continue  # the same point reached by two sums
        out.append(x)
    if span - out[-1] < 1e-10 * max(1.0, span) and len(out) > 1:
        out.pop()
    return [start + x for x in out] + [end]


class _Past:
    """The initial values for ``t <= start``, then the dense output of every finished piece."""

    def __init__(self, start: float, y0) -> None:
        self.start, self.y0 = start, y0
        self.starts: list[float] = []
        self.pieces: list = []
        self.end = start

    def add(self, a: float, b: float, piece) -> None:
        self.starts.append(a)
        self.pieces.append(piece)
        self.end = b

    def at(self, t: float):
        if t <= self.start or not self.pieces:
            return self.y0
        if t - self.end > 1e-9 * max(1.0, abs(self.end)):
            raise RuntimeError(f"delayed argument {t!r} lies beyond the solution so far ({self.end!r})")
        return self.pieces[bisect.bisect_right(self.starts, t) - 1](t)


def integrate(model: DelayModel, start: float, end: float,
              method: str = METHOD, rtol: float = RTOL, atol: float = ATOL) -> _Past:
    """Integrate the model over ``[start, end]``; the result gives the state at any time in it."""
    import numpy as np
    from scipy.integrate import solve_ivp

    y0 = np.array([model.initial[s] for s in model.states], dtype=float)
    p, c = model._p(None), model._constants
    taus = model.lengths()
    where = [model.states.index(s) for s, _ in model.delays]
    past = _Past(float(start), y0)
    seen: dict = {"t": None, "z": None}

    def fun(t, y):
        if t != seen["t"]:  # a finite-difference Jacobian asks many times at one t
            seen["t"] = t
            seen["z"] = np.array([past.at(t - tau)[i] for i, tau in zip(where, taus)], dtype=float)
        return np.array(model._rates(y, p, seen["z"], c), dtype=float)

    cuts = breakpoints(float(start), float(end), taus) if taus else [float(start), float(end)]
    y, first = y0, None
    with np.errstate(all="ignore"):  # a trial step may leave the domain of a power; scipy rejects it
        for a, b in zip(cuts[:-1], cuts[1:]):
            options = {"method": method, "rtol": rtol, "atol": atol, "dense_output": True}
            if first is not None:
                options["first_step"] = min(first, b - a)
            piece = solve_ivp(fun, (a, b), y, **options)
            if not piece.success:
                raise RuntimeError(f"{method} failed between {a:g} and {b:g}: {piece.message}")
            past.add(a, b, piece.sol)
            y = piece.y[:, -1]
            h = np.diff(piece.t)
            # Carry the step size over the cut; the last step of a piece is cut short by its end.
            first = float(h[-2]) if len(h) > 1 else float(max(h[-1], first or 0.0))
    return past


def solve(antimony_text: str, start: float, end: float, n_points: int) -> tuple[list[float], dict[str, list[float]]]:
    """Run a delay model; return the output times and the series of every state."""
    import numpy as np

    model = read(antimony_text)
    past = integrate(model, start, end)
    times = np.linspace(float(start), float(end), int(n_points))
    values = np.array([past.at(t) for t in times], dtype=float)
    return (
        [float(t) for t in times],
        {s: [float(v) for v in values[:, i]] for i, s in enumerate(model.states)},
    )
