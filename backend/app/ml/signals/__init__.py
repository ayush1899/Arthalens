"""Trading Signals Generation Module.

Implements:
- Multi-signal integration (technical, fundamental, sentiment, event, macro)
- Signal validation and quality scoring
- Risk assessment and position sizing
- Walk-forward backtesting
- Performance calibration

Point-in-Time Safe:
- All signals use closed data only
- No future information
- Explicit lag windows documented
"""

from .signal_generator import (
    Signal,
    SignalDirection,
    SignalGenerator,
    SignalScore,
    SignalStrength,
    SignalType,
)
from .signal_validator import (
    SignalCalibration,
    SignalOutcome,
    SignalOutcomeRecord,
    SignalValidator,
    SignalValidationError,
    SignalValidationResult,
)
from .risk_assessment import (
    CostAssessment,
    CostAnalysis,
    DrawdownAnalysis,
    DrawdownAssessment,
    RiskAssessmentEngine,
    RiskLevel,
    RiskMetrics,
)
from .signal_backtest import (
    BacktestResults,
    SignalBacktester,
    Trade,
)

__all__ = [
    # Generator
    'Signal',
    'SignalDirection',
    'SignalGenerator',
    'SignalScore',
    'SignalStrength',
    'SignalType',
    # Validator
    'SignalCalibration',
    'SignalOutcome',
    'SignalOutcomeRecord',
    'SignalValidator',
    'SignalValidationError',
    'SignalValidationResult',
    # Risk Assessment
    'CostAssessment',
    'CostAnalysis',
    'DrawdownAnalysis',
    'DrawdownAssessment',
    'RiskAssessmentEngine',
    'RiskLevel',
    'RiskMetrics',
    # Backtest
    'BacktestResults',
    'SignalBacktester',
    'Trade',
]
