# Reference data

Everything here was measured in this project on the figures of the article and its
supplement. The figures themselves, and the points of their curves, are not part of
this folder: the article is published under CC BY-NC-ND 4.0. Each file holds one
row of results per drawn curve, enough to check the scoring; the method below
says how to measure the curves again from the published files.

- **`drawn_curves.csv`**: the 368 curves of Supplementary Figures S3 to S7
  (92 panels, four patient types): first, highest and last drawn value, and the
  distance of the model curve from the drawn curve.
- **`starting_values.csv`**: the first point of every drawn curve, and the value
  the model starts from.
- **`single_values.csv`**: the 23 single values scored; 18 of them are the
  timed targets of `card.yaml`.
- **`figure4_curves.csv`**, **`figure4_axis_calibration.csv`**: the curves of
  Fig 4a, 4d and 4e, measured on the article's image.

## Supplementary Figures S3 to S7 (vector graphics)

- The supplement (`mmc1.docx`) holds these figures as SVG files written by
  matplotlib. Every curve is a path with its vertices in the file, so no pixel has
  to be located: a vertex is known to about 0.001 SVG units.
- Axes: the time axis from the positions of the ticks at days 0 and 28, the value
  axis from two labelled ticks of the panel. One SVG unit is a point; at 96 px
  per inch that is 1.3333 px. The curves are drawn 2 units = 2.667 px wide, so
  the margin (half the stroke thickness) is 1.333 px.
- The vertices lie on a grid of 0.1 day from day 0 to day 27.9, within
  0.0002 day: the output step of the authors' run. matplotlib leaves out vertices
  that lie close to a straight line (its path simplification), so a curve has
  3 to 84 vertices and the drawn line can depart from the full curve by
  a fraction of a pixel; the median distance of the model from a drawn line is
  0.12 px.
- The check: the model is run with the same output step, drawn as a line through
  its points over the same days, and the largest distance between the two lines
  is taken, measured both ways (from every point of the drawn line to the model
  line and back), in pixels. `vertical_difference_px` is the difference at the
  drawn vertices alone; it is given for information.
- Panels that show a sum: `ns` is the sum of the naive and effector lymphocytes
  that are not specific for SARS-CoV-2 (four variables; two in the lungs), `MDSC`
  the sum of M-MDSC and G-MDSC. `Neut` and `Mono` (Figures S3 and S5) follow
  neutrophils plus G-MDSC and monocytes plus M-MDSC. The paper does not say this.
  It was found on the curves: with neutrophils or monocytes alone the model is
  off these curves, with the sums it is on them, and the cells that the
  neutrophil and monocyte equations give up to MDSC are the cells the MDSC
  equations gain.

## What the curves gave beyond the checks

- **Starting values.** The supplement prints none. Variables drawn on their own
  start at the first point of their curve; `starting_values.csv` has them all.
  The first points are the same for the four patient types except for the naive
  specific T and B cells, which start at 0.9 K in the lymph nodes.
- **Cell volumes.** The correction factor gamma needs the volume of a monocyte,
  lymphocyte, neutrophil and epithelial cell, which the paper does not print. A
  least-squares fit of the four volumes to all 368 curves gave spheres of
  17.99, 15.01, 12.04 and 12.99 um; 18, 15, 12 and 13 um are used. With them
  gamma in the lungs is 1.265 at the start. With any one diameter changed by
  1 um, 57 to 341 of the 368 curves stay within the margin, against 362 with
  the values used.
- These five constants (with the NK secretion rate of IL-6, fitted as zero)
  were chosen to agree with the curves, so the curves do not test them. The
  curves test the 109 equations and the 225 values the paper prints: four
  constants cannot place 368 curves of different variables within a
  quarter of a pixel unless the rest is right.

## Figure S7 and Figure S10

Figure S10 shows the runs again over 30 days, each quantity divided by its
largest value over the four patient types (no value axis; not scored). Model
against Figure S10: viral load within 0.04, 0.09, 0.12 and 0.13 px (mild/moderate
to non-survivor), bacterial load within 0.04 px, adaptive immune strength within
0.05 px. The viral load curves of Figure S7, scaled the same way, are 0.37,
2.28, 3.21 and 2.93 px from those of Figure S10. For the three more severe types
Figure S7 was not drawn from the run that gave Figure S10 and Figures S3 to S6.

## Fig 4 of the article (image, 745 x 707 px)

- Axes: a straight line through the centres of the tick marks, which point into
  the plot and are two pixels long (`figure4_axis_calibration.csv`; residuals at
  most 0.08 px). In panels d and e the time axis runs from the left frame line
  (day 0) to the right frame line (day 28): the ticks of days 7, 14 and 21 of
  panel e confirm it within 0.04 px; in panel d the curves cover those ticks, so
  its frame lines alone are used. In panel d the tick of 0 is the bottom frame
  line and is not used; in panel e the ticks of 20, 25 and 30 are used.
- A curve is the set of pixels of its colour inside the frame, outside the inset
  and the legend. It is cut column by column where it runs flat and row by row
  where it runs steep; the centre of a cut is the colour-weighted mean of its
  pixels. Cuts within 2 px of the end of a dash, or within 2 px of another curve,
  are left out.
- Stroke thickness: edge to edge at half height of the colour profile across the
  stroke, corrected for the slope of the stroke, median over all cuts of the curve: 3.0 to 3.3 px for the dashed and
  dash-dot curves, 2.6 to 2.8 px for the solid green curve. Margin: one
  thickness for dashed lines, half for solid lines.
- The check: the largest distance of a centre point from the model curve drawn
  in pixel coordinates.
- Panel d: caption and text name the parameters of critically ill survivors.
  The curves are those of the non-survivor set (`non_survivor_set_px`).
