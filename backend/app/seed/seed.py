"""Seed deterministic demo data. Idempotent: safe to run repeatedly.

Run: python -m app.seed.seed
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import cast

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.indian import now_ist, now_utc
from app.core.logging import configure_logging, get_logger
from app.core.security import hash_password
from app.ml import backtest
from app.ml.features import build_features
from app.models.fd import FDProduct
from app.models.forecast import ModelDefinition, ModelMetric, ModelVersion
from app.models.market import MarketCalendar
from app.models.ops import IngestionRun, ProviderHealth
from app.models.user import FeatureFlag, User, UserPreference
from app.providers.registry import DisconnectedProvider, get_registry
from app.services import catalog, news_service
from app.services.auth_service import ensure_roles, get_user_by_email
from app.services.forecast_service import HORIZONS

log = get_logger("seed")

# NOTE: emails use example.com because email-validator rejects special-use TLDs
# (.test/.invalid/.localhost), which would make demo accounts un-loginable via the API.
DEMO_USERS = [
    ("admin@example.com", "Admin@12345", "Demo Admin", ["admin", "user"]),
    ("analyst@example.com", "Analyst@12345", "Demo Analyst", ["analyst", "user"]),
    ("user@example.com", "User@12345", "Demo User", ["user"]),
]


def seed_users(db) -> None:
    roles = ensure_roles(db)
    for email, password, name, role_names in DEMO_USERS:
        if get_user_by_email(db, email):
            continue
        user = User(
            email=email,
            full_name=name,
            password_hash=hash_password(password),
            is_email_verified=True,
            roles=[roles[r] for r in role_names],
        )
        user.preferences = UserPreference(user=user)
        db.add(user)
    db.commit()
    log.info("seeded_users", count=len(DEMO_USERS))


def seed_fd_products(db) -> None:
    if db.scalar(select(func.count()).select_from(FDProduct)):
        return
    if isinstance(get_registry().fd, DisconnectedProvider):
        return
    for p in get_registry().fd.get_products():
        db.add(
            FDProduct(
                bank_name=p.bank_name,
                bank_category=p.bank_category,
                tenure_days=p.tenure_days,
                tenure_label=p.tenure_label,
                general_rate=p.general_rate,
                senior_rate=p.senior_rate,
                min_deposit=p.min_deposit,
                max_deposit=p.max_deposit,
                effective_date=p.effective_date,
                premature_withdrawal=p.premature_withdrawal,
                payout_frequency=p.payout_frequency,
                compounding=p.compounding,
                dicgc_insured=p.dicgc_insured,
                insurance_note=p.insurance_note,
                special_conditions=p.special_conditions,
                source_url=p.source_url,
                last_verified_at=p.last_verified_at,
                provenance=p.provenance.model_dump(mode="json"),
            )
        )
    db.commit()
    log.info("seeded_fd_products")


def seed_provider_health(db) -> None:
    health = get_registry().all_health()
    for kind, info in health.items():
        existing = db.scalar(select(ProviderHealth).where(ProviderHealth.provider_name == info["provider"]))
        if existing:
            continue
        db.add(
            ProviderHealth(
                provider_name=info["provider"],
                kind=kind,
                mode=info["mode"],
                status="up" if info["healthy"] else "down",
                last_success_at=now_utc(),
            )
        )
    db.commit()
    log.info("seeded_provider_health")


def seed_calendar(db) -> None:
    if db.scalar(select(func.count()).select_from(MarketCalendar)):
        return
    today = now_ist().date()
    # next 10 weekdays as trading days, plus one example special (muhurat) session
    added = 0
    d = today
    while added < 10:
        if d.weekday() < 5:
            db.add(
                MarketCalendar(
                    exchange_code="NSE",
                    session_date=d,
                    is_trading_day=True,
                    session_type="normal",
                    source_url="https://demo.invalid/calendar",
                )
            )
            added += 1
        d += timedelta(days=1)
    db.add(
        MarketCalendar(
            exchange_code="NSE",
            session_date=today + timedelta(days=30),
            is_trading_day=True,
            session_type="muhurat",
            open_time="18:00",
            close_time="19:00",
            description="Muhurat trading (example special session) - admin configurable",
            source_url="https://demo.invalid/calendar",
        )
    )
    db.commit()
    log.info("seeded_calendar")


def seed_feature_flags(db) -> None:
    defaults = {
        "personalized_advice": (False, "Personalised advice - OFF until compliance/SEBI approval"),
        "real_broker_execution": (False, "Real-money broker execution - OFF by default"),
        "intraday_forecasts": (False, "Intraday forecasts - require licensed intraday data"),
        "websocket_streaming": (True, "WebSocket streaming of demo quotes"),
    }
    for key, (enabled, desc) in defaults.items():
        if not db.get(FeatureFlag, key):
            db.add(FeatureFlag(key=key, enabled=enabled, description=desc))
    db.commit()
    log.info("seeded_feature_flags")


def seed_model_registry(db) -> None:
    if db.scalar(select(func.count()).select_from(ModelDefinition)):
        return
    registry = get_registry()
    series = registry.historical.get_bars("RELIANCE", end=date.today())
    fm = build_features([b.model_dump() for b in series.bars]) if series else None

    for key, cfg in HORIZONS.items():
        definition = ModelDefinition(
            key=f"direction-{key}",
            name=f"Direction classifier ({cfg['label']})",
            task="direction",
            horizon=key,
            description="Multinomial logistic regression on technical features (demo).",
        )
        db.add(definition)
        db.flush()

        wf = (
            backtest.walk_forward(fm, horizon=cfg["steps"], neutral_band=cfg["neutral_band"])
            if fm
            else {"status": "insufficient_data"}
        )
        beats = backtest.beats_baselines(wf)
        version = ModelVersion(
            definition_id=definition.id,
            version="v1",
            algorithm="logreg_softmax",
            status="approved" if beats else "candidate",
            approved_by="seed" if beats else None,
            approved_at=now_utc() if beats else None,
            beats_baseline=beats,
            feature_list=fm.feature_names if fm else [],
            card={"out_of_sample": wf.get("model") if wf.get("status") == "ok" else None},
        )
        db.add(version)
        db.flush()
        if wf.get("status") == "ok":
            for name, val in cast(dict, wf["model"]).items():
                db.add(
                    ModelMetric(
                        model_version_id=version.id,
                        split="oos",
                        metric_name=name,
                        metric_value=float(val) if val == val else 0.0,  # guard NaN
                        created_at=now_utc(),
                    )
                )
    db.commit()
    log.info("seeded_model_registry")


def seed_news(db) -> None:
    run = IngestionRun(
        provider_name=get_registry().news.name,
        job="news.seed",
        status="running",
        started_at=now_utc(),
    )
    db.add(run)
    db.commit()
    written = news_service.ingest_from_provider(db)
    run.status = "success"
    run.records_written = written
    run.finished_at = now_utc()
    db.commit()
    log.info("seeded_news", written=written)


def main() -> None:
    from app.core.config import settings, DataMode

    configure_logging()
    with SessionLocal() as db:
        catalog.seed_exchanges_and_instruments(db)
        db.commit()
        if settings.data_mode == DataMode.DEMO and not settings.is_production:
            seed_users(db)
            seed_fd_products(db)
        else:
            ensure_roles(db)
            db.commit()
        seed_provider_health(db)
        seed_calendar(db)
        seed_feature_flags(db)
        seed_model_registry(db)
        seed_news(db)
    log.info("seed_complete")


if __name__ == "__main__":
    main()
