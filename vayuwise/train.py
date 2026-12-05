"""Train, calibrate and evaluate the Vayuwise forecast models.

    python -m vayuwise.train        (or: make train)

Writes models/ (LightGBM quantile models, CQR offsets, climatology, metadata) and
reports/metrics.json. Splits are chronological: train 2018-2021, calibrate 2022, test 2023.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from vayuwise import __version__
from vayuwise.aqi import CATEGORIES, category_for
from vayuwise.calibrate import (
    HORIZON_BANDS,
    band_label,
    bands_of,
    calibration_key,
    conformal_offset,
    sorted_quantiles,
)
from vayuwise.config import (
    ANCHOR_MASK_RATE,
    CALIB_END,
    HORIZONS,
    MODEL_DIR,
    NOMINAL_COVERAGE,
    QUANTILES,
    RANDOM_STATE,
    ROOT,
    TRAIN_END,
    TRAIN_START,
)
from vayuwise.data import load_city_hourly
from vayuwise.features import (
    ANCHORS,
    FEATURES,
    Scenario,
    apply_scenario,
    build_history_rows,
    climatology_table,
)
from vayuwise.metrics import interval_metrics, pinball_loss, point_metrics
from vayuwise.model import ForecastModel, baseline, quantile_file

REPORTS = ROOT / "reports"
LGB_PARAMS: dict[str, Any] = {
    "learning_rate": 0.05,
    "num_leaves": 63,
    "min_data_in_leaf": 200,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 1.0,
    "seed": RANDOM_STATE,
    "deterministic": True,
    "force_row_wise": True,
    "verbose": -1,
}
NUM_ROUNDS = 500
RF_SAMPLE = 300_000


def split(rows: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Chronological split on origin; drop rows whose target crosses a boundary."""
    rows = rows.dropna(subset=["target"])
    train_end, calib_end = pd.Timestamp(TRAIN_END), pd.Timestamp(CALIB_END)
    o, t = rows["origin"], rows["target_time"]
    return {
        "train": rows[(o >= pd.Timestamp(TRAIN_START)) & (t <= train_end)],
        "calib": rows[(o > train_end) & (t <= calib_end)],
        "test": rows[o > calib_end],
    }


def mask_training_anchors(rows: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Hide anchors for ANCHOR_MASK_RATE of (city, origin) groups, split evenly single / none."""
    groups = rows.groupby(["city", "origin"], observed=True).ngroup().to_numpy()
    draw = rng.random(groups.max() + 1)[groups]
    out = rows.copy()
    single = draw < ANCHOR_MASK_RATE / 2
    none = (draw >= ANCHOR_MASK_RATE / 2) & (draw < ANCHOR_MASK_RATE)
    out.loc[single, [a for a in ANCHORS if a != "aqi_at_origin"]] = np.nan
    out.loc[none, ANCHORS] = np.nan
    return out


def scenario_rows(rows: pd.DataFrame, scenario: Scenario) -> pd.DataFrame:
    """Evaluation rows for a scenario: anchors masked; rows lacking a real anchor are skipped."""
    if scenario is not Scenario.NONE:
        rows = rows.dropna(subset=["aqi_at_origin"])
    return apply_scenario(rows, scenario)


def rf_matrix(rows: pd.DataFrame) -> pd.DataFrame:
    """Feature matrix for the random-forest baseline (city as a code)."""
    x = rows[FEATURES].copy()
    x["city"] = x["city"].cat.codes
    return x


def group_report(
    y: np.ndarray, preds: dict[str, np.ndarray | None], lo: np.ndarray, hi: np.ndarray
) -> dict[str, Any]:
    """Point and interval metrics for one group of test rows."""
    out: dict[str, Any] = {"n": int(len(y))}
    for name, p in preds.items():
        out[name] = point_metrics(y, p) if p is not None else None
    out["interval"] = interval_metrics(y, lo, hi)
    return out


def evaluate(
    rows: pd.DataFrame,
    model: ForecastModel,
    rf: RandomForestRegressor,
    scenario: Scenario,
) -> dict[str, Any]:
    """Metrics for one scenario on the test rows, overall and by band / city / category."""
    df = scenario_rows(rows, scenario)
    pred = model.predict(df, scenario)
    raw = model.raw_quantiles(df)
    y = df["target"].to_numpy()
    preds: dict[str, np.ndarray | None] = {
        "model": pred["p50"].to_numpy(),
        "random_forest": rf.predict(rf_matrix(df)),
        "persistence": None if scenario is Scenario.NONE else df["aqi_at_origin"].to_numpy(),
        "climatology": df["climatology"].to_numpy(),
    }
    lo, hi = pred["p10"].to_numpy(), pred["p90"].to_numpy()
    q10, q50, q90 = sorted_quantiles(raw[0.1], raw[0.5], raw[0.9])

    def sub(mask: np.ndarray) -> dict[str, Any]:
        return group_report(
            y[mask],
            {k: (v[mask] if v is not None else None) for k, v in preds.items()},
            lo[mask],
            hi[mask],
        )

    bands = bands_of(df["horizon"])
    cats = np.array([category_for(v).key for v in y])
    report: dict[str, Any] = {
        "overall": sub(np.ones(len(y), dtype=bool)),
        "pinball": {
            "q10": round(pinball_loss(y, q10, 0.1), 2),
            "q50": round(pinball_loss(y, q50, 0.5), 2),
            "q90": round(pinball_loss(y, q90, 0.9), 2),
        },
        "raw_quantile_interval": interval_metrics(y, q10, q90),
        "by_horizon_band": {
            band_label(a, b): sub(bands == band_label(a, b)) for a, b in HORIZON_BANDS
        },
        "by_city": {c: sub(df["city"].to_numpy() == c) for c in df["city"].cat.categories},
        "by_category": {c.key: sub(cats == c.key) for c in CATEGORIES if (cats == c.key).any()},
    }
    return report


def main() -> None:
    """Train the quantile models, calibrate on 2022 and write 2023 metrics."""
    started = time.time()
    rng = np.random.default_rng(RANDOM_STATE)
    table = load_city_hourly()
    climatology = climatology_table(table[table["time"] <= pd.Timestamp(TRAIN_END)])
    rows = build_history_rows(table, climatology, HORIZONS)
    parts = split(rows)
    train = mask_training_anchors(parts["train"], rng)
    print({k: len(v) for k, v in parts.items()}, f"{time.time() - started:.0f}s")

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    residual = train["target"].to_numpy() - baseline(train)
    dataset = lgb.Dataset(train[FEATURES], label=residual, free_raw_data=False)
    for q in QUANTILES:
        booster = lgb.train(
            {**LGB_PARAMS, "objective": "quantile", "alpha": q}, dataset, NUM_ROUNDS
        )
        booster.save_model(str(MODEL_DIR / quantile_file(q)))
        print(f"q={q} trained, {time.time() - started:.0f}s")
    climatology.to_csv(MODEL_DIR / "climatology.csv", index=False)

    # Calibration (2022): CQR offsets per scenario x horizon band.
    offsets: dict[str, float] = {}
    calib_counts: dict[str, int] = {}
    staging = ForecastModel(
        {q: lgb.Booster(model_file=str(MODEL_DIR / quantile_file(q))) for q in QUANTILES},
        climatology,
        {},
        {},
    )
    for scenario in Scenario:
        df = scenario_rows(parts["calib"], scenario)
        raw = staging.raw_quantiles(df)
        q10, _, q90 = sorted_quantiles(raw[0.1], raw[0.5], raw[0.9])
        bands = bands_of(df["horizon"])
        y = df["target"].to_numpy()
        for a, b in HORIZON_BANDS:
            m = bands == band_label(a, b)
            key = calibration_key(scenario.value, band_label(a, b))
            offsets[key] = round(conformal_offset(q10[m], q90[m], y[m], NOMINAL_COVERAGE), 3)
            calib_counts[key] = int(m.sum())
    (MODEL_DIR / "calibration.json").write_text(
        json.dumps(
            {"nominal_coverage": NOMINAL_COVERAGE, "offsets": offsets, "n_rows": calib_counts},
            indent=2,
        )
    )
    print(f"calibrated, {time.time() - started:.0f}s")

    # Random Forest baseline on a fixed subsample of the same (masked) training rows.
    sample = train.sample(n=min(RF_SAMPLE, len(train)), random_state=RANDOM_STATE)
    rf = RandomForestRegressor(
        n_estimators=100,
        min_samples_leaf=20,
        max_features=0.5,
        n_jobs=-1,
        random_state=RANDOM_STATE,
    ).fit(rf_matrix(sample), sample["target"])
    print(f"random forest trained, {time.time() - started:.0f}s")

    model = ForecastModel(staging.boosters, climatology, offsets, {})
    results = {s.value: evaluate(parts["test"], model, rf, s) for s in Scenario}
    trained_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    metrics = {
        "model_version": __version__,
        "trained_at": trained_at,
        "test_period": "2023-01-01 to 2023-12-31 (origins), IST",
        "nominal_coverage": NOMINAL_COVERAGE,
        "rows": {k: int(len(v)) for k, v in parts.items()},
        "notes": [
            "Point forecast = median (q50) of the LightGBM quantile models, which predict the "
            "residual from a baseline (current reading if known, else climatology).",
            "Scenario 'full'/'single' rows are evaluated only where a real anchor existed.",
            "Random forest baseline trained on a 300k-row subsample of the training rows.",
            "Persistence = AQI at the origin; climatology = 2018-2021 city-month-hour mean.",
        ],
        "scenarios": results,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "metrics.json").write_text(json.dumps(metrics, indent=2))

    summary = {
        s: {
            "mae": results[s]["overall"]["model"]["mae"],
            "coverage": results[s]["overall"]["interval"]["coverage"],
            "mean_width": results[s]["overall"]["interval"]["mean_width"],
        }
        for s in results
    }
    meta = {
        "model_version": __version__,
        "trained_at": trained_at,
        "features": FEATURES,
        "quantiles": list(QUANTILES),
        "target": "target AQI minus baseline (aqi_at_origin if known, else climatology)",
        "training_window": f"{TRAIN_START} to {TRAIN_END}",
        "calibration_window": f"{TRAIN_END} to {CALIB_END}",
        "test_summary": summary,
        "lightgbm_params": {**LGB_PARAMS, "num_rounds": NUM_ROUNDS},
    }
    (MODEL_DIR / "meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(summary, indent=2))
    print(f"done in {time.time() - started:.0f}s")


if __name__ == "__main__":
    main()
