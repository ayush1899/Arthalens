"""Run optional research tools from this workstation's isolated package caches."""
import argparse
import json
import os
import runpy
import sys
from importlib import import_module
from pathlib import Path
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--noncommercial-finbert", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--api", action="store_true")
    mode.add_argument("--train-open", action="store_true")
    args = parser.parse_args()
    base = Path(__file__).resolve().parents[1]
    cache = base / ".pytest_cache"
    paths = ("chronos/overlay", "chronos/lib", "plugins", "upstox", "ocr")
    sys.path[:0] = [str(base)] + [str(cache / p) for p in paths if (cache / p).is_dir()]
    sys.path.append(str(cache / "ops"))
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    for key, folder, value in (
        ("BMA_CHRONOS2_PATH", "chronos/weights", str(cache / "chronos/weights")),
        ("BMA_OCR_LANG", "ocr", "rapid"),
        ("BMA_RANK_MLFLOW", "ops", "true"),
    ):
        if (cache / folder).is_dir():
            os.environ.setdefault(key, value)
    if args.noncommercial_finbert:
        os.environ.setdefault("BMA_FINBERT_PATH", str(cache / "finbert"))
    try:
        with urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as response:
            if any(m["name"].split(":")[0] == "bge-m3" for m in json.load(response)["models"]):
                os.environ.setdefault("BMA_BGE_M3_PATH", "ollama")
    except (OSError, ValueError, KeyError):
        pass
    if args.train_open:
        from app.ml.open_training import main as train_open

        train_open()
    elif args.check:
        failed = []
        for name in ("app.main", "chronos", "optuna", "mlflow", "rapidocr_onnxruntime", "upstox_client"):
            try:
                import_module(name)
                print(name, "OK")
            except Exception as exc:
                failed.append(name)
                print(name, type(exc).__name__, str(exc)[:200])
        if failed:
            raise SystemExit(1)
    elif args.api:
        import uvicorn

        uvicorn.run("app.main:app", host="127.0.0.1", port=8014)
    else:
        runpy.run_module("scripts.demo_smoke", run_name="__main__")


if __name__ == "__main__":
    main()
