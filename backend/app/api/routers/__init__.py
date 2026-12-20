"""API router aggregator."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routers import (
    admin,
    alerts,
    auth,
    fd,
    forecast,
    gold,
    health,
    intelligence,
    market,
    meta,
    news,
    paper,
    portfolio,
    rankings,
    research_docs,
    stocks,
    watchlist,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(meta.router, tags=["meta"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(market.router, prefix="/market", tags=["market"])
api_router.include_router(stocks.router, prefix="/stocks", tags=["stocks"])
api_router.include_router(news.router, prefix="/news", tags=["news"])
api_router.include_router(gold.router, prefix="/gold", tags=["gold"])
api_router.include_router(fd.router, prefix="/fd", tags=["fixed-deposits"])
api_router.include_router(portfolio.router, prefix="/portfolios", tags=["portfolio"])
api_router.include_router(watchlist.router, prefix="/watchlists", tags=["watchlists"])
api_router.include_router(alerts.router, prefix="/alerts", tags=["alerts"])
api_router.include_router(paper.router, prefix="/paper", tags=["paper-trading"])
api_router.include_router(forecast.router, prefix="/forecast", tags=["forecast"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])

api_router.include_router(research_docs.router, prefix="/research-docs", tags=["research-docs"])

api_router.include_router(intelligence.router,prefix="/intelligence",tags=["intelligence"])
api_router.include_router(rankings.router,prefix="/rankings",tags=["rankings"])
