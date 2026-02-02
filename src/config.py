import os
from dataclasses import dataclass
from dotenv import load_dotenv
import yaml

load_dotenv()

@dataclass
class TradingConfig:
    funding_rate_threshold: float = 0.0003
    min_position_usd: float = 100
    max_position_usd: float = 5000
    max_leverage: float = 3.0
    check_interval_seconds: int = 300
    liquidation_buffer: float = 0.15

@dataclass 
class ExchangeConfig:
    api_key: str
    secret: str
    password: str = None
    sandbox: bool = True

class Config:
    def __init__(self, config_path: str = "config/config.yaml"):
        self.trading = TradingConfig()
        if os.path.exists(config_path):
            with open(config_path) as f:
                cfg = yaml.safe_load(f)
                for key, value in cfg.get('trading', {}).items():
                    if hasattr(self.trading, key):
                        setattr(self.trading, key, value)
    
    def get_exchange(self, name: str, use_testnet: bool = True) -> ExchangeConfig:
        prefix = f"{name.upper()}_{'TESTNET_' if use_testnet else ''}"
        return ExchangeConfig(
            api_key=os.getenv(f"{prefix}API_KEY", ""),
            secret=os.getenv(f"{prefix}SECRET", ""),
            password=os.getenv(f"{prefix}PASSWORD"),
            sandbox=use_testnet
        )
