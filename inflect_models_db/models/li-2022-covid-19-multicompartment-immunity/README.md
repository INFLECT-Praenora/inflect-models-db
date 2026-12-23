# Li 2022: multicompartment model of the immune response to SARS-CoV-2

A 109-equation ODE model of a SARS-CoV-2 infection and the immune response to
it in four compartments: draining lymph nodes (1), peripheral blood (2), lungs
(3) and distant lymph nodes with the spleen (4). Virus, bacteria and epithelial
cells live in the lungs; immune cells are made, activated and moved between the
compartments; ten cytokines and immunoglobulin are tracked in each. The paper
gives parameter sets for four typical patients, from mild/moderate to critically
ill non-survivors, and uses the model to ask why patients differ.

| | |
|---|---|
| **State** | 109 variables. Lungs only: `V` virus, `Bac` bacteria, `H`, `I`, `D` healthy, infected and dead epithelial cells, `Mphi_3` macrophages. Per compartment (suffix `_1` to `_4`, not every cell in every compartment): naive and effector T and B cells (`CD4nT`, `CD8nT`, `nB`, `Th1`, `Th2`, `Th17`, `iTreg`, `CTL`, `ASC`), lymphocytes not specific for the virus (`nsnT`, `nsnB`, `nsT`, `nsB`), `NK`, `Neut`, `Mono`, dendritic cells `DCV`, `DCBac`, suppressor cells `MMDSC`, `GMDSC`, `Ig`, and `IFNg`, `IL2`, `IL4`, `IL6`, `IL10`, `TGFb`, `TNFa`, `IFNI` |
| **Outputs** | `e_innate`, `e_adaptive`, `e_kill`, `e_clear`, `e_total`: immune strengths (main text, section 2.3) · `L_1` to `L_4`, `M_c`, `N_c`: lymphocyte, monocyte-lineage and neutrophil totals per compartment |
| **Units** | cells and virus 1e9/L · cytokines pg/mL · immunoglobulin ug/mL · time days |
| **Source** | Li et al., *Heliyon* 8(5): e09488, 2022 · [DOI](https://doi.org/10.1016/j.heliyon.2022.e09488) · CC BY-NC-ND 4.0 |
| **Origin / conversion** | CONSTRUCTED / FROM_EQUATIONS: written from Supplementary Section II and Tables S2 and S3. The article publishes no model file or code. Not in BioModels |
| **Model file** | [`model.ant`](./model.ant) (Antimony, rate-rule form), mild/moderate parameter set |
| **Extraction** | [`extraction.yaml`](./extraction.yaml): every equation, the 231 parameters and 109 starting values with their place in the paper, and the sets of the three other patient types and of Fig 4 |

## What is in the model

The equations are those of Supplementary Section II. `model.ant` holds the set
of Table S3, which is the mild/moderate patient; the severe and the two
critically ill types change 8 or 10 parameters (Table S2: the activation
threshold `K_I`, the pools of naive specific T and B cells, CTL killing, and
for non-survivors the killing of bacteria) and are scenarios in `card.yaml`.
A run starts with 0.01e9/L virus in the lungs and lasts 28 days.

## Published results reproduced

The paper prints no numbers for single runs, but Supplementary Figures S3 to S7
are vector graphics: every curve can be read exactly. Each of the 368 drawn
curves (92 panels, four patient types) was compared with the model as a whole
curve; the check is the largest distance between the two in pixels, the margin
half the stroke thickness (1.333 px).

- Figures S3 to S6 (cells and cytokines in the four compartments): all 352
  curves pass; the largest distance is 0.36 px, the median 0.12 px.
- Figure S7 (virus, epithelium, bacteria): 10 of 16 pass; see below.
- Fig 4a and 4e of the article, measured on the image: the 8 curves of the
  immune strengths and the 3 curves of the MDSC runs pass within 0.67 px.
- Seven of nine qualitative statements hold: lymphopenia is transient in
  mild/moderate patients and continuous in non-survivors, immune strengths are
  ordered as the paper says, IL-6 rises with the bacterial load, and more MDSCs
  leave fewer lymphocytes.
- 417 checks in all: 399 pass, 15 fail, 3 not scored ([`checks.json`](./checks.json)).

![validation](./figures/validation.png)

## Where the paper disagrees with itself

- **Figure S7 against Figure S10 (9 failed checks).** For severe and critically
  ill patients Figure S7 draws the viral load 6 to 12% above the model at its
  peak (3.8 to 15.5 px) and the infected cells 1.6 to 3.8 px off. Figure S10
  shows the same viral load, normalised, and there the model agrees within
  0.13 px; the curves of Figure S7 scaled the same way are 2.3 to 3.2 px from
  those of Figure S10. The two figures do not come from the same run. The model
  follows Figure S10 and Figures S3 to S6.
- **Fig 4d (5 failed checks, 3 not scored).** Caption and text say the bacterial
  growth rate `h_1` was changed on the parameters of critically ill survivors.
  With that set the model is 45 and 93 px from the curves for `h_1` = 5 and 80,
  and shows no second IL-6 peak for `h_1` = 5. With the non-survivor set it is
  within 0.8 px of all three curves. The panel was drawn with the non-survivor
  set. Those runs are in the card for information and are not scored.
- **Starting values (1 failed check).** Section III says the run starts from the
  steady state before infection. The first points of the paper's own curves are
  not one: without virus, IL-6 rises by 26 to 29% and IFN-gamma by 16% within a
  day, and the naive specific cells fall by 6% in two weeks. The model starts
  where the paper's curves start.
- **Misprints.** Fourteen right-hand sides differ from the print: a wrong
  heading, rates and constants that Table S3 does not hold, a volume ratio, a
  missing factor and a sign. `extraction.yaml` lists each with the reason.

## What the paper does not print

- **Five constants.** The volumes of a monocyte, lymphocyte, neutrophil and
  epithelial cell, which the correction factor gamma needs, and the rate at
  which NK cells secrete IL-6. They were recovered from the paper's curves: the
  fit gives spheres of 18, 15, 12 and 13 um diameter (to 0.05 um) and a rate
  of zero. One micrometre more or less moves the model off the curves.
- **Starting values.** Read off the first point of each curve of Figures S3 to S7
  ([`reference/starting_values.csv`](./reference/starting_values.csv)).
- The checks above therefore test the 109 equations and the 225 printed
  values, not these five constants or the starting values, which were taken
  from the same curves.

## Limits

- `inflect-models validate` reports the settling guard as failed for all ten
  scenarios (the state still changes by 6.3 to 28% of its largest value over
  the last 2.8 days). That is correct: the paper's results are the course of
  the infection over 28 days, not a state the model settles into. All 18 targets of the card pass.
- Tellurium and COPASI agree within 5e-05 (relative) on all 109 states for the
  four patient types.
- Not covered: the sensitivity analysis and the random populations (Figs S8, S9,
  S14), the maps of `K` and `K_I` (Fig 5, S12), accumulated proliferation and
  the pseudopotential (Figs S11, S13). Fig 2, 3 and 4b-c show the four runs
  again and were not measured a second time.
- The virus cannot die out in these equations. In the mild/moderate run it falls
  to 0.0027e9/L on day 19.9 and then grows again, to 1.35e9/L on day 28
  (the severe run turns on day 23.1). On the paper's linear axis that is a
  hundredth of a pixel, so Figure S7 neither shows it nor rules it out.
- The "Neut" and "Mono" panels of the paper are read as neutrophils plus G-MDSC
  and monocytes plus M-MDSC; the paper does not say so.
- Licence: the article is CC BY-NC-ND 4.0. This folder holds no passage and no
  figure of it; the reference data are measurements, one row per curve. Whether
  the model file can be passed on under this repository's licence is not
  settled ([`LICENCE.md`](./LICENCE.md)).

## Validate / reproduce

```bash
inflect-models validate li-2022-covid-19-multicompartment-immunity
inflect-models grade li-2022-covid-19-multicompartment-immunity
```

Targets live in [`card.yaml`](./card.yaml); the measurements behind them in
[`reference/`](./reference/README.md).
