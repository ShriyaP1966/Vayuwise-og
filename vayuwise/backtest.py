"""Historical backtest on 2023 (held out): Track Record data and decision value.

    python -m vayuwise.backtest      (after `make train`)

Writes reports/backtest.json (summary, insights, decision backtest, anchor-lag check),
reports/backtest/<city>.json (daily 06:00 forecasts vs observations) and
models/lime_background.parquet (training-row sample for LIME).
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from vayuwise.aqi import aqi_to_pm25
from vayuwise.config import CALIB_END, CITIES, HORIZONS, MODEL_DIR, RANDOM_STATE, ROOT, TRAIN_END
from vayuwise.data import load_city_hourly
from vayuwise.features import (
    CITY_KEYS,
    Scenario,
    anchor_series,
    apply_scenario,
    build_history_rows,
)
from vayuwise.metrics import interval_metrics, point_metrics
from vayuwise.model import ForecastModel

REPORTS = ROOT / "reports"
SERIES_DIR = REPORTS / "backtest"
TRACK_ORIGIN_HOUR = 6
PLAN_ORIGIN_HOUR = 18  # plan tomorrow the evening before
PLAN_FIRST_START, PLAN_LAST_START = 5, 21  # 1-hour activity starting 05:00-21:00
HABITS = (7, 18)
ANCHOR_LAGS = (0, 2, 4, 6, 8, 10)
BOOTSTRAP = 1000
LABEL = "Historical backtest on 2023 data, not live results."


def _pm25(values: np.ndarray) -> np.ndarray:
    return np.array([aqi_to_pm25(float(v)) for v in values])


def bootstrap_ci(numer: np.ndarray, denom: np.ndarray, rng: np.random.Generator) -> list[float]:
    """95% CI for 1 - sum(numer) / sum(denom), resampling days."""
    n = len(numer)
    stats = []
    for _ in range(BOOTSTRAP):
        idx = rng.integers(0, n, n)
        stats.append(1 - numer[idx].sum() / denom[idx].sum())
    lo, hi = np.percentile(stats, [2.5, 97.5])
    return [round(100 * float(lo), 1), round(100 * float(hi), 1)]


def decision_backtest(
    test: pd.DataFrame, model: ForecastModel, rng: np.random.Generator
) -> dict[str, Any]:
    """Pick tomorrow's 1-hour activity slot from the 18:00 forecast and score it on actual AQI."""
    df = apply_scenario(
        test[test["origin"].dt.hour == PLAN_ORIGIN_HOUR].dropna(subset=["aqi_at_origin"]),
        Scenario.SINGLE,
    )
    df = df[
        (df["target_time"].dt.normalize() == df["origin"].dt.normalize() + pd.Timedelta(days=1))
        & df["target_time"].dt.hour.between(PLAN_FIRST_START, PLAN_LAST_START)
    ].copy()
    df["p50"] = model.predict(df, Scenario.SINGLE)["p50"].to_numpy()
    per_city: dict[str, dict[str, np.ndarray]] = {}
    n_slots = PLAN_LAST_START - PLAN_FIRST_START + 1
    for (city, _origin), g in df.groupby(["city", "origin"], observed=True):
        if len(g) != n_slots:
            continue
        g = g.sort_values("target_time")
        actual = _pm25(g["target"].to_numpy())
        hours = g["target_time"].dt.hour.to_numpy()
        rec = {
            "vayuwise": actual[int(np.argmin(g["p50"].to_numpy()))],
            "oracle": actual.min(),
            "random": actual.mean(),
            **{f"habit_{h:02d}": actual[int(np.where(hours == h)[0][0])] for h in HABITS},
        }
        bucket = per_city.setdefault(str(city), {k: np.array([]) for k in rec})
        for k, v in rec.items():
            bucket[k] = np.append(bucket[k], v)

    def summarise(d: dict[str, np.ndarray]) -> dict[str, Any]:
        out: dict[str, Any] = {"days": int(len(d["vayuwise"]))}
        for ref in ("random", *[f"habit_{h:02d}" for h in HABITS]):
            gain = d[ref].sum() - d["vayuwise"].sum()
            possible = d[ref].sum() - d["oracle"].sum()
            out[f"vs_{ref}"] = {
                "exposure_avoided_pct": round(100 * (1 - d["vayuwise"].sum() / d[ref].sum()), 1),
                "ci95": bootstrap_ci(d["vayuwise"], d[ref], rng),
                "oracle_avoided_pct": round(100 * (1 - d["oracle"].sum() / d[ref].sum()), 1),
                "share_of_oracle_gain": round(float(gain / possible), 3) if possible > 0 else None,
            }
        return out

    overall = {
        k: np.concatenate([d[k] for d in per_city.values()]) for k in next(iter(per_city.values()))
    }
    return {
        "setup": (
            "Each 2023 day: forecast issued at 18:00 with the city's reading at that time; pick "
            "tomorrow's 1-hour slot (starts 05:00-21:00) with the lowest forecast; score every "
            "option on the actual AQI, converted to PM2.5-equivalent. Dose for a fixed activity "
            "and duration is proportional to that concentration."
        ),
        "overall": summarise(overall),
        "by_city": {c: summarise(d) for c, d in per_city.items()},
    }


def anchor_lag_check(
    table: pd.DataFrame, test: pd.DataFrame, model: ForecastModel
) -> list[dict[str, Any]]:
    """Serving uses the latest reading, up to ~10 h after the origin, as `aqi_at_origin`.

    Measure what that does: anchor = reading at origin + lag, scored on hours after the reading.
    """
    levels = []
    for city, grp in table.groupby("city"):
        g = grp.set_index("time")["aqi"].sort_index()
        g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="h"))
        lv = anchor_series(g)["aqi_at_origin"].rename("lagged")
        levels.append(pd.DataFrame({"city": city, "time": lv.index, "lagged": lv.to_numpy()}))
    level = pd.concat(levels)
    out = []
    for lag in ANCHOR_LAGS:
        df = test[test["horizon"] > lag].copy()
        df["time"] = df["origin"] + pd.Timedelta(hours=lag)
        df = df.merge(level, on=["city", "time"], how="left").dropna(subset=["lagged"])
        df["city"] = pd.Categorical(df["city"], categories=list(CITY_KEYS))
        df["aqi_at_origin"] = df["lagged"]
        df = apply_scenario(df, Scenario.SINGLE)
        pred = model.predict(df, Scenario.SINGLE)
        y = df["target"].to_numpy()
        out.append(
            {
                "lag_hours": lag,
                "n": int(len(df)),
                **point_metrics(y, pred["p50"].to_numpy()),
                **interval_metrics(y, pred["p10"].to_numpy(), pred["p90"].to_numpy()),
            }
        )
    return out


def track_series(test: pd.DataFrame, model: ForecastModel) -> None:
    """Daily 06:00 forecasts (single-reading scenario) vs observations, one file per city."""
    df = apply_scenario(
        test[test["origin"].dt.hour == TRACK_ORIGIN_HOUR].dropna(subset=["aqi_at_origin"]),
        Scenario.SINGLE,
    )
    pred = model.predict(df, Scenario.SINGLE)
    df = df.assign(p10=pred["p10"].round(), p50=pred["p50"].round(), p90=pred["p90"].round())
    SERIES_DIR.mkdir(parents=True, exist_ok=True)
    for city, g in df.groupby("city", observed=True):
        days: dict[str, list[list[Any]]] = {}
        for origin, h in g.groupby("origin"):
            days[f"{origin:%Y-%m-%d}"] = [
                [f"{t:%Y-%m-%dT%H}", int(a), int(b), int(c), round(float(o))]
                for t, a, b, c, o in zip(
                    h["target_time"], h["p10"], h["p50"], h["p90"], h["target"], strict=True
                )
            ]
        payload = {
            "city": str(city),
            "origin": f"{TRACK_ORIGIN_HOUR:02d}:00 IST",
            "scenario": "single",
            "columns": ["time", "p10", "p50", "p90", "observed"],
            "label": LABEL,
            "days": days,
        }
        (SERIES_DIR / f"{city}.json").write_text(json.dumps(payload, separators=(",", ":")))


def insight_items(metrics: dict[str, Any]) -> list[dict[str, Any]]:
    """Where the model does well and where it struggles, as (key, params) computed from metrics.

    The front end renders each key with a locale template; `insights` renders English.
    """
    out: list[dict[str, Any]] = []
    single, none = metrics["scenarios"]["single"], metrics["scenarios"]["none"]
    by_city = single["by_city"]
    best = min(by_city, key=lambda c: by_city[c]["model"]["mae"])
    worst = max(by_city, key=lambda c: by_city[c]["model"]["mae"])
    out.append(
        {
            "key": "best_worst",
            "params": {
                "best": best,
                "best_mae": by_city[best]["model"]["mae"],
                "worst": worst,
                "worst_mae": by_city[worst]["model"]["mae"],
            },
        }
    )
    bands = single["by_horizon_band"]
    out.append(
        {
            "key": "lead_time",
            "params": {
                "first": bands["1-6"]["model"]["mae"],
                "last": bands["25-36"]["model"]["mae"],
            },
        }
    )
    lost = [
        c
        for c, v in by_city.items()
        if v["persistence"] and v["model"]["mae"] >= v["persistence"]["mae"]
    ]
    if lost:
        out.append({"key": "persistence_better", "params": {"cities": lost}})
    cats = single["by_category"]
    weakest = min(cats, key=lambda c: cats[c]["interval"]["coverage"])
    out.append(
        {
            "key": "weakest_category",
            "params": {"category": weakest, "coverage": cats[weakest]["interval"]["coverage"]},
        }
    )
    poor = [c for c, v in none["by_city"].items() if v["interval"]["coverage"] < 0.7]
    if poor:
        out.append({"key": "narrow_no_reading", "params": {"cities": poor}})
    model_mae = none["overall"]["model"]["mae"]
    clim_mae = none["overall"]["climatology"]["mae"]
    out.append(
        {
            "key": "vs_seasonal",
            "params": {
                "gain": round(1 - model_mae / clim_mae, 3),
                "model": model_mae,
                "clim": clim_mae,
            },
        }
    )
    return out


EN_INSIGHTS = {
    "best_worst": "With a current reading, errors are smallest in {best} (MAE {best_mae}) and "
    "largest in {worst} (MAE {worst_mae}).",
    "lead_time": "Error grows with lead time: MAE {first} at 1-6 h ahead vs {last} at 25-36 h.",
    "persistence_better": "With a single reading, simply repeating that reading (persistence) is "
    "as good or better in: {cities}.",
    "weakest_category": "The 80% band is least reliable on '{category}' hours: it contained the "
    "observed AQI {coverage} of the time.",
    "narrow_no_reading": "Without a current reading, bands are too narrow (under 70% coverage) "
    "in: {cities}. The app flags this.",
    "vs_seasonal": "Without a reading the model is {gain} better than the seasonal average (MAE "
    "{model} vs {clim}).",
}


def insights(metrics: dict[str, Any]) -> list[str]:
    """English rendering of `insight_items` (kept in reports/backtest.json)."""
    out = []
    for item in insight_items(metrics):
        params = dict(item["params"])
        for k in ("best", "worst"):
            if k in params:
                params[k] = CITIES[params[k]].name
        if "cities" in params:
            params["cities"] = ", ".join(CITIES[c].name for c in params["cities"])
        if "category" in params:
            params["category"] = params["category"].replace("_", " ")
        for k in ("coverage", "gain"):
            if k in params:
                params[k] = f"{params[k]:.0%}"
        out.append(EN_INSIGHTS[item["key"]].format(**params))
    return out


def lime_background(rows: pd.DataFrame) -> None:
    """Save a 1,000-row training sample (anchors masked like training) for LIME."""
    from vayuwise.train import mask_training_anchors

    train = rows[rows["target_time"] <= pd.Timestamp(TRAIN_END)].dropna(subset=["target"])
    sample = train.sample(n=1000, random_state=RANDOM_STATE)
    masked = mask_training_anchors(sample, np.random.default_rng(RANDOM_STATE))
    from vayuwise.features import FEATURES

    masked[FEATURES].to_parquet(MODEL_DIR / "lime_background.parquet", index=False)


def main() -> None:
    """Rebuild the Track Record files and reports/backtest.json from the 2023 test set."""
    rng = np.random.default_rng(RANDOM_STATE)
    model = ForecastModel.load()
    table = load_city_hourly()
    rows = build_history_rows(table, model.climatology, HORIZONS)
    test = rows[rows["origin"] > pd.Timestamp(CALIB_END)].dropna(subset=["target"])
    metrics = json.loads((REPORTS / "metrics.json").read_text(encoding="utf-8"))

    track_series(test, model)
    lime_background(rows)
    summary = {
        "label": LABEL,
        "model_version": metrics["model_version"],
        "scenarios": {
            s: {
                "overall": v["overall"],
                "by_horizon_band": v["by_horizon_band"],
                "by_city": v["by_city"],
                "by_category": v["by_category"],
            }
            for s, v in metrics["scenarios"].items()
        },
        "insights": insights(metrics),
        "decision": decision_backtest(test, model, rng),
        "anchor_lag": anchor_lag_check(table, test, model),
    }
    (REPORTS / "backtest.json").write_text(json.dumps(summary, indent=1))
    d = summary["decision"]["overall"]
    print(json.dumps(d, indent=1))
    print(json.dumps(summary["anchor_lag"], indent=1))
    print("\n".join(summary["insights"]))


if __name__ == "__main__":
    main()
