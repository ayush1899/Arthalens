"""Authenticated research document ingestion and evidence search."""

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.services import filing_evidence as evidence

router = APIRouter()


def storage(db: Session = Depends(get_db)):
    if not inspect(db.get_bind()).has_table("private_evidence"):
        evidence.schema(db)
    return db


class Search(BaseModel):
    query: str = Field(min_length=1, max_length=512)
    symbol: str = Field(default="", max_length=64)
    as_of: AwareDatetime | None = None
    generate: bool = False


class Sentiment(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


@router.post("/ingest")
def ingest(
    file: UploadFile = File(),
    symbol: str = Form(min_length=1, max_length=64),
    source: str = Form(min_length=1, max_length=300),
    published_at: AwareDatetime = Form(),
    user: User = Depends(get_current_user),
    db: Session = Depends(storage),
):
    limit = 15 * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "Document exceeds 15 MiB")
    try:
        return evidence.ingest(
            db, user, symbol, source, published_at, data, Path(file.filename or "").suffix.lower()[1:]
        )
    except (ImportError, RuntimeError, OSError):
        raise HTTPException(503, "Document extraction or model dependency unavailable") from None
    except Exception:
        db.rollback()
        raise HTTPException(422, "Cannot index filing. Check metadata, format, OCR and extraction limits.") from None


@router.post("/search")
def search(request: Search, user: User = Depends(get_current_user), db: Session = Depends(storage)):
    try:
        hits = evidence.lookup(db, user, request.symbol, request.query, request.as_of or datetime.now(UTC))
    except ValueError:
        raise HTTPException(422, "Check search terms, timestamp and embedding configuration") from None
    except (ImportError, RuntimeError, OSError):
        raise HTTPException(503, "Search model unavailable") from None
    return evidence.answer(request.query, hits, request.generate)


@router.post("/sentiment")
def sentiment(request: Sentiment, user: User = Depends(get_current_user)):
    try:
        return evidence.sentiment(request.text)
    except (ImportError, RuntimeError, OSError, ValueError):
        raise HTTPException(503, "Sentiment checkpoint unavailable or incompatible") from None
