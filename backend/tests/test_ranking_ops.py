import json
import os

import pytest
from app.core.config import DataMode, settings
from app.services import ranking_ops as ops

NAMES = ["RELIANCE", "INFY", "TCS"]


def test_rank_lifecycle(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_mode", DataMode.DEMO)
    tracking = bool(os.getenv("TEST_TRACKING"))
    monkeypatch.setattr(settings, "rank_mlflow", tracking)
    key = ops.enqueue(NAMES, 2 if tracking else 0)
    with pytest.raises(ValueError, match="pending"):
        ops.enqueue(NAMES)
    assert ops.work() == key
    status = ops.status()
    job = status["jobs"][0]
    assert job["state"] == "complete", job
    assert job["metrics"]["sessions"] >= 60
    if tracking:
        assert job["metrics"]["run_id"]
    assert ops.work() is None
    report = ops.evaluate(key)
    assert report["abstained"] and len(report["rankings"]) == 3
    with pytest.raises(ValueError, match="blocked"):
        ops.transition(key, "reviewer")
    with ops.registry() as db:
        db.execute("UPDATE models SET artifact=? WHERE id=?", (b"corrupt", key))
    with pytest.raises(ValueError, match="integrity"):
        ops.evaluate(key)
    monkeypatch.setattr(settings, "data_mode", DataMode.LIVE)
    assert ops.status()["jobs"] == []
    ops.enqueue(NAMES)
    ops.work()
    assert ops.status()["jobs"][0]["state"] == "failed"


def test_recovery(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ops.enqueue(NAMES)
    with ops.registry() as db:
        db.execute("UPDATE jobs SET lease=1,state='running',attempts=3")
    assert ops.work() is None
    assert ops.status()["jobs"][0]["error"] == "Lease expired"


def test_independent_promotion_and_rollback(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_mode", DataMode.DELAYED)

    # Exercise transition controls in isolation from model training.
    def read(db, key):
        return None, {
            "passed": True,
            "mode": settings.data_mode.value,
            "baseline": None if key == "one" else "one",
            "lower_advantage": 0.01,
        }

    monkeypatch.setattr(ops, "read_model", read)
    with ops.registry() as db:
        for key in ("one", "two"):
            db.execute(
                "INSERT INTO jobs(id,state,config) VALUES(?,'complete',?)", (key, json.dumps({"actor": "trainer"}))
            )
    with pytest.raises(ValueError, match="reviewer"):
        ops.transition("one", "trainer")
    ops.transition("one", "admin")
    ops.transition("two", "admin")
    ops.transition("one", "admin", True)
    assert ops.status()["champion"] == "one"
    assert len(ops.status()["audit"]) == 3
