from dataclasses import dataclass
from typing import Dict, Tuple

@dataclass
class RiskLimits:
    max_position_pct: float = 0.20      # Max 20% of capital per position
    max_leverage: float = 3.0            # Never exceed 3x
    liquidation_buffer: float = 0.50     # 50% above liquidation price
    max_basis_divergence: float = 0.03   # Close if basis exceeds 3%
    min_funding_rate: float = 0.0003     # Only enter if rate > 0.03%

class RiskManager:
    def __init__(self, config: RiskLimits, total_capital: float):
        self.config = config
        self.capital = total_capital
    
    def calculate_safe_position_size(
        self, 
        funding_rate: float, 
        entry_price: float,
        leverage: float = 2.0
    ) -> float:
        """Calculate position size that maintains safe margin buffer"""
        
        # Maximum based on capital allocation
        max_by_capital = self.capital * self.config.max_position_pct
        
        # Adjust for leverage (lower leverage = larger safe size)
        leverage_factor = min(leverage, self.config.max_leverage)
        
        # Scale by funding rate (higher rate = more confident, slightly larger)
        rate_factor = min(1.0 + (funding_rate / 0.001), 1.5)
        
        position_size = max_by_capital * rate_factor
        
        return min(position_size, max_by_capital)
    
    def check_liquidation_risk(
        self, 
        entry_price: float, 
        current_price: float,
        leverage: float,
        position_side: str  # 'short' or 'long'
    ) -> dict:
        """Check if position is approaching liquidation"""
        if leverage <= 0:
            return {'is_safe': True, 'distance_pct': 100}

        margin_pct = 1 / leverage
        
        if position_side == 'short':
             # Short liquidation is price * (1 + margin) approx
            liquidation_price = entry_price * (1 + margin_pct * 0.9)
            if current_price <= 0: return {'is_safe': True}
            distance_to_liq = (liquidation_price - current_price) / current_price
        else:
            liquidation_price = entry_price * (1 - margin_pct * 0.9)
            if current_price <= 0: return {'is_safe': True}
            distance_to_liq = (current_price - liquidation_price) / current_price
        
        return {
            'liquidation_price': liquidation_price,
            'distance_pct': distance_to_liq * 100,
            'is_safe': distance_to_liq > self.config.liquidation_buffer,
            'should_close': distance_to_liq < 0.10  # Emergency close at 10%
        }
    
    def should_close_on_basis(
        self, 
        spot_price: float, 
        futures_price: float
    ) -> bool:
        """Check if spot-futures basis has diverged too much"""
        if spot_price == 0: return False
        basis = abs(futures_price - spot_price) / spot_price
        return basis > self.config.max_basis_divergence

class CircuitBreaker:
    def __init__(self, daily_loss_limit: float = -500.0):
        self.funding_sign_changes = 0
        self.consecutive_losses = 0
        self.daily_pnl = 0.0
        self.is_active = True
        self.daily_loss_limit = daily_loss_limit
    
    def check_conditions(
        self, 
        current_funding_rate: float,
        previous_funding_rate: float,
        last_trade_pnl: float
    ) -> Tuple[bool, str]:
        """Return (should_trade, reason)"""
        
        # Check for funding rate sign change
        if (current_funding_rate > 0) != (previous_funding_rate > 0):
            self.funding_sign_changes += 1
            if self.funding_sign_changes >= 2:
                return False, "Multiple funding sign changes - market unstable"
        
        # Track consecutive losses
        if last_trade_pnl < 0:
            self.consecutive_losses += 1
            if self.consecutive_losses >= 3:
                return False, "3+ consecutive losses - pausing trading"
        else:
            self.consecutive_losses = 0
        
        # Daily loss limit
        self.daily_pnl += last_trade_pnl
        if self.daily_pnl < self.daily_loss_limit:
            return False, "Daily loss limit reached"
        
        return True, "OK"
