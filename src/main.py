import asyncio
import logging
import os
import signal
from src.config import Config
from src.utils.logger import setup_logger
from src.exchanges.base_handler import ExchangeHandler
from src.strategies.funding_arbitrage import FundingArbitrageStrategy
from src.strategies.paper_trading import PaperTradingEngine
from src.utils.risk_manager import RiskManager, RiskLimits

shutdown_event = asyncio.Event()

def signal_handler(sig, frame):
    logging.info("Shutting down...")
    shutdown_event.set()

signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

async def main():
    config = Config()
    logger = setup_logger("bot")
    logger.info("Starting Funding Rate Arbitrage Bot")
    
    # Initialize exchange handlers
    # Defaulting to Bybit for now as per plan
    api_key_env = 'BYBIT_TESTNET_API_KEY' if config.trading.funding_rate_threshold > 0 else 'BYBIT_API_KEY' # Simple check
    
    exchange_config = config.get_exchange('bybit', use_testnet=True) # Force testnet for safety initially
    
    spot_handler = ExchangeHandler('bybit', {'api_key': exchange_config.api_key, 'secret': exchange_config.secret, 'sandbox': exchange_config.sandbox})
    futures_handler = ExchangeHandler('bybit', {'api_key': exchange_config.api_key, 'secret': exchange_config.secret, 'sandbox': exchange_config.sandbox})

    await spot_handler.initialize()
    await futures_handler.initialize()
    
    strategy = FundingArbitrageStrategy(spot_handler, futures_handler, config.trading)
    
    paper_mode = True # Default to paper mode
    if paper_mode:
        paper_engine = PaperTradingEngine()
        logger.info("Running in PAPER TRADING mode")

    logger.info("Bot initialized and running...")

    while not shutdown_event.is_set():
        try:
            logger.info("Scanning for opportunities...")
            opportunities = await strategy.scan_opportunities()
            
            for opp in opportunities[:5]:
                logger.info(f"Found: {opp.symbol} Funding: {opp.funding_rate:.4%} APY: {opp.annualized_return:.2f}%")
                
                if paper_mode:
                    # In paper mode, we just simulate entry if conditions met
                    # Simplified logic: just open if not already open
                    
                    # Fetch price
                    ticker = await futures_handler.exchange.fetch_ticker(opp.symbol)
                    price = ticker['last']
                    
                    if opp.symbol not in paper_engine.positions:
                        paper_engine.open_position(opp.symbol, config.trading.min_position_usd, price, opp.funding_rate)
            
            # If in paper mode, we also need to simulate funding payments occasionally
            # In a real loop, we'd check time. Here we rely on scanning loop
            
            if paper_mode:
                paper_engine.save_results("data/paper_trading_results.json")
            
            await asyncio.sleep(config.trading.check_interval_seconds)
            
        except Exception as e:
            logger.error(f"Error in main loop: {e}", exc_info=True)
            await asyncio.sleep(60)

    logger.info("Closing exchanges...")
    await spot_handler.close()
    await futures_handler.close()
    
    if paper_mode:
        paper_engine.save_results("data/paper_trading_results.json")
        
    logger.info("Bot shutdown complete.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
