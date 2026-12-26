"""Rebuild the checked-in demonstration from the original UCI minute readings."""
import argparse
import hashlib
import json
import platform
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
URL = "https://archive.ics.uci.edu/static/public/235/individual+household+electric+power+consumption.zip"
SOURCE_SHA = "9f84b46ade8a2d8e1286ec4b2b6c2987a45a755c59f263be3b3b3d10dfbda3ff"
SEED = 42
OFFSET = pd.Timedelta(hours=1)
FEATURES = ["hour_sin","hour_cos","dow_sin","dow_cos","year_sin","year_cos",
            "lag24","lag48","lag168","lag336","prior_day_mean","prior_week_mean"]

def fetch(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(URL, tmp)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != SOURCE_SHA:
            tmp.unlink()
            raise ValueError("unexpected dataset SHA-256")
        tmp.replace(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != SOURCE_SHA:
        raise ValueError("cached archive checksum differs from the verified UCI release")
    return digest

def aggregate(frame):
    timestamps = pd.to_datetime(frame.Date + " " + frame.Time,format="%d/%m/%Y %H:%M:%S")
    if timestamps.duplicated().any():
        raise ValueError("duplicate source minutes")
    if not ((timestamps.dt.second == 0).all()):
        raise ValueError("expected minute timestamps")
    power = pd.Series(pd.to_numeric(frame.Global_active_power,errors="coerce").values,index=timestamps).sort_index()
    # kW at 1-minute resolution -> kWh. Never treat a partially observed hour as complete.
    hourly = power.resample("h").sum(min_count=60).div(60)
    quality = dict(minutes=int(len(power)),missing_minutes=int(power.isna().sum()),
                   hours=int(len(hourly)),incomplete_hours=int(hourly.isna().sum()),
                   first_minute=str(power.index.min()),last_minute=str(power.index.max()))
    return hourly, quality

def features(history, origin):
    """Only samples strictly before midnight origin may enter any horizon."""
    origin = pd.Timestamp(origin)
    if origin != origin.normalize():
        raise ValueError("origin must be a source-calendar midnight")
    history = history.loc[history.index < origin]
    targets = pd.date_range(origin, periods=24, freq="h")
    h, d, y = targets.hour, targets.dayofweek, targets.dayofyear
    def lag(n):
        return history.reindex(targets - n * OFFSET).to_numpy()
    def prior(n):
        return history.reindex(pd.date_range(origin - n * OFFSET, periods=n, freq="h")).mean()
    return pd.DataFrame(dict(zip(FEATURES, [
        np.sin(2*np.pi*h/24), np.cos(2*np.pi*h/24),
        np.sin(2*np.pi*d/7), np.cos(2*np.pi*d/7),
        np.sin(2*np.pi*y/365.25), np.cos(2*np.pi*y/365.25),
        lag(24),lag(48),lag(168),lag(336),prior(24),prior(168)
    ])),index=targets)

def fit(hourly, origin, train_days=365):
    # Clamp here too; training labels for this forecast never include its day.
    hist = hourly[hourly.index < origin]
    dates = pd.date_range(origin-pd.Timedelta(days=train_days),periods=train_days,freq="D")
    x = pd.concat([features(hist,d) for d in dates])
    y = hist.reindex(x.index)
    ok = y.notna()
    model = HistGradientBoostingRegressor(loss="absolute_error",max_iter=65,
                learning_rate=.08,max_leaf_nodes=15,min_samples_leaf=30,
                early_stopping=False, random_state=SEED)
    with threadpool_limits(limits=1):
        model.fit(x.loc[ok],y.loc[ok])
    return model,int(ok.sum())

def predict(model,hourly,origin):
    x = features(hourly,origin)
    with threadpool_limits(limits=1):
        p = model.predict(x)
    return p,x["lag168"].to_numpy()

def summarize(days):
    sums = np.zeros((24,3))
    for day in days:
        for i,(p,b,y) in enumerate(zip(day["forecast"],day["baseline"],day["actual"])):
            if b is not None and y is not None:
                sums[i] += [1,abs(p-y),abs(b-y)]
    def row(a):
        n,p,b = a
        return dict(n=int(n), model_mae=float(p/n) if n else None,baseline_mae=float(b/n) if n else None)
    return {"overall":row(sums.sum(axis=0)),"by_horizon":[{"horizon":i+1,**row(a)} for i,a in enumerate(sums)]}

def clean(xs):
    return [None if not np.isfinite(x) else float(x) for x in xs]

def experiment(path, output, n_origins=28, train_days=365):
    started = time.perf_counter()
    digest = fetch(path)
    with zipfile.ZipFile(path) as z, z.open("household_power_consumption.txt") as f:
        frame = pd.read_csv(f,sep=";",usecols=["Date","Time","Global_active_power"],na_values=["?"])
    hourly,quality = aggregate(frame)
    # Last timestamp is a partial recording day; take the preceding midnight origins.
    end = hourly.index.max().normalize()
    dates = pd.date_range(end-pd.Timedelta(days=n_origins),periods=n_origins,freq="D")
    days = []
    for origin in dates:
        model,n = fit(hourly,origin,train_days)
        p,b = predict(model,hourly,origin)
        y = hourly.reindex(pd.date_range(origin,periods=24,freq="h"))
        days.append(dict(date=origin.strftime("%Y-%m-%d"),training_rows=n,
                         actual=clean(y),forecast=clean(p),baseline=clean(b)))
    result = dict(dataset_sha256=digest,source=URL,aggregation=quality,train_days=train_days,
                  origins=n_origins,seed=SEED,days=days,metrics=summarize(days),
                  run=dict(python=platform.python_version(),machine=platform.machine(),system=platform.system(),
                           sklearn=sklearn.__version__,pandas=pd.__version__,numpy=np.__version__,
                           seconds=round(time.perf_counter()-started,2)))
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,allow_nan=False,indent=2)+"\n")
    return result

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,default=ROOT/"data/uci.zip")
    p.add_argument("--output",type=Path,default=ROOT/"docs/benchmark.json")
    p.add_argument("--origins",type=int,default=28,choices=range(1,91),metavar="1..90")
    a=p.parse_args()
    print(json.dumps(experiment(a.archive,a.output,a.origins)["metrics"]["overall"],indent=2))
