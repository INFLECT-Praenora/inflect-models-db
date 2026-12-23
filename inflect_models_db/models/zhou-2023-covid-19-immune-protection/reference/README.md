# Reference data

Everything here was measured in this project on the figure images of the article
(Fig 3 of the main text, 1500 x 1480 px JPEG; S21 Fig, 1271 x 673 px PNG, both as
embedded in the published PDF files). The images themselves are not part of this folder.

- **`primary_infection_dashes.csv`**: the centre of every dash of the grey dashed
  "Primary Infection" curves of Fig 3B (Mode 3) and S21 Fig A (Modes 1 to 4), in
  pixels and in axis units, with its distance from the model curve.
- **`axis_calibration.csv`**: where the axes of each panel sit in the image.
- **`figure_readings.csv`**: the twelve values that `card.yaml` asserts as timed
  targets, each read on one pixel column or row of one dash.

## How the figures were measured

- Time axis: day 0 and day 25 are the centres of the left and right frame lines;
  the tick marks of days 10 and 20 fall at 40.0% and 80.0% of that span within
  0.2 px.
- Value axis: a straight line through the centres of the labelled tick marks.
  Fig 3B: the tick of -3 in panel 1 is seen at row 248.47 against 248.22
  from the ticks of 3 and 0. In panels 3 and 4 of Fig 3B the tick of 0 lies under
  a curve, so its row is taken from the printed label "0": in panels 1 and 2 the
  centre of that label sits 0.574 and 0.496 px below its tick. In panel 3 the
  label "1" is at the top frame line (label centre 71.48, frame 71.31).
  S21 Fig A: the tick lines are straight within 0.10 px; in the third column the
  value 4 is the top frame line.
- A dash is a connected group of grey pixels inside the frame. Its centre is the
  ink-weighted mean of its pixels; its distance from the model is the mean signed
  distance of its pixels from the model curve drawn in pixel coordinates.
- Stroke thickness: Fig 3B 3.86 px (ink area of a whole dash on white
  divided by its length), S21 Fig A 1.97 to 2.16 px (ink summed across the
  legend sample). Margin: half the thickness, 1.93 px for Fig 3B, and the
  floor of 1 px for S21 Fig A.
- In Fig 3B the viral load of Mode 3 leaves the panel at the top (axis limit 4,
  model peak 4.02), so its peak cannot be measured there. S21 Fig A shows it whole.
