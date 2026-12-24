# `card.yaml` schema

Every model is driven by its card. The loader
(`inflect_models_db.card.load_card`) validates the required structure.

```yaml
slug: <firstauthor>-<year>-<topic>     # must match the folder name
title: <human title>

source:                                 # at least one id is required
  authors: "<names>"
  year: <int>
  title: <paper title>
  journal: <journal>
  doi: <doi>
  pubmed: "<id>"
  biomodels: <BIOMDxxxxxxxxxxx>

model:
  file: model.ant
  format: antimony                      # 'antimony' (text-loaded) — SBML also runs via viva-tellurium
  species: [P, Nstar, D, C_A]           # floating-species ids the card watches
  state_meaning: {P: Pathogen, ...}     # optional, documentation only
  provenance: >                         # where the equations/parameters came from

validation:
  description: >                        # what published result this reproduces
  time: {start: 0, end: 500, n_points: 501, units: hours}

  scenarios:                            # >= 1 required
    - name: <scenario>
      description: >
      initials: {P: 0.5, ...}           # initial-condition overrides for this run
      expect:                           # steady-state target per watched species
        P: {target: 0.0, tol: 0.01}
        ...
      timed:                            # published values read during the run
        - {id: peak-titer, species: V, measure: max, log10: true, target: 4.92, tol: 0.02}
        - {id: day-8, species: V, measure: value_at, at: 8, target: 0.65, tol: 0.05}

  threshold:                            # optional: a published bifurcation
    variable: P                         # control variable (swept via initials)
    between: [1.0, 1.2]                 # the boundary lies in this bracket
    classify_by: {variable: D, healthy_below: 1.0}

  steady_state:                         # optional settling guard (recommended)
    rel_change_below: 1.0e-3            # largest relative change allowed (default 1e-3)
    mode: fixed_point                   # fixed_point (default) or periodic
    # period: 24                        # with mode: periodic, in validation.time units

  oracle:                              # optional independent full-trajectory check
    kind: sbml                          # simulate this encoding via tellurium directly
    file: reference/BIOMD0000000714.xml # and compare the extracted model to it
    nrmse_below: 1.0e-3                 # per-species NRMSE must stay below this

figures:                                # optional; default is one 'outcomes' grid
  - name: outcomes
    kind: outcome-scenarios
    file: figures/outcomes.png
    caption: >
```

## Semantics

- **scenario / expect** — each scenario is run over `validation.time`; the final
  value of each `expect` species must be within `tol` of `target`. These are the
  published steady states.
- **timed** — each entry measures one species during the run and must be within
  `tol` of `target`. Use it for what a paper reports before the system settles.
  A scenario needs `expect`, `timed`, or both. An undefined measure (a level never
  reached, a time outside the run) fails. The convergence guard still applies to
  the run as a whole.

  | `measure` | Value | Also needs |
  |---|---|---|
  | `max` | largest value | |
  | `time_of_max` | when it occurs | |
  | `value_at` | value at a time | `at` |
  | `fraction_of_max_at` | value at a time, divided by the largest value | `at` |
  | `time_rises_to` | first rise through a level | `level` |
  | `time_falls_to` | first fall through a level after the maximum | `level` |
  | `time_above` | time between those two crossings | `level` |

  `log10: true` compares `max` and `value_at` on a log10 scale. `after: t` ignores
  everything before `t`, e.g. to find a second peak.
- **threshold** — the model is run at `between[0]` and `between[1]` (overriding
  `variable`); the outcome is classified by `classify_by` (healthy iff the
  readout variable's final value is `< healthy_below`). The check passes when the
  low value is healthy and the high value is not — i.e. the boundary is bracketed.
- **steady_state** — after each scenario runs, the largest relative change of any
  species must be `<= rel_change_below`. Guards against reading targets before
  the system has settled. What "change" means depends on `mode`:
  - `fixed_point` (default): the spread across the final 10% of the trajectory.
  - `periodic`: for models that oscillate by design (circadian, HPA) and never
    reach a fixed point. The last cycle is compared with the one before it,
    sample by sample, `period` apart. A rhythm that is still drifting, growing
    or decaying fails, and so does a model that does not repeat at that period.
    `period` is required, must be a whole number of output steps (choose
    `time.n_points` accordingly, e.g. 2400 h with 1001 points gives 10 steps per
    24 h), and the run must hold at least two periods.

  Both are relative to each species' largest value over the run. A non-finite
  trajectory fails in either mode. An unknown key or mode is a card error.
- **oracle** — an independent reference encoding (a deposited SBML). Validation
  simulates it directly with tellurium (a different path from the repo's
  Antimony) using each scenario's initials, and requires per-species
  `NRMSE < nrmse_below` over the whole trajectory. Use when the model is
  deposited in BioModels or similar.
- **figures** — `reproduce_figures` renders one panel per declared species, one
  line per scenario, to the given file.

## Models with delays

A model whose Antimony has a delayed term, `delay(state, tau)`, is a delay
differential equation. libroadrunner refuses to load one, so `run_model` runs it
in `inflect_models_db.delay` instead. The card needs nothing extra: scenarios,
`timed` targets, the settling guard, `validate`, `grade` and `reproduce` work as
for any model.

- **How it runs.** The run is cut into pieces no longer than the smallest delay.
  Inside a piece every delayed value is already known, so scipy integrates an
  ordinary differential equation (Radau, relative tolerance 1e-9, absolute
  tolerance 1e-16). Pieces start at the multiples of each delay and at the sums
  of up to eight delays, where the derivatives of the solution jump.
- **The past.** Before `time.start` every state has its initial value. Antimony
  cannot say anything else. Say so, with its source, under `history` in
  `extraction.yaml`.
- **What the model may hold.** Species with rate rules, parameters, assignment
  rules, arithmetic, powers, `exp`, `ln`, `log`, `sqrt`, `abs` and the
  trigonometric and hyperbolic functions. The runner refuses, with an error,
  reactions, events, initial assignments, function definitions, boundary species,
  a compartment of a size other than 1, `piecewise`, comparisons, explicit `time`,
  a delay of anything but a state, and a delay whose length is not a positive
  expression of parameters alone.
- **No composite.** The process-bigraph process is libroadrunner, so a delay model
  has no composite: `inflect-models composites` says so, `register_all` leaves it
  out, and `run_as_module` raises `NotImplementedError`.
- **No oracle.** An `oracle` is simulated by libroadrunner, so it cannot hold a
  delay.
