# Zhou 2023 — SARS-CoV-2 infection and cooperative immune response

A 32-equation ODE model of a SARS-CoV-2 infection of the lung and the immune
response to it: virus and epithelial cells, innate cells, CD4+ and CD8+ T cell
subsets, germinal centre B cells and antibody, and six cytokines. The paper
samples its parameters to get four typical courses ("modes"), from rapid
clearance (Mode 1) to persistent infection (Mode 4), and uses the model to study
vaccine protection.

| | |
|---|---|
| **State** | 32 variables: `nCoV` virus · `If`, `H`, `D` infected, healthy and damaged cells · `APCl`, `APCu`, `NK`, `Neut` · `CD4Tn`, `CD4Ta`, `Th1`, `Th2`, `Th17`, `Tfh`, `Trega`, `Tregr`, `CD4Tm` · `CD8Tn`, `CD8Ta`, `CTL`, `CD8Tm` · `BGC`, `PB`, `Bm`, `Ab`, affinity `A` · `IL2`, `IL4`, `IL6`, `IL10`, `TNF`, `IFNg` |
| **Outputs** | `eps_i`, `eps_a`: innate and adaptive immune efficacy (S1 Text section 2.2) |
| **Units** | cells and virus 1e6/mL · cytokines pg/mL · antibody ug/mL · time days |
| **Source** | Zhou et al., *PLOS Comput. Biol.* 19(9): e1011383, 2023 · [DOI](https://doi.org/10.1371/journal.pcbi.1011383) · CC BY 4.0 |
| **Origin / conversion** | CONSTRUCTED / FROM_EQUATIONS: written from S1 Text Eqs 1-32 and S2, S3 and S5 Tables. Not in BioModels |
| **Model file** | [`model.ant`](./model.ant) (Antimony, rate-rule form), Mode 3 parameter set |
| **Extraction** | [`extraction.yaml`](./extraction.yaml): every equation, the 158 parameters and the starting values with their place in the paper, and the Mode 1, 2 and 4 sets |

## What is in the model

The equations are those of S1 Text section 2.4 without the treatment terms the
paper prints in red (antiviral drug, monoclonal antibody, interferon,
glucocorticoid). `model.ant` holds the Mode 3 geometric mean parameter set of
S5 Table, the set the paper analyses as a single case; the Mode 1, 2 and 4 sets
are scenarios in `card.yaml` (52 parameters and the two naive T cell pools
differ). The run is a primary infection: 1e4 virions/mL at day 0, no immune
memory, every other variable at its steady state.

## Published results reproduced

The paper prints no numbers for single runs. The model was compared with the
grey dashed "Primary Infection" curves of Fig 3B (Mode 3) and S21 Fig A
(Modes 1 to 4): log10 viral load, IL-6, `eps_i` and `eps_a` over 25 days. Each
dash of each drawn curve was located in pixels on the figure image and its
distance from the model curve measured; the margin is half the stroke thickness
(1.93 px on Fig 3B, 1 px on S21 Fig A).

- All 19 measurable curves pass; the largest distance is 0.83 px.
- Each set meets the definition of its mode (S4 Table): highest IL-6 947, 1677,
  2445 and 2931 pg/mL for Modes 1 to 4; virus cleared by day 50 in Modes 1 to 3
  and still at 2.8e9/mL in Mode 4.
- 54 checks in all: 49 pass, 4 fail, 1 not scored ([`checks.json`](./checks.json)).

![validation](./figures/validation.png)

## Where the paper disagrees with itself

- **Starting values (the 4 failed checks).** S3 Table prints 1, 1, 30 and 30 for
  unloaded APC, resting Treg, IL-4 and IL-10. The printed parameters do not hold
  these steady, while S1 Text section 4.1 says the run starts at the steady
  state. The model uses the steady states 0.02, 0.02, 10 and 22. With them it
  lies within 0.83 px of the curves of Fig 3B; with the S3 Table values it misses
  them by up to 20 px.
- Eq. 26 is printed without the basal IL-2 production that S2 and S3 Tables
  imply; it is included. Eqs. 13 and 14 print a treatment term in black; it is
  left out. S2 Table and S5 Table differ in `d_Bm` and `K_GC`; S5 Table is used.

`extraction.yaml` lists all of these under `notes`.

## Limits

- `inflect-models validate` reports the settling guard as failed for the four
  infection scenarios. That is correct: on day 50 the state is still changing
  (memory cells decay over years) and the paper reports nothing later. All 24
  targets of the card pass.
- Not covered: vaccination and reinfection, the sampled populations of Fig 2,
  variants, treatments, and the SARS and influenza A parameter sets.
- The authors' code (github.com/John-king-zhou/COVID) states no licence. It was
  read as a cross-check only (its equations equal these within 1e-13) and
  nothing from it is in this folder.

## Validate / reproduce

```bash
inflect-models validate zhou-2023-covid-19-immune-protection
inflect-models grade zhou-2023-covid-19-immune-protection
```

Targets live in [`card.yaml`](./card.yaml); the pixel measurements behind them
in [`reference/`](./reference/README.md).
