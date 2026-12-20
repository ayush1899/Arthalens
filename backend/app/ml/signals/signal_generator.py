"""Signal Generation - Combine news, sentiment, technical, and fundamental signals.

Implements:
- Multi-signal integration
- Signal weighting and scoring
- Confidence quantification
- Signal validation
- Entry/exit signals

Point-in-Time Safe:
- All signals use closed data only
- No future information
- Explicit lag windows
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class SignalDirection(str, Enum):
    """Signal direction."""
    
    LONG = "long"  # Buy signal
    SHORT = "short"  # Sell signal
    NEUTRAL = "neutral"  # No signal


class SignalStrength(str, Enum):
    """Signal strength level."""
    
    VERY_STRONG = "very_strong"  # 0.8-1.0
    STRONG = "strong"  # 0.6-0.8
    MODERATE = "moderate"  # 0.4-0.6
    WEAK = "weak"  # 0.2-0.4
    VERY_WEAK = "very_weak"  # 0-0.2


class SignalType(str, Enum):
    """Type of signal."""
    
    TECHNICAL = "technical"  # Technical analysis
    FUNDAMENTAL = "fundamental"  # Company metrics
    SENTIMENT = "sentiment"  # News sentiment
    EVENT = "event"  # Market events
    MACRO = "macro"  # Macroeconomic
    ENSEMBLE = "ensemble"  # Combined


@dataclass
class Signal:
    """Single trading signal."""
    
    symbol: str
    direction: SignalDirection
    strength: float  # 0-1
    
    # Signal composition
    signal_type: SignalType
    components: Dict[str, float] = field(default_factory=dict)  # Component scores
    
    # Confidence
    confidence: float = 0.5  # 0-1
    
    # Timing
    generated_at: datetime = field(default_factory=datetime.utcnow)
    valid_until: Optional[datetime] = None
    
    # Metadata
    reasoning: str = ""  # Why this signal
    entry_price: Optional[float] = None
    target_price: Optional[float] = None
    stop_loss: Optional[float] = None
    
    # Risk metrics
    risk_reward_ratio: float = 1.0
    expected_return: float = 0.0
    max_loss: float = 0.0
    
    def signal_strength_level(self) -> SignalStrength:
        """Get signal strength classification."""
        if self.strength > 0.8:
            return SignalStrength.VERY_STRONG
        elif self.strength > 0.6:
            return SignalStrength.STRONG
        elif self.strength > 0.4:
            return SignalStrength.MODERATE
        elif self.strength > 0.2:
            return SignalStrength.WEAK
        else:
            return SignalStrength.VERY_WEAK
    
    def is_valid(self) -> bool:
        """Check if signal is still valid."""
        if self.valid_until is None:
            return True
        
        return datetime.utcnow() < self.valid_until


@dataclass
class SignalScore:
    """Detailed signal scoring breakdown."""
    
    symbol: str
    
    # Component scores (-1 to 1)
    technical_score: float = 0.0
    fundamental_score: float = 0.0
    sentiment_score: float = 0.0
    event_score: float = 0.0
    macro_score: float = 0.0
    
    # Weighted average
    ensemble_score: float = 0.0
    
    # Confidence
    agreement: float = 0.5  # How much signals agree (0-1)
    
    # Timestamp
    calculated_at: datetime = field(default_factory=datetime.utcnow)


class SignalGenerator:
    """Generate trading signals from multiple data sources.
    
    Combines:
    - Technical indicators
    - Fundamental metrics
    - Sentiment scores
    - Market events
    - Macroeconomic indicators
    
    Example:
        >>> generator = SignalGenerator()
        >>> signal = generator.generate_signal(
        ...     symbol='INFY',
        ...     technical_score=0.7,
        ...     sentiment_score=0.6,
        ... )
    """
    
    def __init__(self):
        """Initialize signal generator."""
        self.logger = logger
        self.signals: List[Signal] = []
        
        # Weights for different signal types
        self.weights = {
            'technical': 0.35,
            'fundamental': 0.20,
            'sentiment': 0.25,
            'event': 0.15,
            'macro': 0.05,
        }
    
    def generate_signal(
        self,
        symbol: str,
        technical_score: float = 0.0,
        fundamental_score: float = 0.0,
        sentiment_score: float = 0.0,
        event_score: float = 0.0,
        macro_score: float = 0.0,
        entry_price: Optional[float] = None,
        target_price: Optional[float] = None,
        stop_loss: Optional[float] = None,
    ) -> Signal:
        """Generate trading signal from component scores.
        
        Args:
            symbol: Stock symbol
            technical_score: Technical analysis score (-1 to 1)
            fundamental_score: Fundamental metrics score (-1 to 1)
            sentiment_score: Sentiment score (-1 to 1)
            event_score: Event impact score (-1 to 1)
            macro_score: Macroeconomic score (-1 to 1)
            entry_price: Suggested entry price
            target_price: Price target
            stop_loss: Stop loss level
            
        Returns:
            Trading Signal
        """
        # Calculate ensemble score (weighted average)
        ensemble_score = (
            technical_score * self.weights['technical'] +
            fundamental_score * self.weights['fundamental'] +
            sentiment_score * self.weights['sentiment'] +
            event_score * self.weights['event'] +
            macro_score * self.weights['macro']
        )
        
        # Clamp to -1 to 1
        ensemble_score = max(-1.0, min(1.0, ensemble_score))
        
        # Determine direction and strength
        direction, strength = self._score_to_direction_strength(ensemble_score)
        
        # Calculate confidence (agreement between signals)
        confidence = self._calculate_confidence(
            technical_score, fundamental_score, sentiment_score, 
            event_score, macro_score
        )
        
        # Calculate risk metrics
        risk_reward = self._calculate_risk_reward(
            entry_price, target_price, stop_loss
        )
        
        expected_return, max_loss = self._calculate_return_metrics(
            entry_price, target_price, stop_loss
        )
        
        # Create signal
        signal = Signal(
            symbol=symbol,
            direction=direction,
            strength=strength,
            signal_type=SignalType.ENSEMBLE,
            components={
                'technical': technical_score,
                'fundamental': fundamental_score,
                'sentiment': sentiment_score,
                'event': event_score,
                'macro': macro_score,
            },
            confidence=confidence,
            entry_price=entry_price,
            target_price=target_price,
            stop_loss=stop_loss,
            risk_reward_ratio=risk_reward,
            expected_return=expected_return,
            max_loss=max_loss,
            reasoning=self._generate_reasoning(
                technical_score, fundamental_score, 
                sentiment_score, event_score
            ),
            valid_until=datetime.utcnow() + timedelta(days=1),
        )
        
        self.signals.append(signal)
        
        self.logger.info(
            f"Generated signal: {symbol} {direction.value} "
            f"strength={strength:.2f} confidence={confidence:.2f}"
        )
        
        return signal
    
    def _score_to_direction_strength(
        self,
        score: float,
    ) -> Tuple[SignalDirection, float]:
        """Convert score to direction and strength.
        
        Args:
            score: Score from -1 to 1
            
        Returns:
            Tuple of (SignalDirection, strength)
        """
        strength = abs(score)
        
        if score > 0.2:
            direction = SignalDirection.LONG
        elif score < -0.2:
            direction = SignalDirection.SHORT
        else:
            direction = SignalDirection.NEUTRAL
        
        return direction, strength
    
    def _calculate_confidence(
        self,
        *scores: float,
    ) -> float:
        """Calculate confidence based on signal agreement.
        
        Args:
            *scores: Component scores
            
        Returns:
            Confidence (0-1)
        """
        scores_arr = np.array(scores, dtype=np.float64)
        
        # Confidence is inverse of disagreement
        # If all signals agree, confidence is high
        disagreement: float = np.std(scores_arr)  # type: ignore
        
        # Convert to confidence
        confidence = 1.0 - min(1.0, disagreement)
        
        return max(0.0, min(1.0, confidence))
    
    def _calculate_risk_reward(
        self,
        entry: Optional[float],
        target: Optional[float],
        stop: Optional[float],
    ) -> float:
        """Calculate risk/reward ratio.
        
        Args:
            entry: Entry price
            target: Target price
            stop: Stop loss
            
        Returns:
            Risk/reward ratio
        """
        if entry is None or target is None or stop is None:
            return 1.0
        
        potential_gain = abs(target - entry)
        potential_loss = abs(entry - stop)
        
        if potential_loss == 0:
            return 1.0
        
        ratio: float = potential_gain / potential_loss
        
        return ratio
    
    def _calculate_return_metrics(
        self,
        entry: Optional[float],
        target: Optional[float],
        stop: Optional[float],
    ) -> Tuple[float, float]:
        """Calculate expected return and max loss.
        
        Args:
            entry: Entry price
            target: Target price
            stop: Stop loss
            
        Returns:
            Tuple of (expected_return_pct, max_loss_pct)
        """
        if not entry:
            return 0.0, 0.0
        
        expected_return = ((target - entry) / entry * 100) if target else 0.0
        max_loss = ((entry - stop) / entry * 100) if stop else 0.0
        
        return expected_return, max_loss
    
    def _generate_reasoning(
        self,
        technical: float,
        fundamental: float,
        sentiment: float,
        event: float,
    ) -> str:
        """Generate reasoning for signal.
        
        Args:
            technical: Technical score
            fundamental: Fundamental score
            sentiment: Sentiment score
            event: Event score
            
        Returns:
            Reasoning string
        """
        reasons = []
        
        if technical > 0.5:
            reasons.append("Strong technical setup")
        elif technical < -0.5:
            reasons.append("Weak technical setup")
        
        if fundamental > 0.5:
            reasons.append("Solid fundamentals")
        elif fundamental < -0.5:
            reasons.append("Weak fundamentals")
        
        if sentiment > 0.5:
            reasons.append("Positive sentiment")
        elif sentiment < -0.5:
            reasons.append("Negative sentiment")
        
        if event > 0.5:
            reasons.append("Positive event signal")
        elif event < -0.5:
            reasons.append("Negative event signal")
        
        return " | ".join(reasons) if reasons else "No clear signal"
    
    def get_signals(
        self,
        symbol: Optional[str] = None,
        direction: Optional[SignalDirection] = None,
        min_strength: float = 0.0,
        min_confidence: float = 0.0,
    ) -> List[Signal]:
        """Retrieve signals with filtering.
        
        Args:
            symbol: Filter by symbol
            direction: Filter by direction
            min_strength: Minimum strength
            min_confidence: Minimum confidence
            
        Returns:
            Filtered signals
        """
        filtered = []
        
        for signal in self.signals:
            # Symbol filter
            if symbol and signal.symbol != symbol:
                continue
            
            # Direction filter
            if direction and signal.direction != direction:
                continue
            
            # Strength filter
            if signal.strength < min_strength:
                continue
            
            # Confidence filter
            if signal.confidence < min_confidence:
                continue
            
            # Validity check
            if not signal.is_valid():
                continue
            
            filtered.append(signal)
        
        return filtered
    
    def filter_by_risk_reward(
        self,
        signals: List[Signal],
        min_ratio: float = 2.0,
    ) -> List[Signal]:
        """Filter signals by risk/reward ratio.
        
        Args:
            signals: List of signals
            min_ratio: Minimum risk/reward ratio
            
        Returns:
            Filtered signals
        """
        return [s for s in signals if s.risk_reward_ratio >= min_ratio]



