"""Verify seed populated the DB and demo admin can authenticate."""

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.models.fd import FDProduct
from app.models.forecast import ModelVersion
from app.models.market import Instrument, MarketCalendar
from app.models.news import NewsArticle
from app.models.user import User
from app.services.auth_service import authenticate


def main() -> None:
    with SessionLocal() as db:
        counts = {
            "users": db.scalar(select(func.count()).select_from(User)),
            "instruments": db.scalar(select(func.count()).select_from(Instrument)),
            "fd_products": db.scalar(select(func.count()).select_from(FDProduct)),
            "news_articles": db.scalar(select(func.count()).select_from(NewsArticle)),
            "model_versions": db.scalar(select(func.count()).select_from(ModelVersion)),
            "calendar": db.scalar(select(func.count()).select_from(MarketCalendar)),
        }
        print("counts:", counts)
        admin = authenticate(db, email="admin@example.com", password="Admin@12345")
        print("admin login OK, roles:", admin.role_names)
        approved = db.scalars(
            select(ModelVersion).where(ModelVersion.status == "approved")
        ).all()
        print("approved model versions:", len(approved))


if __name__ == "__main__":
    main()
