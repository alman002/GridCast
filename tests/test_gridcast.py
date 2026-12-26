import json
import threading
from http.server import ThreadingHTTPServer
from urllib.request import urlopen
from urllib.error import HTTPError

import numpy as np
import pandas as pd
import pytest

from gridcast.app import Handler, ROOT, page
from gridcast.experiment import aggregate, features, fit, predict, summarize


def meter(n=48):
    idx=pd.date_range("2020-01-01",periods=24*n,freq="h")
    return pd.Series(2+np.sin(2*np.pi*idx.hour/24)+.2*np.cos(idx.dayofweek),index=idx)

def test_hourly_energy_requires_all_sixty_minutes():
    idx=pd.date_range("2020-01-01",periods=120,freq="min")
    raw=pd.DataFrame(dict(Date=idx.strftime("%d/%m/%Y"),Time=idx.strftime("%H:%M:%S"),Global_active_power=2.))
    raw.loc[63,"Global_active_power"]=np.nan
    h,q=aggregate(raw)
    assert h.iloc[0]==pytest.approx(2) and np.isnan(h.iloc[1])
    assert q["missing_minutes"]==1 and q["incomplete_hours"]==1
    with pytest.raises(ValueError,match="duplicate"):
        aggregate(pd.concat([raw,raw.iloc[:1]]))

def test_all_horizons_and_baseline_use_only_observations_before_origin():
    s=meter();origin=s.index[-24].normalize()
    x=features(s,origin);s2=s.copy();s2.loc[origin:]=9e6
    pd.testing.assert_frame_equal(features(s2,origin),x)
    assert x.iloc[-1].lag24==pytest.approx(s[origin-pd.Timedelta(hours=1)])
    assert x.iloc[-1].lag168==pytest.approx(s[origin-pd.Timedelta(hours=145)])

def test_mutating_every_future_reading_cannot_change_refitted_predictions():
    s=meter();origin=s.index[-48].normalize();s2=s.copy();s2.loc[origin:]=-12345.
    m1,n1=fit(s,origin,18);m2,n2=fit(s2,origin,18)
    p1,b1=predict(m1,s,origin);p2,b2=predict(m2,s2,origin)
    assert n1==n2==18*24
    np.testing.assert_array_equal(p1,p2);np.testing.assert_array_equal(b1,b2)
    assert np.all(np.isfinite(p1)) and len(p1)==24

def test_invalid_origin_and_missing_baseline():
    s=meter()
    with pytest.raises(ValueError,match="midnight"):
        features(s,s.index[1])
    x=features(s,s.index[0]);assert x.lag168.isna().all() and x.prior_day_mean.isna().all()

def test_errors_use_only_paired_observations_and_one_based_horizons():
    d={"actual":[1.,4.,None]+[None]*21,"baseline":[3.,None,1.]+[None]*21,"forecast":[1.5]*24}
    m=summarize([d])
    assert m["overall"]=={"n":1,"model_mae":.5,"baseline_mae":2}
    assert m["by_horizon"][0]["horizon"]==1
    assert m["by_horizon"][-1]["model_mae"] is None

def test_saved_evidence_recomputes_from_predictions():
    r=json.loads((ROOT/"docs/benchmark.json").read_text())
    assert r["metrics"]==summarize(r["days"])
    assert len(r["days"])==28 and len({d["date"] for d in r["days"]})==28
    assert all(len(d[k])==24 for d in r["days"] for k in ("forecast","baseline","actual"))
    assert r["metrics"]["overall"]["n"]>0 and r["metrics"]["overall"]["n"]<=28*24

def test_export_contains_dashboard_and_no_remote_plotly_asset():
    html=page()
    assert '<script src=' not in html
    assert 'id="csv"' in html and 'plotly.js' in html and '<!--DATA-->' not in html

def test_demo_http_entrypoint():
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    server.page=page().encode()
    t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
    url=f"http://127.0.0.1:{server.server_port}"
    try:
        assert json.load(urlopen(url+"/health"))=={"status":"ok"}
        assert b'Day-ahead demand' in urlopen(url).read()
        with pytest.raises(HTTPError) as exc:
            urlopen(url+"/private")
        assert exc.value.code==404
    finally:
        server.shutdown();server.server_close();t.join(timeout=2)
