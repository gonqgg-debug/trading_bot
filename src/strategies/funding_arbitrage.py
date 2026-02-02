import asyncio
from dataclasses import dataclass
from typing import Dict, List, Optional
from datetime import datetime, timezone
import logging
from ..exchanges.base_handler import ExchangeHandler

@dataclass
class ArbitragePosition:
    symbol: str
    spot_amount: float
    futures_amount: float
    entry_price: float
    entry_funding_rate: float
    entry_time: datetime
    funding_collected: float = 0.0
    status: str = "open"

@dataclass
class Opportunity:
    symbol: str
    funding_rate: float
    annualized_return: float
    next_funding_time: datetime
    
class FundingArbitrageStrategy:
    def __init__(self, spot_handler: ExchangeHandler, futures_handler: ExchangeHandler, config):
        self.spot = spot_handler
        self.futures = futures_handler
        self.config = config
        self.logger = logging.getLogger("strategy.funding_arb")
        self.positions: Dict[str, ArbitragePosition] = {}
        # Simple tracking for last rates to feed CircuitBreaker
        self.last_funding_rates = {} 
    
    async def scan_opportunities(self) -> List[Opportunity]:
        """Scan all perpetuals for high funding rate opportunities"""
        opportunities = []
        rates = await self.futures.fetch_all_funding_rates()
        
        for symbol, rate in rates.items():
            if rate is None:
                continue
                
            self.last_funding_rates[symbol] = rate
            
            if abs(rate) >= self.config.funding_rate_threshold:
                # Annualize: 3 settlements/day * 365 days
                annualized = rate * 3 * 365 * 100
                
                opportunities.append(Opportunity(
                    symbol=symbol,
                    funding_rate=rate,
                    annualized_return=annualized,
                    next_funding_time=datetime.now(timezone.utc)
                ))
        
        # Sort by absolute funding rate (best opportunities first)
        opportunities.sort(key=lambda x: abs(x.funding_rate), reverse=True)
        return opportunities
    
    async def open_position(self, opportunity: Opportunity, size_usd: float) -> bool:
        """
        Open delta-neutral arbitrage position:
        - Positive funding: Long spot + Short futures (collect from longs)
        - Negative funding: Short spot + Long futures (collect from shorts)
        """
        try:
            # Check if we already have a position
            if opportunity.symbol in self.positions:
                self.logger.warning(f"Position already in progress for {opportunity.symbol}")
                return False

            # Get current price
            ticker = await self.futures.exchange.fetch_ticker(opportunity.symbol)
            price = ticker['last']
            if not price:
                 self.logger.error("Could not fetch price")
                 return False

            amount = size_usd / price
            
            # Determine position direction
            if opportunity.funding_rate > 0:
                # Positive funding: we short futures to collect
                spot_side, futures_side = 'buy', 'sell'
            else:
                # Negative funding: we long futures to collect
                spot_side, futures_side = 'sell', 'buy'
            
            # Execute both legs as close to simultaneously as possible
            spot_symbol = opportunity.symbol.replace(':USDT', '').replace(':USD', '').split('/')[0] + '/USDT'
            # Note: Ticker parsing depends on exchange symbol format, using simple heuristic
            
            self.logger.info(f"Opening position: {spot_side} {amount:.6f} {spot_symbol} spot")
            self.logger.info(f"Opening position: {futures_side} {amount:.6f} {opportunity.symbol} futures")
            
            # In production, execute simultaneously with asyncio.gather
            # For robustness, we might want to fill spot first then hedge immediately
            spot_order = await self.spot.create_market_order(spot_symbol, spot_side, amount)
            
            if not spot_order:
                self.logger.error("Spot order failed, aborting position")
                return False

            futures_order = await self.futures.create_market_order(
                opportunity.symbol, futures_side, amount
            )
            
            if futures_order:
                self.positions[opportunity.symbol] = ArbitragePosition(
                    symbol=opportunity.symbol,
                    spot_amount=amount if spot_side == 'buy' else -amount,
                    futures_amount=-amount if futures_side == 'sell' else amount,
                    entry_price=price,
                    entry_funding_rate=opportunity.funding_rate,
                    entry_time=datetime.now(timezone.utc)
                )
                return True
            else:
                self.logger.critical(f"Futures hedge failed for {spot_symbol}! Immediate manual intervention required or auto-close spot.")
                # Logic to unwind spot could go here
                return False
            
        except Exception as e:
            self.logger.error(f"Failed to open position: {e}")
            return False
    
    async def close_position(self, symbol: str) -> bool:
        """Close existing arbitrage position"""
        if symbol not in self.positions:
            return False
        
        pos = self.positions[symbol]
        try:
            # Close futures first (reduce only)
            futures_close_side = 'buy' if pos.futures_amount < 0 else 'sell'
            
            futures_order = await self.futures.create_market_order(
                symbol, futures_close_side, abs(pos.futures_amount), reduce_only=True
            )
            
            # Close spot
            spot_symbol = symbol.replace(':USDT', '').replace(':USD', '').split('/')[0] + '/USDT'
            spot_close_side = 'sell' if pos.spot_amount > 0 else 'buy'
            
            spot_order = await self.spot.create_market_order(
                spot_symbol, spot_close_side, abs(pos.spot_amount)
            )
            
            if futures_order and spot_order:
                pos.status = "closed"
                del self.positions[symbol]
                self.logger.info(f"Closed position {symbol}")
                return True
            else:
                self.logger.error(f"Partial close failure for {symbol}!")
                return False
            
        except Exception as e:
            self.logger.error(f"Error closing position: {e}")
            return False
    
    def calculate_pnl(self, position: ArbitragePosition, current_price: float) -> Dict:
        """Calculate current PnL for a position"""
        # Spot PnL
        spot_pnl = position.spot_amount * (current_price - position.entry_price)
        
        # Futures PnL (inverse for short)
        futures_pnl = -position.futures_amount * (current_price - position.entry_price)
        
        # Total PnL = Spot + Futures + Funding collected
        total_pnl = spot_pnl + futures_pnl + position.funding_collected
        
        return {
            'spot_pnl': spot_pnl,
            'futures_pnl': futures_pnl,
            'funding_collected': position.funding_collected,
            'total_pnl': total_pnl,
            'basis_pnl': spot_pnl + futures_pnl  # Should be ~0 for neutral
        }
