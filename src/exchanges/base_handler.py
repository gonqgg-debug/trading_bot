import ccxt.async_support as ccxt
import asyncio
import logging
from typing import Dict, List, Optional, Any
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

class ExchangeHandler:
    def __init__(self, exchange_id: str, config: dict):
        self.logger = logging.getLogger(f"exchange.{exchange_id}")
        self.exchange_id = exchange_id
        
        exchange_class = getattr(ccxt, exchange_id)
        self.exchange = exchange_class({
            'apiKey': config.get('api_key'),
            'secret': config.get('secret'),
            'password': config.get('password'),
            'enableRateLimit': True,
            'options': {'defaultType': 'swap'},
            'sandbox': config.get('sandbox', True),
        })
        
        # Add OKX demo trading header if needed
        if exchange_id == 'okx' and config.get('sandbox'):
            self.exchange.headers = {'x-simulated-trading': '1'}
    
    async def initialize(self):
        """Load markets before any trading operations"""
        await self.exchange.load_markets()
        self.logger.info(f"Loaded {len(self.exchange.markets)} markets")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type(ccxt.NetworkError)
    )
    async def fetch_funding_rate(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Fetch current funding rate with automatic retry"""
        try:
            funding = await self.exchange.fetch_funding_rate(symbol)
            return {
                'symbol': symbol,
                'funding_rate': funding['fundingRate'],
                'next_funding_time': funding.get('fundingTimestamp'),
                'mark_price': funding.get('markPrice'),
            }
        except ccxt.BadSymbol as e:
            self.logger.error(f"Invalid symbol {symbol}: {e}")
            return None
        except ccxt.NetworkError:
            self.logger.warning(f"Network error fetching {symbol}, retrying...")
            raise
        except ccxt.ExchangeError as e:
            self.logger.error(f"Exchange error: {e}")
            return None
    
    async def fetch_all_funding_rates(self) -> Dict[str, float]:
        """Fetch funding rates for all perpetual markets"""
        rates = {}
        if self.exchange.has.get('fetchFundingRates'):
            try:
                all_rates = await self.exchange.fetch_funding_rates()
                for symbol, data in all_rates.items():
                    if data.get('fundingRate') is not None:
                        rates[symbol] = data['fundingRate']
            except Exception as e:
                self.logger.error(f"Error fetching all funding rates: {e}")
        return rates
    
    async def get_balance(self, currency: str = 'USDT') -> float:
        """Get available balance for trading"""
        try:
            balance = await self.exchange.fetch_balance()
            return float(balance.get('free', {}).get(currency, 0))
        except Exception as e:
            self.logger.error(f"Error fetching balance: {e}")
            return 0.0
    
    async def create_market_order(
        self, symbol: str, side: str, amount: float, 
        reduce_only: bool = False
    ) -> Optional[Dict]:
        """Place market order with error handling"""
        try:
            params = {'reduceOnly': reduce_only} if reduce_only else {}
            order = await self.exchange.create_order(
                symbol=symbol,
                type='market',
                side=side,
                amount=amount,
                params=params
            )
            self.logger.info(f"Order filled: {side} {amount} {symbol} @ {order.get('average')}")
            return order
        except ccxt.InsufficientFunds as e:
            self.logger.error(f"Insufficient funds: {e}")
            return None
        except ccxt.InvalidOrder as e:
            self.logger.error(f"Invalid order: {e}")
            return None
        except Exception as e:
            self.logger.error(f"Error creating order: {e}")
            return None
    
    async def get_positions(self) -> List[Dict]:
        """Get all open positions"""
        try:
            positions = await self.exchange.fetch_positions()
            return [p for p in positions if float(p.get('contracts', 0)) != 0]
        except Exception as e:
            self.logger.error(f"Error fetching positions: {e}")
            return []
    
    async def close(self):
        await self.exchange.close()
