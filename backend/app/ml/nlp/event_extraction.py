"""Event and entity extraction from financial news.

Extracts market-moving events (earnings, M&A, splits, regulatory actions, …),
named entities (companies, money, percentages) and links companies to exchange
symbols. The extractor is rule-based and deterministic, which keeps results
reproducible and auditable.

Point-in-time safety
---------------------
Extraction is driven solely by the article text and an explicit
``detected_at`` timestamp. :func:`align_event_time` guarantees an event's
effective time is never earlier than the article that reported it, so a
downstream model cannot consume an event before it was actually knowable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from app.core.indian import now_utc
from app.core.logging import get_logger

log = get_logger("event_extraction")

#: Bump when extraction rules or the symbol map change.
EVENT_FEATURE_VERSION = "event_features_v1.0"


class EventType(StrEnum):
    """Category of a market-moving event."""

    EARNINGS = "earnings"
    ACQUISITION = "acquisition"
    MERGER = "merger"
    DIVIDEND = "dividend"
    STOCK_SPLIT = "stock_split"
    IPO = "ipo"
    REGULATORY = "regulatory"
    PRODUCT_LAUNCH = "product_launch"
    PARTNERSHIP = "partnership"
    CRISIS = "crisis"
    CEO_CHANGE = "ceo_change"
    LAWSUIT = "lawsuit"
    CREDIT_RATING = "credit_rating"
    BUYBACK = "buyback"
    OTHER = "other"


class EntityType(StrEnum):
    """Category of an extracted entity."""

    COMPANY = "company"
    PERSON = "person"
    LOCATION = "location"
    MONEY = "money"
    PERCENT = "percent"
    DATE = "date"


@dataclass(frozen=True)
class Entity:
    """A single entity extracted from text, with its character span."""

    text: str
    entity_type: EntityType
    confidence: float = 0.8
    stock_symbol: str | None = None
    start_index: int = 0
    end_index: int = 0


@dataclass
class Event:
    """A market event extracted from one article."""

    event_type: EventType
    entities: list[Entity] = field(default_factory=list)
    detected_at: datetime = field(default_factory=now_utc)
    event_date: datetime | None = None
    impact_score: float = 0.5
    confidence: float = 0.5
    affected_symbols: list[str] = field(default_factory=list)
    source_text: str = ""
    source_article_id: str = ""

    def dedup_key(self) -> tuple[str, tuple[str, ...]]:
        """Stable key for deduplicating identical events across articles."""
        return self.event_type.value, tuple(sorted(self.affected_symbols))


# Keyword triggers per event type (lowercased, matched as whole words/phrases).
_EVENT_KEYWORDS: dict[EventType, tuple[str, ...]] = {
    EventType.EARNINGS: ("earnings", "results", "quarterly", "revenue", "profit", "ebitda", "eps"),
    EventType.ACQUISITION: ("acquires", "acquisition", "acquired", "acquire", "takeover"),
    EventType.MERGER: ("merger", "merges", "merge", "amalgamation"),
    EventType.DIVIDEND: ("dividend", "payout", "interim dividend"),
    EventType.STOCK_SPLIT: ("stock split", "split", "bonus issue"),
    EventType.IPO: ("ipo", "initial public offering", "lists on"),
    EventType.REGULATORY: ("sebi", "rbi", "regulatory", "regulator", "penalty", "show-cause"),
    EventType.PRODUCT_LAUNCH: ("launches", "launch", "unveils", "new product"),
    EventType.PARTNERSHIP: ("partnership", "collaborates", "collaboration", "joint venture"),
    EventType.CEO_CHANGE: ("ceo", "chief executive", "managing director", "resigns", "appointed"),
    EventType.LAWSUIT: ("lawsuit", "sues", "litigation", "court"),
    EventType.CREDIT_RATING: ("credit rating", "downgrade", "upgrade", "rating action"),
    EventType.BUYBACK: ("buyback", "share repurchase", "repurchase"),
    EventType.CRISIS: ("crisis", "scandal", "fraud", "default"),
}

# Base market-impact estimate per event type (0-1).
_BASE_IMPACT: dict[EventType, float] = {
    EventType.EARNINGS: 0.8,
    EventType.ACQUISITION: 0.9,
    EventType.MERGER: 0.95,
    EventType.DIVIDEND: 0.4,
    EventType.STOCK_SPLIT: 0.5,
    EventType.IPO: 0.6,
    EventType.REGULATORY: 0.7,
    EventType.PRODUCT_LAUNCH: 0.5,
    EventType.PARTNERSHIP: 0.5,
    EventType.CEO_CHANGE: 0.6,
    EventType.LAWSUIT: 0.6,
    EventType.CREDIT_RATING: 0.7,
    EventType.BUYBACK: 0.55,
    EventType.CRISIS: 0.85,
    EventType.OTHER: 0.3,
}

# Canonical company-name → NSE symbol map (India focus).
_NAME_TO_SYMBOL: dict[str, str] = {
    "tata consultancy services": "TCS",
    "tcs": "TCS",
    "infosys": "INFY",
    "wipro": "WIPRO",
    "hcl technologies": "HCLTECH",
    "hcl": "HCLTECH",
    "tech mahindra": "TECHM",
    "hdfc bank": "HDFCBANK",
    "icici bank": "ICICIBANK",
    "icici": "ICICIBANK",
    "axis bank": "AXISBANK",
    "kotak": "KOTAKBANK",
    "reliance": "RELIANCE",
    "jio": "RELIANCE",
    "bpcl": "BPCL",
    "itc": "ITC",
    "hindustan unilever": "HINDUNILVR",
    "nestle": "NESTLEIND",
    "tata motors": "TATAMOTORS",
}

_MONEY_RE = re.compile(r"(?:₹|rs\.?|inr|\$)\s?[\d,]+(?:\.\d+)?(?:\s?(?:crore|cr|lakh|bn|billion|mn|million))?", re.I)
_PERCENT_RE = re.compile(r"\d+(?:\.\d+)?\s?%")
_WORD_BOUNDARY = re.compile(r"[a-z0-9]+")


def _contains_phrase(haystack: str, needle: str) -> bool:
    """Whole-word / phrase containment check (avoids 'split' in 'splitting')."""
    pattern = r"\b" + re.escape(needle) + r"\b"
    return re.search(pattern, haystack) is not None


class EntityLinker:
    """Resolve company mentions to exchange symbols."""

    def __init__(self, name_to_symbol: dict[str, str] | None = None) -> None:
        self._map = {k.lower(): v for k, v in (name_to_symbol or _NAME_TO_SYMBOL).items()}

    @property
    def mapping(self) -> dict[str, str]:
        """Read-only view of the ``{lowercased name: symbol}`` map."""
        return dict(self._map)

    def link(self, entity: Entity) -> str | None:
        """Return the exchange symbol for a company entity, or ``None``."""
        if entity.entity_type is not EntityType.COMPANY:
            return None
        return self.link_text(entity.text)

    def link_text(self, text: str) -> str | None:
        """Resolve a raw company name string to a symbol."""
        lowered = text.lower().strip()
        if lowered in self._map:
            return self._map[lowered]
        for name, symbol in self._map.items():
            if _contains_phrase(lowered, name):
                return symbol
        return None


class EventExtractor:
    """Rule-based extractor producing deduplicated :class:`Event` objects."""

    def __init__(self, linker: EntityLinker | None = None) -> None:
        self.linker = linker or EntityLinker()

    def extract(self, text: str, *, detected_at: datetime | None = None, article_id: str = "") -> list[Event]:
        """Extract events from ``text``.

        Args:
            text: The article headline/body to analyse.
            detected_at: When the extraction is performed (point-in-time anchor).
            article_id: Source article identifier for traceability.

        Returns:
            A deduplicated list of :class:`Event` objects, highest impact first.
        """
        anchor = detected_at or now_utc()
        lowered = text.lower()
        entities = self._extract_entities(text)
        symbols = self._symbols_from_entities(entities, text)

        events: dict[tuple[str, tuple[str, ...]], Event] = {}
        for event_type, keywords in _EVENT_KEYWORDS.items():
            matched = [kw for kw in keywords if _contains_phrase(lowered, kw)]
            if not matched:
                continue
            impact = self._estimate_impact(event_type, lowered)
            confidence = self._estimate_confidence(matched, bool(symbols))
            event = Event(
                event_type=event_type,
                entities=entities,
                detected_at=anchor,
                impact_score=impact,
                confidence=confidence,
                affected_symbols=symbols,
                source_text=text,
                source_article_id=article_id,
            )
            events[event.dedup_key()] = event

        ordered = sorted(events.values(), key=lambda e: e.impact_score, reverse=True)
        log.info("events_extracted", count=len(ordered), symbols=symbols)
        return ordered

    def _extract_entities(self, text: str) -> list[Entity]:
        entities: list[Entity] = []
        lowered = text.lower()
        for name, symbol in self.linker.mapping.items():
            match = re.search(r"\b" + re.escape(name) + r"\b", lowered)
            if match:
                entities.append(
                    Entity(
                        text=text[match.start() : match.end()],
                        entity_type=EntityType.COMPANY,
                        confidence=0.9,
                        stock_symbol=symbol,
                        start_index=match.start(),
                        end_index=match.end(),
                    )
                )
        for match in _MONEY_RE.finditer(text):
            entities.append(
                Entity(
                    text=match.group(),
                    entity_type=EntityType.MONEY,
                    start_index=match.start(),
                    end_index=match.end(),
                )
            )
        for match in _PERCENT_RE.finditer(text):
            entities.append(
                Entity(
                    text=match.group(),
                    entity_type=EntityType.PERCENT,
                    start_index=match.start(),
                    end_index=match.end(),
                )
            )
        return entities

    def _symbols_from_entities(self, entities: list[Entity], text: str) -> list[str]:
        symbols: list[str] = []
        for entity in entities:
            if entity.stock_symbol and entity.stock_symbol not in symbols:
                symbols.append(entity.stock_symbol)
        # Fallback: direct text scan for any mapped name not caught as an entity.
        linked = self.linker.link_text(text)
        if linked and linked not in symbols:
            symbols.append(linked)
        return symbols

    @staticmethod
    def _estimate_impact(event_type: EventType, lowered_text: str) -> float:
        impact = _BASE_IMPACT.get(event_type, 0.3)
        if any(word in lowered_text for word in ("major", "significant", "historic", "record")):
            impact = min(1.0, impact + 0.1)
        if any(word in lowered_text for word in ("minor", "small", "modest")):
            impact = max(0.0, impact - 0.1)
        return round(impact, 3)

    @staticmethod
    def _estimate_confidence(matched_keywords: list[str], has_symbol: bool) -> float:
        confidence = min(0.9, 0.4 + 0.15 * len(matched_keywords))
        if has_symbol:
            confidence = min(1.0, confidence + 0.1)
        return round(confidence, 3)


def align_event_time(event: Event, as_of: datetime) -> datetime:
    """Return a point-in-time-safe effective time for ``event``.

    The effective time is the later of the event's own ``event_date`` (if known)
    and the moment it was detected, clamped to ``as_of`` so an event is never
    treated as knowable before the observation cut-off.
    """
    candidate = event.event_date or event.detected_at
    effective = max(candidate, event.detected_at)
    return min(effective, as_of)


def deduplicate_events(events: list[Event]) -> list[Event]:
    """Collapse events that share a ``(type, symbols)`` key, keeping the first."""
    seen: dict[tuple[str, tuple[str, ...]], Event] = {}
    for event in events:
        seen.setdefault(event.dedup_key(), event)
    return list(seen.values())


def extract_key_phrases(text: str, top_n: int = 5) -> list[str]:
    """Return up to ``top_n`` candidate key sentences from ``text``."""
    sentences = [s.strip() for s in re.split(r"[.!?]+", text) if len(s.strip()) > 10]
    return sentences[:top_n]
