import asyncio
import ccxt.async_support as ccxt
import os
from dotenv import load_dotenv

load_dotenv()

async def verify_connection():
    print("Connecting to Bybit Testnet...")
    
    # Check if API keys are set
    api_key = os.getenv('BYBIT_TESTNET_API_KEY')
    secret = os.getenv('BYBIT_TESTNET_SECRET')
    
    if not api_key or not secret:
        print("⚠️  Warning: BYBIT_TESTNET_API_KEY or BYBIT_TESTNET_SECRET not found in .env")
        print("Running in public mode (no account access)...")
    
    exchange = ccxt.bybit({
        'apiKey': api_key,
        'secret': secret,
        'sandbox': True,
        'enableRateLimit': True,
        'options': {'defaultType': 'swap'}
    })
    
    try:
        # Test 1: Connection
        await exchange.load_markets()
        print(f"✅ Connected - {len(exchange.markets)} markets loaded")
        
        # Test 2: Balance (if keys exist)
        if api_key and secret:
            balance = await exchange.fetch_balance()
            usdt = balance.get('USDT', {}).get('free', 0)
            print(f"✅ Balance: {usdt} USDT")
        else:
            print("⏭️  Skipping balance check (no keys)")
        
        # Test 3: Funding rate
        symbol = 'BTC/USDT:USDT'
        funding = await exchange.fetch_funding_rate(symbol)
        print(f"✅ Funding rate for {symbol}: {funding['fundingRate']:.4%}")
        
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        await exchange.close()

if __name__ == "__main__":
    asyncio.run(verify_connection())
