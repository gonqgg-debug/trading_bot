from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime, timezone
import logging
import json
import os

@dataclass
class PaperPosition:
    symbol: str
    side: str  # 'long_spot_short_perp' or 'short_spot_long_perp'
    spot_amount: float
    futures_amount: float
    entry_price: float
    entry_time: datetime
    margin_used: float
    funding_payments: List[float] = field(default_factory=list)

@dataclass
class PaperTrade:
    timestamp: datetime
    symbol: str
    action: str
    amount: float
    price: float
    pnl: float = 0.0

    def to_dict(self):
        return {
            'timestamp': self.timestamp.isoformat(),
            'symbol': self.symbol,
            'action': self.action,
            'amount': self.amount,
            'price': self.price,
            'pnl': self.pnl
        }

class PaperTradingEngine:
    def __init__(self, initial_balance: float = 10000.0):
        self.balance = initial_balance
        self.initial_balance = initial_balance
        self.positions: Dict[str, PaperPosition] = {}
        self.trade_history: List[PaperTrade] = []
        self.funding_history: List[Dict] = []
        self.logger = logging.getLogger("paper_trading")
        
        # Performance metrics
        self.peak_balance = initial_balance
        self.max_drawdown = 0.0
    
    def open_position(
        self, symbol: str, size_usd: float, 
        current_price: float, funding_rate: float
    ) -> bool:
        """Simulate opening a delta-neutral position"""
        if symbol in self.positions:
            self.logger.warning(f"Position already exists for {symbol}")
            return False
        
        if current_price <= 0: return False

        margin_needed = size_usd  
        
        if margin_needed > self.balance:
            self.logger.warning(f"Insufficient balance: need {margin_needed}, have {self.balance}")
            return False
        
        amount = size_usd / current_price
        side = 'long_spot_short_perp' if funding_rate > 0 else 'short_spot_long_perp'
        
        self.positions[symbol] = PaperPosition(
            symbol=symbol,
            side=side,
            spot_amount=amount,
            futures_amount=amount,
            entry_price=current_price,
            entry_time=datetime.now(timezone.utc),
            margin_used=margin_needed
        )
        
        self.balance -= margin_needed
        
        self.trade_history.append(PaperTrade(
            timestamp=datetime.now(timezone.utc),
            symbol=symbol,
            action='open',
            amount=amount,
            price=current_price
        ))
        
        self.logger.info(f"Paper opened: {side} {amount:.6f} {symbol} @ {current_price}")
        return True
    
    def process_funding_payment(
        self, symbol: str, funding_rate: float, mark_price: float
    ) -> float:
        """Simulate receiving/paying funding"""
        if symbol not in self.positions:
            return 0.0
        
        pos = self.positions[symbol]
        
        notional = pos.futures_amount * mark_price
        
        if pos.side == 'long_spot_short_perp' and funding_rate > 0:
            payment = notional * funding_rate  
        elif pos.side == 'short_spot_long_perp' and funding_rate < 0:
            payment = notional * abs(funding_rate) 
        else:
            payment = -notional * abs(funding_rate)
        
        pos.funding_payments.append(payment)
        self.balance += payment
        
        self.funding_history.append({
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'symbol': symbol,
            'funding_rate': funding_rate,
            'payment': payment,
            'balance_after': self.balance
        })
        
        self._update_metrics()
        self.logger.info(f"Funding {symbol}: {payment:+.4f} USDT (rate: {funding_rate:.4%})")
        return payment
    
    def close_position(self, symbol: str, current_price: float) -> Dict:
        """Close position and calculate final PnL"""
        if symbol not in self.positions:
            return {'error': 'No position found'}
        
        pos = self.positions[symbol]
        
        price_change = current_price - pos.entry_price
        if pos.side == 'long_spot_short_perp':
            basis_pnl = pos.spot_amount * price_change - pos.futures_amount * price_change
        else:
            basis_pnl = -pos.spot_amount * price_change + pos.futures_amount * price_change
        
        funding_total = sum(pos.funding_payments)
        total_pnl = basis_pnl + funding_total
        
        self.balance += pos.margin_used + total_pnl
        
        result = {
            'symbol': symbol,
            'basis_pnl': basis_pnl,
            'funding_total': funding_total,
            'total_pnl': total_pnl,
            'duration_hours': (datetime.now(timezone.utc) - pos.entry_time).total_seconds() / 3600,
            'funding_payments': len(pos.funding_payments)
        }
        
        self.trade_history.append(PaperTrade(
            timestamp=datetime.now(timezone.utc),
            symbol=symbol,
            action='close',
            amount=pos.spot_amount,
            price=current_price,
            pnl=total_pnl
        ))
        
        del self.positions[symbol]
        self._update_metrics()
        return result
    
    def _update_metrics(self):
        """Update performance metrics"""
        total_equity = self.balance + sum(p.margin_used for p in self.positions.values())
        
        if total_equity > self.peak_balance:
            self.peak_balance = total_equity
        
        if self.peak_balance > 0:
            drawdown = (self.peak_balance - total_equity) / self.peak_balance
            if drawdown > self.max_drawdown:
                self.max_drawdown = drawdown
    
    def get_performance_summary(self) -> Dict:
        """Calculate comprehensive performance metrics"""
        total_equity = self.balance + sum(p.margin_used for p in self.positions.values())
        total_return = (total_equity - self.initial_balance) / self.initial_balance
        
        sharpe = 0
        if len(self.funding_history) > 1:
            payments = [f['payment'] for f in self.funding_history]
            import numpy as np
            avg_return = np.mean(payments)
            std_return = np.std(payments) if len(payments) > 1 else 1
            if std_return > 0:
                sharpe = (avg_return / std_return) * np.sqrt(365 * 3)
        
        closed_trades = [t for t in self.trade_history if t.action == 'close']
        wins = sum(1 for t in closed_trades if t.pnl > 0)
        win_rate = wins / len(closed_trades) if closed_trades else 0
        
        return {
            'initial_balance': self.initial_balance,
            'current_balance': self.balance,
            'total_equity': total_equity,
            'total_return_pct': total_return * 100,
            'max_drawdown_pct': self.max_drawdown * 100,
            'sharpe_ratio': sharpe,
            'win_rate_pct': win_rate * 100,
            'total_trades': len(closed_trades),
            'active_positions': len(self.positions),
            'total_funding_payments': len(self.funding_history)
        }
    
    def save_results(self, filepath: str):
        """Export paper trading results to JSON"""
        data = {
            'performance': self.get_performance_summary(),
            'funding_history': self.funding_history,
            'trades': [t.to_dict() for t in self.trade_history]
        }
        
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)
