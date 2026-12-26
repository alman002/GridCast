# GridCast

[![GridCast CI](https://github.com/alman002/GridCast/actions/workflows/ci.yml/badge.svg)](https://github.com/alman002/GridCast/actions/workflows/ci.yml) · [Русский разбор](docs/LEARNING_RU.md) · [Model card](docs/MODEL_CARD.md) · [Benchmark JSON](docs/benchmark.json)

**At midnight, how much electricity will one household use in each of the next 24 hours?** GridCast lets you replay 28 historical forecasts, inspect which hours a model missed, and compare it with a rule anyone can calculate: copy the same hour last week. It is a small, reproducible lab for learning how to evaluate a time-series forecast without looking ahead.

![Running GridCast dashboard: day selected, three real hourly curves, evaluation by lead time and largest miss](docs/dashboard.png)

### Run the dashboard

```bash
git clone https://github.com/alman002/GridCast.git
cd GridCast
./run.sh
```

Open **http://127.0.0.1:8767**. Requires Python (3.12 recommended) or [uv](https://docs.astral.sh/uv/); first launch installs Plotly only. No API key, meter connection or dataset download. After setup, the dashboard runs locally without the internet. Choose a date, hover over the meter and forecasts, download the 24-row CSV or expand the accessible values table. Green is the model; dashed orange is last week. To share an offline, self-contained dashboard:

```bash
./run.sh --export gridcast.html
```

### What the backtest measured

| Same 671 hourly targets | MAE (kWh) |
|:---|---:|
| Same hour last week | 0.7146 |
| Gradient boosting | **0.4977** |

**30.35% lower absolute error** on paired observations from **2010-10-29 to 2010-11-25**. This is not an accuracy percentage. Of 672 forecast targets, 671 had both an observed full-hour target and a weekly reference. The interface reports all 24 horizons separately. For example, MAE was 0.274 kWh at lead 1 and 0.735 kWh at lead 19. Predictions, actuals, sample counts and unrounded errors are in the [evidence file](docs/benchmark.json).

* Each origin is midnight on the source calendar. The first horizon is the interval 00:00–01:00; the 24th begins at 23:00.
* Fit one histogram gradient boosting regressor (absolute-error loss) per day on the prior 365 days. Drop missing target hours. All models and thresholds were specified before viewing this backtest; there is no random validation split. Each new rolling origin may use observations available since the previous day.
* Seasonal and calendar features plus same-hour lagged energy and pre-midnight means are constructed from the past. Even at 23:00, yesterday at 23:00 is allowed; today at 22:00 is not. The experiment fixes seed 42 and disables early stopping. A regression test alters **all future meter readings, retrains the model and compares all 24 predictions**.
* The source is one house in Sceaux, France, not a regional load curve. Weather, occupancy, tariffs and holidays are not modeled. A short autumn holdout cannot establish generalization to other seasons or residences.

### Data flow

```mermaid
flowchart LR
  A[UCI minute readings] --> B[Complete hourly kWh]
  B --> C[Rolling midnight origins]
  C --> D[One-year train window]
  D --> E[Gradient boosting]
  C --> F[Weekly seasonal baseline]
  E --> G[Predictions + paired errors]
  F --> G
  G --> H[Local Plotly dashboard / CSV]
```

The 20,640,916-byte ZIP (19.7 MiB) is cached in `data/` and verified by SHA-256. For a full hour, sum the 60 one-minute readings in kW and divide by 60 to obtain kWh. Any incomplete hour is missing, not zero. Of 2,075,259 source rows, 25,979 have missing active power; 504 of 34,589 calendar hours are incomplete. We keep the recorded wall clock as written, with no DST reinterpretation. See [the aggregation and training code](gridcast/experiment.py).

### Reproduce the experiment

From the repo after starting the dashboard once, stop it with Ctrl-C and run:

```bash
# With uv:
uv pip install --python .venv/bin/python -r requirements.txt
# Without uv, instead: .venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m gridcast.experiment
.venv/bin/python -m pytest -q
```

The full command downloads the UCI source, retrains 28 estimators on CPU and regenerates `docs/benchmark.json`. Use `--output /tmp/gridcast.json` to preserve the checked-in run. The recorded run used macOS arm64, Python 3.12.16, scikit-learn 1.8.0 and one numerical thread; [exact package versions](requirements-experiment.lock) and run metadata are included. Elapsed time is not a cross-platform performance guarantee. Push/PR [CI](https://github.com/alman002/GridCast/actions/workflows/ci.yml) runs the complete test suite on Ubuntu and exports a downloadable offline dashboard. On an actual Apple Silicon MacBook Air M4, all eight tests passed and the browser demo was verified from a fresh clone. The original GitHub-hosted macOS job remained queued without provisioning, so it is not counted as a pass; a separate [optional macOS workflow](https://github.com/alman002/GridCast/actions/workflows/macos.yml) can be dispatched when those runners are available. Optional end-to-end reproduction (with the dashboard running):

```bash
uv pip install --python .venv/bin/python playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/capture_ui.py http://127.0.0.1:8767 /tmp/gridcast.png
```

### Attribution and licenses

Georges Hebrail and Alice Berard (2006), [Individual Household Electric Power Consumption](https://doi.org/10.24432/C58K54), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Displayed meter series and weekly references are hourly adaptations; the source archive is not included. Code is [MIT](LICENSE); UCI-derived values remain CC BY 4.0. Plotly and other dependencies retain their own licenses.
