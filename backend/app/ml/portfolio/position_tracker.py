"""Position Tracking - Track and manage portfolio positions.

Implements:
- Position updates and pricing
- Average price calculation
- Profit/loss tracking
- Position lifecycle management
- Entry/exit tracking

Point-in-Time Safe:
- Track prices at each timestamp
- Maintain complete history
- No future price usage
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class PositionStatus(str, Enum):
    """Position status."""
    
    OPEN = "open"  # Active position
    PENDING_CLOSE = "pending_close"  # Close order placed
    CLOSED = "closed"  # Position closed
    PARTIAL = "partial"  # Partially exited


class TradeType(str, Enum):
    """Trade type."""
    
    BUY = "buy"  # Increase position
    SELL = "sell"  # Reduce/exit position
    SHORT = "short"  # Short entry
    COVER = "cover"  # Short cover


@dataclass
class PricePoint:
    """Single price point in time."""
    
    timestamp: datetime
    open_price: float
    high_price: float
    low_price: float
    close_price: float
    volume: int


@dataclass
class Trade:
    """Single trade (entry or exit)."""
    
    trade_id: str
    symbol: str
    trade_type: TradeType
    
    quantity: int
    price: float
    
    timestamp: datetime
    
    cost: float = 0.0  # Commission, slippage
    notes: str = ""


@dataclass
class Position:
    """Complete position tracking."""
    
    symbol: str
    direction: str  # 'long' or 'short'
    
    # Entry info
    entry_trades: List[Trade] = field(default_factory=list)
    average_entry_price: float = 0.0
    total_entry_quantity: int = 0
    total_entry_cost: float = 0.0
    
    # Current state
    current_quantity: int = 0
    current_price: float = 0.0
    status: PositionStatus = PositionStatus.OPEN
    
    # Exit info
    exit_trades: List[Trade] = field(default_factory=list)
    average_exit_price: float = 0.0
    total_exit_quantity: int = 0
    total_exit_proceeds: float = 0.0
    
    # Metadata
    opened_at: datetime = field(default_factory=datetime.utcnow)
    closed_at: Optional[datetime] = None
    
    # Price history (for MAE/MFE)
    price_history: List[PricePoint] = field(default_factory=list)
    
    # Metrics
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    total_pnl: float = 0.0
    
    max_adverse_excursion: float = 0.0
    max_favorable_excursion: float = 0.0
    
    # Risk metrics
    target_price: Optional[float] = None
    stop_loss: Optional[float] = None
    
    def add_entry_trade(self, trade: Trade) -> None:
        """Add entry trade.
        
        Args:
            trade: Trade to add
        """
        if trade.trade_type not in [TradeType.BUY, TradeType.SHORT]:
            raise ValueError("Entry trade must be BUY or SHORT")
        
        self.entry_trades.append(trade)
        
        # Update aggregate entry metrics
        total_cost = (self.average_entry_price * self.total_entry_quantity) + (trade.price * trade.quantity)
        self.total_entry_quantity += trade.quantity
        self.average_entry_price = total_cost / self.total_entry_quantity if self.total_entry_quantity > 0 else 0
        self.total_entry_cost += (trade.price * trade.quantity) + trade.cost
        
        self.current_quantity = self.total_entry_quantity - self.total_exit_quantity
        
        self.logger.info(
            f"Entry trade: {trade.symbol} +{trade.quantity} @ {trade.price:.2f} "
            f"avg={self.average_entry_price:.2f}"
        )
    
    def add_exit_trade(self, trade: Trade) -> None:
        """Add exit trade.
        
        Args:
            trade: Trade to add
        """
        if trade.trade_type not in [TradeType.SELL, TradeType.COVER]:
            raise ValueError("Exit trade must be SELL or COVER")
        
        self.exit_trades.append(trade)
        
        # Update aggregate exit metrics
        total_proceeds = (self.average_exit_price * self.total_exit_quantity) + (trade.price * trade.quantity)
        self.total_exit_quantity += trade.quantity
        self.average_exit_price = total_proceeds / self.total_exit_quantity if self.total_exit_quantity > 0 else 0
        self.total_exit_proceeds += (trade.price * trade.quantity) - trade.cost
        
        self.current_quantity = self.total_entry_quantity - self.total_exit_quantity
        
        # Calculate realized P&L
        self._update_realized_pnl()
        
        # Check if fully closed
        if self.current_quantity <= 0:
            self.status = PositionStatus.CLOSED
            self.closed_at = trade.timestamp
        elif self.current_quantity < self.total_entry_quantity:
            self.status = PositionStatus.PARTIAL
        
        self.logger.info(
            f"Exit trade: {trade.symbol} -{trade.quantity} @ {trade.price:.2f} "
            f"realized_pnl={self.realized_pnl:.2f}"
        )
    
    def update_price(self, price_point: PricePoint) -> None:
        """Update position with new price.
        
        Args:
            price_point: New price data
        """
        self.price_history.append(price_point)
        self.current_price = price_point.close_price
        
        # Update unrealized P&L
        if self.direction == 'long':
            pnl_per_unit = self.current_price - self.average_entry_price
        else:  # short
            pnl_per_unit = self.average_entry_price - self.current_price
        
        self.unrealized_pnl = pnl_per_unit * self.current_quantity
        
        # Update MAE/MFE
        self._update_extremes(price_point)
    
    def _update_realized_pnl(self) -> None:
        """Calculate realized P&L from closed trades."""
        if self.total_exit_quantity == 0:
            self.realized_pnl = 0.0
            return
        
        if self.direction == 'long':
            # Long: buy low, sell high
            gross_pnl = (self.average_exit_price - self.average_entry_price) * self.total_exit_quantity
        else:  # short
            # Short: sell high, buy low
            gross_pnl = (self.average_entry_price - self.average_exit_price) * self.total_exit_quantity
        
        # Deduct costs
        self.realized_pnl = gross_pnl - (self.total_entry_cost + sum(t.cost for t in self.exit_trades))
        self.total_pnl = self.realized_pnl + self.unrealized_pnl
    
    def _update_extremes(self, price_point: PricePoint) -> None:
        """Update MAE and MFE.
        
        Args:
            price_point: Price data
        """
        if self.direction == 'long':
            # MAE: how low did it go
            if price_point.low_price < self.average_entry_price:
                mae = ((self.average_entry_price - price_point.low_price) / self.average_entry_price) * 100
                self.max_adverse_excursion = max(self.max_adverse_excursion, mae)
            
            # MFE: how high did it go
            if price_point.high_price > self.average_entry_price:
                mfe = ((price_point.high_price - self.average_entry_price) / self.average_entry_price) * 100
                self.max_favorable_excursion = max(self.max_favorable_excursion, mfe)
        
        else:  # short
            # MAE: how high did it go
            if price_point.high_price > self.average_entry_price:
                mae = ((price_point.high_price - self.average_entry_price) / self.average_entry_price) * 100
                self.max_adverse_excursion = max(self.max_adverse_excursion, mae)
            
            # MFE: how low did it go
            if price_point.low_price < self.average_entry_price:
                mfe = ((self.average_entry_price - price_point.low_price) / self.average_entry_price) * 100
                self.max_favorable_excursion = max(self.max_favorable_excursion, mfe)
    
    @property
    def logger(self) -> logging.Logger:
        """Get logger."""
        return logger
    
    def days_held(self) -> int:
        """Calculate days held.
        
        Returns:
            Days held
        """
        close_date = self.closed_at or datetime.utcnow()
        return (close_date - self.opened_at).days
    
    def return_pct(self) -> float:
        """Calculate return percentage.
        
        Returns:
            Return %
        """
        if self.average_entry_price == 0:
            return 0.0
        
        total_pnl = self.realized_pnl + self.unrealized_pnl
        return (total_pnl / (self.average_entry_price * max(self.total_entry_quantity, 1))) * 100


class PositionTracker:
    """Track portfolio positions.
    
    Maintains:
    - Open positions
    - Closed positions
    - Price history
    - P&L tracking
    
    Example:
        >>> tracker = PositionTracker()
        >>> tracker.open_position('INFY', 'long', 100, 1500.0)
        >>> tracker.update_price('INFY', price_point)
        >>> tracker.close_position('INFY', 100, 1550.0)
    """
    
    def __init__(self):
        """Initialize position tracker."""
        self.logger = logger
        
        # Active positions
        self.open_positions: Dict[str, Position] = {}
        
        # Closed positions (history)
        self.closed_positions: List[Position] = []
    
    def open_position(
        self,
        symbol: str,
        direction: str,
        quantity: int,
        entry_price: float,
        target_price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        cost: float = 0.0,
    ) -> Position:
        """Open new position.
        
        Args:
            symbol: Stock symbol
            direction: 'long' or 'short'
            quantity: Quantity
            entry_price: Entry price
            target_price: Target price (optional)
            stop_loss: Stop loss (optional)
            cost: Transaction costs
            
        Returns:
            Opened Position
        """
        # Check if position exists
        if symbol in self.open_positions:
            # Add to existing position
            position = self.open_positions[symbol]
        else:
            # Create new position
            position = Position(
                symbol=symbol,
                direction=direction,
                target_price=target_price,
                stop_loss=stop_loss,
            )
            self.open_positions[symbol] = position
        
        # Create trade
        trade = Trade(
            trade_id=f"{symbol}_{len(position.entry_trades)+1}",
            symbol=symbol,
            trade_type=TradeType.BUY if direction == 'long' else TradeType.SHORT,
            quantity=quantity,
            price=entry_price,
            timestamp=datetime.utcnow(),
            cost=cost,
        )
        
        # Add to position
        position.add_entry_trade(trade)
        
        self.logger.info(
            f"Opened position: {symbol} {direction} {quantity} @ {entry_price:.2f}"
        )
        
        return position
    
    def close_position(
        self,
        symbol: str,
        quantity: int,
        exit_price: float,
        cost: float = 0.0,
    ) -> Optional[Position]:
        """Close position (fully or partially).
        
        Args:
            symbol: Stock symbol
            quantity: Quantity to exit
            exit_price: Exit price
            cost: Transaction costs
            
        Returns:
            Updated Position or None
        """
        if symbol not in self.open_positions:
            self.logger.warning(f"Position {symbol} not found")
            return None
        
        position = self.open_positions[symbol]
        
        # Create exit trade
        trade_type = TradeType.SELL if position.direction == 'long' else TradeType.COVER
        trade = Trade(
            trade_id=f"{symbol}_exit_{len(position.exit_trades)+1}",
            symbol=symbol,
            trade_type=trade_type,
            quantity=quantity,
            price=exit_price,
            timestamp=datetime.utcnow(),
            cost=cost,
        )
        
        # Add to position
        position.add_exit_trade(trade)
        
        # Move to closed if fully exited
        if position.status == PositionStatus.CLOSED:
            self.closed_positions.append(position)
            del self.open_positions[symbol]
        
        self.logger.info(
            f"Closed position: {symbol} {quantity} @ {exit_price:.2f} "
            f"pnl={position.realized_pnl:.2f}"
        )
        
        return position
    
    def update_price(
        self,
        symbol: str,
        price_point: PricePoint,
    ) -> Optional[Position]:
        """Update position price.
        
        Args:
            symbol: Stock symbol
            price_point: New price data
            
        Returns:
            Updated Position or None
        """
        if symbol not in self.open_positions:
            return None
        
        position = self.open_positions[symbol]
        position.update_price(price_point)
        
        return position
    
    def get_position(self, symbol: str) -> Optional[Position]:
        """Get open position.
        
        Args:
            symbol: Stock symbol
            
        Returns:
            Position or None
        """
        return self.open_positions.get(symbol)
    
    def get_all_open(self) -> List[Position]:
        """Get all open positions.
        
        Returns:
            List of open positions
        """
        return list(self.open_positions.values())
    
    def get_all_closed(self) -> List[Position]:
        """Get all closed positions.
        
        Returns:
            List of closed positions
        """
        return self.closed_positions.copy()
    
    def total_open_pnl(self) -> float:
        """Calculate total unrealized P&L.
        
        Returns:
            Total unrealized P&L
        """
        return sum(p.unrealized_pnl for p in self.open_positions.values())
    
    def total_realized_pnl(self) -> float:
        """Calculate total realized P&L.
        
        Returns:
            Total realized P&L
        """
        return sum(p.realized_pnl for p in self.closed_positions)
    
    def total_pnl(self) -> float:
        """Calculate total P&L (realized + unrealized).
        
        Returns:
            Total P&L
        """
        return self.total_realized_pnl() + self.total_open_pnl()
    
    def position_summary(self) -> Dict:
        """Get summary of all positions.
        
        Returns:
            Summary dict
        """
        open_positions = self.get_all_open()
        closed_positions = self.get_all_closed()
        
        return {
            'open_count': len(open_positions),
            'closed_count': len(closed_positions),
            'total_open_pnl': self.total_open_pnl(),
            'total_realized_pnl': self.total_realized_pnl(),
            'total_pnl': self.total_pnl(),
            'open_positions': [
                {
                    'symbol': p.symbol,
                    'direction': p.direction,
                    'quantity': p.current_quantity,
                    'entry_price': p.average_entry_price,
                    'current_price': p.current_price,
                    'unrealized_pnl': p.unrealized_pnl,
                    'return_pct': p.return_pct(),
                }
                for p in open_positions
            ],
        }
