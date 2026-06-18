import asyncio
import ccxt.async_support as ccxt
import logging
from datetime import datetime
from config import proxy_url

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


class UnifiedCryptoLib:
    def __init__(self, proxy=None):
        self.proxy = proxy
        self.instances = {}

    async def init_exchange(self, name):
        """按需初始化交易所实例"""
        if name in self.instances:
            return self.instances[name]

        ccxt_id = 'coinbaseadvanced' if name == 'coinbase' else name
        try:
            exch_class = getattr(ccxt, ccxt_id)
        except AttributeError:
            logging.error(f"不支持的交易所: {name}")
            return None

        config = {
            'enableRateLimit': True,
            'aiohttp_proxy': self.proxy,
            'headers': {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
        }

        instance = exch_class(config)
        self.instances[name] = instance
        return instance

    async def get_ticker(self, exchange_name, symbol):
        """核心方法：获取统一格式的行情"""
        exchange = await self.init_exchange(exchange_name)
        if not exchange: return None

        ccxt_symbol = symbol.replace('-', '/').upper()
        if '/' not in ccxt_symbol:
            ccxt_symbol = f"{ccxt_symbol}/USDT"
        if exchange_name in ('coinbase', 'kraken') and '/USDT' in ccxt_symbol:
            ccxt_symbol = ccxt_symbol.replace('/USDT', '/USD')

        try:
            ticker = await exchange.fetch_ticker(ccxt_symbol)

            # --- 统一时间处理逻辑 ---
            raw_ts = ticker.get('timestamp')

            if raw_ts:
                # 如果交易所给了时间戳，正常转换
                time_str = datetime.fromtimestamp(raw_ts / 1000).strftime('%Y-%m-%d %H:%M:%S')
            else:
                # 如果交易所没给（如 Kraken），使用当前系统时间，格式保持一致
                time_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            return {
                'exchange': exchange_name.upper(),
                'symbol': symbol,
                # 统一价格格式，确保是数字
                'price': ticker.get('last') or ticker.get('close') or 0.0,
                'time': time_str
            }
        except Exception as e:
            print(f"[{exchange_name}] 获取失败: {e}")
            return None

    async def monitor(self, task_list, interval=1):
        """并发监控任务"""
        print(f"开始监控... 刷新频率: {interval}s")
        while True:
            tasks = [self.get_ticker(ex, sym) for ex, sym in task_list]
            results = await asyncio.gather(*tasks)

            for res in results:
                if res:
                    # 使用同样的填充长度，确保控制台对齐
                    print(
                        f"[{res['exchange']:<12}] {res['symbol']:<10} | 价格: {res['price']:<10} | 时间: {res['time']}")

            print("-" * 70)
            await asyncio.sleep(interval)

    async def close(self):
        """安全关闭连接"""
        for ex in self.instances.values():
            await ex.close()


async def main():
    crypto = UnifiedCryptoLib(proxy=proxy_url)

    my_tasks = [
        ('okx', 'BTC-USDT'),
        ('bitget', 'BTC/USDT'),
        ('kraken', 'BTC/USDT'),
        ('coinbase', 'BTC/USDC')
    ]

    try:
        await crypto.monitor(my_tasks, interval=1)
    finally:
        await crypto.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass