# Model card · GridCast

**Purpose.** A reproducible teaching benchmark for hourly consumption at one historical household; not a production demand forecast. The app displays saved out-of-sample predictions, not a continuously operating model.

**Training.** For each midnight forecast origin, the preceding 365 calendar days supply complete hourly energy targets. A single histogram gradient boosting regressor with absolute-error loss predicts all 24 horizons from 12 features: cyclic hour, weekday and day-of-year; lags at 24, 48, 168 and 336 hours; and mean consumption over the previous day and week. Missing features stay NaN (native missing-value routing); missing labels are removed. Prior-window means ignore missing hours and are NaN when no valid history exists. Fixed seed 42; 65 iterations, 15 leaf nodes, minimum 30 samples per leaf, learning rate 0.08; no internal random validation or early stopping.

**Evaluation.** Twenty-eight consecutive withheld days with daily refitting. Observations from a previous test day may later become training history, as they would in a daily deployment. Comparisons use common hours for which both the actual target and weekly baseline exist. See [the exact per-horizon counts and MAE](benchmark.json) and [the experiment](../gridcast/experiment.py). Daily dashboard model MAE uses every observed target on the selected date; the chart on the right compares both methods on their common observations across all dates.

**Limits.** No weather or occupancy inputs. Recording timestamps are used as written (no time-zone/DST conversion). Ties in peak or largest error use the first observed hour. One house, one four-week test period in autumn 2010; cross-house transfer, performance across seasons and uncertainty intervals were not evaluated. Behavior under meter outages may differ from typical days. These household data are not representative of a city or grid.

**Reproducibility.** The archive is verified by SHA-256, the demo is an evidence replay, and the experiment retrains every daily model rather than distributing pickles. See the English README and the [Russian walkthrough](LEARNING_RU.md).
