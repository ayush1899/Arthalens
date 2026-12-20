"""Single-host ranking jobs, immutable artifacts and audited champion transitions."""

import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from uuid import uuid4

from app.core.config import DataMode, settings
from app.core.indian import IST, now_utc
from app.ml import ranker


def root():
    return Path("data/market_history") / settings.data_mode.value.lower()


@contextmanager
def registry():
    root().mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(root() / "rankings.sqlite", timeout=15)
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, created REAL, state TEXT,
            config TEXT, attempts INTEGER DEFAULT 0, lease REAL, error TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS single_rank ON jobs((1)) WHERE state IN ('queued','running');
        CREATE TABLE IF NOT EXISTS models(id TEXT PRIMARY KEY, metrics TEXT, digest TEXT, artifact BLOB);
        CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY, at REAL, actor TEXT, action TEXT,
            prior TEXT, target TEXT);
        CREATE TABLE IF NOT EXISTS checks(id TEXT, day TEXT, payload TEXT, PRIMARY KEY(id,day));
        """)
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db
    finally:
        db.close()


def current(db):
    row = db.execute("SELECT target FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
    return row[0] if row else None


def read_model(db, key):
    row = db.execute("SELECT * FROM models WHERE id=?", (key,)).fetchone()
    if row is None:
        raise ValueError("Unknown ranking version")
    metrics = json.loads(row["metrics"])
    return ranker.load_model(row["artifact"], row["digest"], metrics), metrics


def history(symbols):
    if settings.data_mode == DataMode.DEMO:
        from app.providers.fixtures.data import EQUITIES
        from app.providers.fixtures.generator import generate_bars

        result = {}
        for symbol in symbols:
            entry = next((e for e in EQUITIES if e["symbol"] == symbol), None)
            if not entry:
                raise ValueError("Missing demo series")
            result[symbol] = generate_bars(symbol, entry["base"], end=now_utc().astimezone(IST).date(), count=560)
        return result
    from app.providers.entitlements import agreement
    from app.services.point_in_time import action_history, adjusted

    actions = action_history()
    path = root() / "staging.sqlite"
    if not path.is_file():
        raise ValueError("No staged history")
    from contextlib import closing

    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        result = {}
        for symbol in symbols:
            if db.execute("SELECT 1 FROM quarantine WHERE symbol=? LIMIT 1", (symbol,)).fetchone():
                raise ValueError("Unresolved historical quarantine")
            bars = []
            identities = set()
            providers = set()
            for day, values, source in db.execute(
                "SELECT day,values_json,source FROM bars WHERE symbol=? ORDER BY day", (symbol,)
            ):
                p = json.loads(source)
                providers.add(p.get("provider_name"))
                record = p.get("raw_record_id") or ""
                if record.startswith("upstox:NSE_EQ|"):
                    identities.add(record.split("|")[1].split(":")[0])
                else:
                    identities.add(record.rsplit(":", 1)[-1])
                if (
                    p.get("mode") not in {"DELAYED", "LIVE"}
                    or p.get("validation") != "passed"
                    or p.get("quality") != "ok"
                    or p.get("licence") not in {"licensed", "permitted_delayed", "public_domain"}
                ):
                    raise ValueError("History has unverified validation or usage rights")
                o, h, low, c, _, v = json.loads(values)
                bars.append(
                    {"bar_date": date.fromisoformat(day), "open": o, "high": h, "low": low, "close": c, "volume": v}
                )
            if len(identities) != 1 or len(next(iter(identities))) != 12 or len(providers) != 1:
                raise ValueError("Missing or changing ISIN or historical provider")
            if not agreement(providers.pop(), symbol, bars[0]["bar_date"], bars[-1]["bar_date"]):
                raise ValueError("Missing or expired agreement for the requested history")
            result[symbol] = adjusted(bars, actions["NSE:" + identities.pop()])
        return result


def enqueue(symbols, trials=0, costs_bps=20, actor="scheduler"):
    names = sorted({s.strip().upper() for s in symbols if s.strip()})
    if not 3 <= len(names) <= 100 or not 0 <= trials <= 50 or not 0 <= costs_bps <= 500:
        raise ValueError("Use 3-100 symbols, 0-50 trials and 0-500 basis points")
    config = {"symbols": names, "trials": trials, "costs_bps": costs_bps, "actor": actor}
    with registry() as db:
        key = uuid4().hex
        try:
            db.execute(
                "INSERT INTO jobs(id,created,state,config) VALUES(?,?,'queued',?)",
                (key, time.time(), json.dumps(config)),
            )
        except sqlite3.IntegrityError:
            raise ValueError("Ranking job already pending") from None
        return key


def track(key, metrics):
    from mlflow import MlflowClient

    uri = (root().resolve() / "experiments.sqlite").as_posix()
    client = MlflowClient(tracking_uri="sqlite:///" + uri)
    name = "ArthaLens-rank-" + settings.data_mode.value
    exp = client.get_experiment_by_name(name)
    exp_id = (
        exp.experiment_id
        if exp
        else client.create_experiment(name, artifact_location=(root().resolve() / "runs").as_uri())
    )
    run = client.create_run(exp_id, tags={"candidate": key, "dataset": metrics["dataset"]})
    run_id = run.info.run_id
    for param, value in metrics["params"].items():
        client.log_param(run_id, param, value)
    for field, value in metrics.items():
        if type(value) in (float, int):
            client.log_metric(run_id, field, value)
    client.set_terminated(run_id)
    return run_id


def work():
    with registry() as db:
        db.execute(
            "UPDATE jobs SET state=CASE WHEN attempts>=3 THEN 'failed' ELSE 'queued' END,error='Lease expired' "
            "WHERE state='running' AND lease<?",
            (time.time(),),
        )
        row = db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY created LIMIT 1").fetchone()
        if not row:
            return None
        key = row["id"]
        attempt = row["attempts"] + 1
        db.execute(
            "UPDATE jobs SET state='running',attempts=?,lease=?,error=NULL WHERE id=?",
            (attempt, time.time() + 3600, key),
        )
        baseline = current(db)
    try:
        config = json.loads(row["config"])
        panel = history(config["symbols"])
        incumbent = None
        if baseline:
            with registry() as db:
                incumbent, previous = read_model(db, baseline)
            if previous["symbols"] != config["symbols"]:
                raise ValueError("Champion universe differs")
        blob, metrics = ranker.train(panel, config["trials"], config["costs_bps"], incumbent)
        if baseline and previous["test_end"] >= metrics["test_start"]:
            metrics.update(passed=False, blocked="Wait for an independent test period")
        metrics.update(
            mode=settings.data_mode.value,
            baseline=baseline,
            dataset=hashlib.sha256(json.dumps(panel, sort_keys=True, default=str).encode()).hexdigest(),
        )
        if settings.rank_mlflow:
            metrics["run_id"] = track(key, metrics)
        with registry() as db:
            if db.execute(
                "UPDATE jobs SET state='complete' WHERE id=? AND attempts=? AND state='running'", (key, attempt)
            ).rowcount:
                db.execute(
                    "INSERT INTO models VALUES(?,?,?,?)",
                    (key, json.dumps(metrics), hashlib.sha256(blob).hexdigest(), blob),
                )
    except Exception as exc:
        error = str(exc)[:150] if isinstance(exc, ValueError) else type(exc).__name__
        state = "failed" if attempt >= 3 or isinstance(exc, (ValueError, ImportError)) else "queued"
        with registry() as db:
            db.execute(
                "UPDATE jobs SET state=?,error=? WHERE id=? AND attempts=? AND state='running'",
                (state, error, key, attempt),
            )
    return key


def transition(key, actor, rollback=False):
    with registry() as db:
        old = current(db)
        _, metrics = read_model(db, key)
        if settings.data_mode == DataMode.DEMO or metrics["mode"] != settings.data_mode.value or not metrics["passed"]:
            raise ValueError("Promotion blocked by mode or validation gate")
        if rollback:
            if not db.execute("SELECT 1 FROM audit WHERE target=?", (key,)).fetchone():
                raise ValueError("Version was never champion")
        else:
            job = db.execute("SELECT config FROM jobs WHERE id=?", (key,)).fetchone()
            if json.loads(job[0])["actor"] == actor or metrics["baseline"] != old:
                raise ValueError("Independent reviewer and current baseline required")
            if old and metrics["lower_advantage"] <= 0:
                raise ValueError("Insufficient challenger advantage")
        if old == key:
            raise ValueError("Already active")
        db.execute(
            "INSERT INTO audit(at,actor,action,prior,target) VALUES(?,?,?,?,?)",
            (time.time(), actor, "rollback" if rollback else "promote", old, key),
        )


def evaluate(key=None):
    with registry() as db:
        key = key or current(db)
        model, metrics = read_model(db, key)
    panel = history(metrics["symbols"])
    report = ranker.ranking(panel, model, metrics)
    age = (now_utc().astimezone(IST).date() - date.fromisoformat(report["date"])).days
    report.update(stale=age < 0 or age > 5, version=key, mode=settings.data_mode.value)
    with registry() as db:
        report["active"] = current(db) == key
        report["abstained"] = report["stale"] or report["drift"] or not report["active"]
        db.execute("INSERT OR IGNORE INTO checks VALUES(?,?,?)", (key, report["date"], json.dumps(report)))
    return report


def status():
    with registry() as db:
        jobs = []
        for row in db.execute(
            "SELECT j.id,created,state,error,attempts,metrics FROM jobs j LEFT JOIN models m ON m.id=j.id "
            "ORDER BY created DESC LIMIT 12"
        ):
            item = dict(row)
            if item["metrics"]:
                info = json.loads(item["metrics"])
                item["metrics"] = {k: v for k, v in info.items() if k not in {"feature_bounds", "features"}}
            jobs.append(item)
        audit = [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY seq DESC LIMIT 15")]
        return {"mode": settings.data_mode.value, "champion": current(db), "jobs": jobs, "audit": audit}


def scheduled():
    with registry() as db:
        key = current(db)
        if not key:
            return
        _, metrics = read_model(db, key)
        last = db.execute("SELECT max(created) FROM jobs").fetchone()[0]
    check = evaluate(key)
    if not check["stale"] and time.time() - last > 86400 and (check["drift"] or time.time() - last > 30 * 86400):
        return enqueue(metrics["symbols"], settings.rank_trials, metrics["costs_bps"])
