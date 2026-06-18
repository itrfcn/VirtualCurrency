import asyncio
import logging
from typing import Optional
import pandas as pd
import ccxt
from config import EXCHANGES_TO_WATCH, proxy_url

logger = logging.getLogger(__name__)


class HistoryCollector:
    def __init__(self, proxy: Optional[str] = None):
        self.proxy = proxy
        self.exchanges = {}

    def _get_exchange(self, exchange_id: str):
        if exchange_id not in self.exchanges:
            exchange_class = getattr(ccxt, exchange_id)
            exchange = exchange_class({
                'enableRateLimit': True,
                'options': {'defaultType': 'spot'}
            })
            if self.proxy:
                exchange.proxies = {'http': self.proxy, 'https': self.proxy}
            self.exchanges[exchange_id] = exchange
        return self.exchanges[exchange_id]

    def _normalize_symbol(self, symbol: str, exchange_id: str) -> str:
        ccxt_symbol = symbol.replace('-', '/').upper()
        if '/' not in ccxt_symbol:
            ccxt_symbol = f"{ccxt_symbol}/USDT"
        if exchange_id in ('coinbase', 'kraken') and '/USDT' in ccxt_symbol:
            ccxt_symbol = ccxt_symbol.replace('/USDT', '/USD')
        return ccxt_symbol

    def _check_symbol_exists(self, exchange_id: str, symbol: str) -> bool:
        """检查交易对是否存在"""
        try:
            exchange = self._get_exchange(exchange_id)
            exchange.loadMarkets()
            ccxt_symbol = self._normalize_symbol(symbol, exchange_id)
            return ccxt_symbol in exchange.markets
        except Exception:
            return False

    async def get_historical(
        self,
        exchange_id: str,
        symbol: str,
        timeframe: str = '1m',
        limit: int = 100
    ) -> Optional[pd.DataFrame]:
        if exchange_id not in EXCHANGES_TO_WATCH:
            return None

        try:
            exchange = self._get_exchange(exchange_id)
            ccxt_symbol = self._normalize_symbol(symbol, exchange_id)
            await asyncio.to_thread(exchange.loadMarkets)
            
            # 检查交易对是否存在
            if ccxt_symbol not in exchange.markets:
                logger.warning(f"{exchange_id} 不支持交易对: {ccxt_symbol}")
                return None
            
            ohlcv = await asyncio.to_thread(
                exchange.fetch_ohlcv, ccxt_symbol, timeframe, limit=limit
            )
            if not ohlcv:
                logger.warning(f"{exchange_id} 未返回历史数据: {ccxt_symbol}")
                return None

            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = df['timestamp'].astype(int)
            for col in ['open', 'high', 'low', 'close', 'volume']:
                df[col] = df[col].astype(float)
            df['datetime'] = pd.to_datetime(df['timestamp'], unit='ms', utc=True).dt.tz_convert('Asia/Shanghai')
            df['datetime'] = df['datetime'].astype(str)
            return df
        except ccxt.BadSymbol as e:
            logger.warning(f"{exchange_id} 不支持的交易对: {symbol}")
            return None
        except ccxt.ExchangeError as e:
            logger.warning(f"{exchange_id} 交易所错误: {str(e)[:100]}")
            return None
        except Exception as e:
            logger.error(f"{exchange_id} 历史数据获取失败: {str(e)[:100]}")
            return None

    async def get_multi_historical(
        self,
        symbol: str,
        timeframe: str = '1h',
        limit: int = 100
    ) -> dict:
        tasks = [
            self.get_historical(ex, symbol, timeframe, limit)
            for ex in EXCHANGES_TO_WATCH
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return {
            ex: df for ex, df in zip(EXCHANGES_TO_WATCH, results)
            if df is not None and not isinstance(df, Exception)
        }

    async def close(self):
        for exchange in self.exchanges.values():
            try:
                await exchange.close()
            except Exception:
                pass
        self.exchanges.clear()


class UnifiedHistoryLib:
    _instances = {}

    def __new__(cls, proxy: Optional[str] = None):
        thread_id = threading.current_thread().ident
        key = (thread_id, proxy)
        if key not in cls._instances:
            cls._instances[key] = super().__new__(cls)
            cls._instances[key]._initialized = False
        return cls._instances[key]

    def __init__(self, proxy: Optional[str] = None):
        if getattr(self, '_initialized', False):
            return
        self._collector = HistoryCollector(proxy)
        self._initialized = True

    async def get_historical(self, exchange_id: str, symbol: str, timeframe: str = '1h', limit: int = 100):
        return await self._collector.get_historical(exchange_id, symbol, timeframe, limit)

    async def get_multi_historical(self, symbol: str, timeframe: str = '1h', limit: int = 100):
        return await self._collector.get_multi_historical(symbol, timeframe, limit)

    async def close(self):
        await self._collector.close()


import threading