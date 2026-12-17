"""Train and evaluate the baseline direction models.

Usage:
    python -m app.ml.train [SYMBOL]

For each horizon it runs walk-forward validation, compares the model against all
baselines, trains a final model on the labelled history, and writes a model-card
artifact. A model is only marked deployable if it beats every baseline on
out-of-sample log loss - poor performance is reported, never hidden.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

from app.ml import backtest
from app.ml.features import build_features, make_labels
from app.ml.logreg import SoftmaxRegression, Standardizer
from app.providers.registry import get_registry
from app.services.forecast_service import HORIZONS, MODEL_VERSION

ARTIFACT_DIR = Path(__file__).parent / "artifacts"


def train_symbol(symbol: str) -> dict:
    registry = get_registry()
    series = registry.historical.get_bars(symbol, end=date.today())
    if not series:
        raise SystemExit(f"No data for {symbol}")
    fm = build_features([b.model_dump() for b in series.bars])

    report: dict = {"symbol": symbol.upper(), "model_version": MODEL_VERSION, "horizons": {}}
    for key, cfg in HORIZONS.items():
        wf = backtest.walk_forward(fm, horizon=cfg["steps"], neutral_band=cfg["neutral_band"])
        beats = backtest.beats_baselines(wf)

        labels = make_labels(fm.closes, cfg["steps"], cfg["neutral_band"])
        idx = [i for i, y in enumerate(labels) if y is not None]
        scaler = Standardizer().fit([fm.rows[i] for i in idx])
        model = SoftmaxRegression().fit(
            scaler.transform([fm.rows[i] for i in idx]),
            [labels[i] for i in idx],  # type: ignore[misc]
        )

        artifact = {
            "symbol": symbol.upper(),
            "horizon": key,
            "feature_names": fm.feature_names,
            "coefficients": model.W,
            "scaler_mean": scaler.mean,
            "scaler_std": scaler.std,
            "out_of_sample": wf.get("model") if wf.get("status") == "ok" else None,
            "baselines": wf.get("baselines") if wf.get("status") == "ok" else None,
            "beats_baselines": beats,
            "deployable": beats,
        }
        path = ARTIFACT_DIR / f"{symbol.upper()}_{key}.json"
        path.write_text(json.dumps(artifact, indent=2))
        report["horizons"][key] = {
            "beats_baselines": beats,
            "oos": wf.get("model") if wf.get("status") == "ok" else wf.get("status"),
            "artifact": str(path),
        }
    return report


def main() -> None:
    symbol = sys.argv[1] if len(sys.argv) > 1 else "RELIANCE"
    report = train_symbol(symbol)
    print(json.dumps(report, indent=2))
    print(
        "\nNote: a model is deployed only if it beats baselines out-of-sample. "
        "If 'beats_baselines' is false, the forecast service abstains for that horizon."
    )


if __name__ == "__main__":
    main()
