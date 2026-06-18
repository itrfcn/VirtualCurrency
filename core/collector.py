import ccxt
import logging
import pandas as pd
import os
import time
from typing import Optional, Dict, Any, List
from datetime import datetime

# 配置日志格式
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# 导入配置文件
from config import COMMON_CONFIG, EXCHANGES_TO_WATCH

USD_EXCHANGES = {'coinbase', 'kraken'}
_exchange_cache = {}
_gainers_losers_cache = {}  # 缓存涨跌榜数据，格式: {exchange_id: {'data': ..., 'timestamp': ...}}
CACHE_EXPIRE_SECONDS = 60 * 5  # 缓存有效期5分钟


def get_exchange_instance(exchange_id: str) -> Optional[ccxt.Exchange]:
    """单例模式获取交易所实例，减少内存开销和连接耗时"""
    if exchange_id not in _exchange_cache:
        try:
            exchange_class = getattr(ccxt, exchange_id, None)
            if not exchange_class:
                logging.error(f"未找到交易所组件: {exchange_id}")
                return None
            # 实例化并开启限频保护
            instance = exchange_class(COMMON_CONFIG)
            instance.enableRateLimit = True
            _exchange_cache[exchange_id] = instance
        except Exception as e:
            logging.error(f"初始化 {exchange_id} 异常: {e}")
            return None
    return _exchange_cache.get(exchange_id)


def normalize_symbol(symbol_input: str, exchange_id: str) -> str:
    """标准化交易对：自动补全 + 平台适配"""
    s = symbol_input.upper().replace('-', '/')  # 支持 BTC-USDT 这种输入习惯
    if '/' not in s:
        s = f"{s}/USDT"

    # 自动处理 USD/USDT 差异
    if exchange_id in USD_EXCHANGES and '/USDT' in s:
        s = s.replace('/USDT', '/USD')
    return s


def get_exchange_price(exchange_id: str, symbol_input: str = 'BTC') -> Optional[float]:
    """获取单点价格，带完备的异常捕获"""
    exchange = get_exchange_instance(exchange_id)
    if not exchange:
        return None

    try:
        symbol = normalize_symbol(symbol_input, exchange_id)
        ticker = exchange.fetch_ticker(symbol)
        # 安全取值，防止 key 不存在或为 None
        price = ticker.get('last')
        return float(price) if price else None
    except ccxt.NetworkError as e:
        logging.warning(f"{exchange_id} 网络错误: {str(e)[:80]}")
        return None
    except ccxt.ExchangeError as e:
        logging.warning(f"{exchange_id} 交易所错误: {str(e)[:80]}")
        return None
    except Exception as e:
        logging.debug(f"{exchange_id} 采集失败: {str(e)[:50]}")  # 调试级日志
        return None


def get_all_exchange_prices(symbol_input: str = 'BTC') -> Dict[str, Optional[float]]:
    """全网比价核心函数"""
    return {eid: get_exchange_price(eid, symbol_input) for eid in EXCHANGES_TO_WATCH}


def get_historical_data(exchange_id: str, coin: str = 'BTC',
                        timeframe: str = '1h', limit: int = 100) -> Optional[pd.DataFrame]:
    """获取历史 K 线，转化为 Pandas DataFrame"""
    exchange = get_exchange_instance(exchange_id)
    if not exchange:
        return None

    try:
        symbol = normalize_symbol(coin, exchange_id)
        ohlcv = exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
        if not ohlcv:
            logging.warning(f"{exchange_id} 未返回历史数据")
            return None

        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        # 统一转换为北京时间
        df['datetime'] = pd.to_datetime(df['timestamp'], unit='ms', utc=True).dt.tz_convert('Asia/Shanghai')
        return df
    except ccxt.NetworkError as e:
        logging.error(f"{exchange_id} 历史数据网络错误: {str(e)[:80]}")
        return None
    except ccxt.ExchangeError as e:
        logging.error(f"{exchange_id} 历史数据交易所错误: {str(e)[:80]}")
        return None
    except Exception as e:
        logging.warning(f"{exchange_id} 历史数据获取异常: {e}")
        return None


def get_market_overview(exchange_id: str, symbol_input: str = 'BTC') -> Optional[Dict[str, Any]]:
    """
    综合概况：聚合价格、深度、手续费
    利用已有的缓存实例，大幅提升速度
    """
    exchange = get_exchange_instance(exchange_id)
    if not exchange:
        return None

    symbol = normalize_symbol(symbol_input, exchange_id)
    try:
        # 1. 获取深度 (只取前5档，减少网络开销)
        orderbook = exchange.fetch_order_book(symbol, limit=5)
        bid = orderbook['bids'][0][0] if orderbook['bids'] else None
        ask = orderbook['asks'][0][0] if orderbook['asks'] else None

        # 2. 获取手续费 (使用 market() 而非 load_markets()，性能更优)
        market_info = exchange.market(symbol)
        taker_fee = market_info.get('taker', 0.001)  # 默认千一

        return {
            'exchange': exchange_id,
            'symbol': symbol,
            'last_price': (bid + ask) / 2 if (bid and ask) else None,
            'bid': bid,
            'ask': ask,
            'spread': (ask - bid) if (ask and bid) else 0,
            'taker_fee': taker_fee
        }
    except ccxt.NetworkError as e:
        logging.error(f"{exchange_id} 概况获取网络错误: {str(e)[:80]}")
        return None
    except ccxt.ExchangeError as e:
        logging.error(f"{exchange_id} 概况获取交易所错误: {str(e)[:80]}")
        return None
    except Exception as e:
        logging.error(f"{exchange_id} 概况获取失败: {e}")
        return None


# --- 战神专场：自动化数据持久化 ---
def save_to_csv(data_dict: dict, filename: str = "../data/market_log.csv"):
    """将采集到的价格字典追加到 CSV"""
    df = pd.DataFrame([data_dict])
    df['recorded_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    file_exists = os.path.isfile(filename)
    df.to_csv(filename, mode='a', index=False, header=not file_exists, encoding='utf-8')


def get_net_spread_analysis(ex_a: str, ex_b: str, symbol: str = 'BTC') -> Optional[Dict[str, Any]]:
    """
    计算两个交易所之间的【净价差】（扣除手续费后）
    :return: 包含价差分析的字典，失败返回 None
    """
    # 1. 获取两个平台的价格概况
    info_a = get_market_overview(ex_a, symbol)
    info_b = get_market_overview(ex_b, symbol)

    # 2. 验证数据有效性
    if not info_a or not info_b:
        logging.warning(f"无法获取 {ex_a} 或 {ex_b} 的市场概况")
        return None

    if not info_a.get('last_price') or not info_b.get('last_price'):
        logging.warning(f"{ex_a} 或 {ex_b} 价格数据无效")
        return None

    # 3. 提取价格和手续费
    price_a = info_a['last_price']
    fee_a = info_a['taker_fee']

    price_b = info_b['last_price']
    fee_b = info_b['taker_fee']

    # 4. 计算从 A 买入，到 B 卖出的净利润
    # 成本 = A价格 * (1 + 手续费)
    # 收入 = B价格 * (1 - 手续费)
    cost = price_a * (1 + fee_a)
    revenue = price_b * (1 - fee_b)
    net_profit = revenue - cost
    net_roi = (net_profit / cost) * 100 if cost > 0 else 0

    return {
        'route': f"{ex_a} -> {ex_b}",
        'price_a': price_a,
        'price_b': price_b,
        'gross_spread': price_b - price_a,
        'fee_a': fee_a,
        'fee_b': fee_b,
        'net_profit': net_profit,
        'net_roi_percent': net_roi,
        'is_profitable': net_profit > 0
    }


def get_exchange_gainers_losers(exchange_id: str, limit: int = 10, max_symbols: int = 200) -> Optional[Dict[str, Any]]:
    """
    获取交易所涨幅榜和暴跌榜（带缓存优化）
    :param exchange_id: 交易所ID
    :param limit: 返回数量
    :param max_symbols: 最大获取交易对数量（限制请求时间）
    :return: 包含 gainers(涨幅榜) 和 losers(暴跌榜) 的字典
    """
    # 检查缓存是否有效
    cache = _gainers_losers_cache.get(exchange_id)
    if cache and (time.time() - cache['timestamp'] < CACHE_EXPIRE_SECONDS):
        logging.debug(f"使用缓存数据: {exchange_id}")
        return cache['data']

    exchange = get_exchange_instance(exchange_id)
    if not exchange:
        return None

    try:
        start_time = time.time()
        
        # 加载所有市场（可能较慢）
        markets = exchange.load_markets()
        
        # 筛选出需要的交易对
        target_symbols = []
        for symbol in markets.keys():
            # 只保留主流稳定币交易对
            if '/USD' not in symbol and '/USDT' not in symbol and '/BUSD' not in symbol:
                continue
            # 跳过稳定币交易对
            if symbol.startswith('USD') or symbol.startswith('USDT') or symbol.startswith('BUSD'):
                continue
            target_symbols.append(symbol)
            # 限制最大交易对数量，避免请求时间过长
            if len(target_symbols) >= max_symbols:
                break

        # 使用批量获取方式，减少请求次数
        tickers_data = []
        batch_size = 50  # 每批最多获取50个交易对
        max_batches = 4  # 最多获取4批
        
        for i in range(0, min(len(target_symbols), max_batches * batch_size), batch_size):
            batch_symbols = target_symbols[i:i+batch_size]
            try:
                tickers = exchange.fetch_tickers(batch_symbols)
                for symbol, ticker in tickers.items():
                    change_percent = ticker.get('change', 0)
                    if change_percent is not None and change_percent != 0:
                        tickers_data.append({
                            'symbol': symbol,
                            'last_price': ticker.get('last'),
                            'change_percent': change_percent,
                            'quote_volume': ticker.get('quoteVolume'),
                            'base_volume': ticker.get('baseVolume'),
                        })
            except Exception as e:
                logging.debug(f"批量获取失败: {str(e)[:50]}")
                continue

        # 按变化率排序
        tickers_data.sort(key=lambda x: x['change_percent'], reverse=True)

        result = {
            'exchange': exchange_id,
            'gainers': tickers_data[:limit],
            'losers': tickers_data[-limit:] if len(tickers_data) >= limit else tickers_data[::-1][:limit],
            'total_symbols': len(tickers_data),
            'cached': False,
            'fetch_time_ms': int((time.time() - start_time) * 1000)
        }

        # 更新缓存
        _gainers_losers_cache[exchange_id] = {
            'data': result,
            'timestamp': time.time()
        }

        return result
    except ccxt.NetworkError as e:
        logging.error(f"{exchange_id} 网络错误: {str(e)[:80]}")
        return None
    except ccxt.ExchangeError as e:
        logging.error(f"{exchange_id} 交易所错误: {str(e)[:80]}")
        return None
    except Exception as e:
        logging.error(f"{exchange_id} 获取涨跌榜异常: {e}")
        return None


def clear_gainers_losers_cache(exchange_id: str = None):
    """
    清除涨跌榜缓存
    :param exchange_id: 交易所ID，不传则清除所有缓存
    """
    if exchange_id:
        if exchange_id in _gainers_losers_cache:
            del _gainers_losers_cache[exchange_id]
            logging.info(f"已清除 {exchange_id} 的涨跌榜缓存")
    else:
        _gainers_losers_cache.clear()
        logging.info("已清除所有涨跌榜缓存")


def clear_futures_cache(exchange_id: str = None):
    """
    清除合约数据缓存
    :param exchange_id: 交易所ID，不传则清除所有缓存
    """
    if exchange_id:
        keys_to_delete = [k for k in _futures_cache.keys() if k.startswith(f"{exchange_id}:")]
        for k in keys_to_delete:
            del _futures_cache[k]
        logging.info(f"已清除 {exchange_id} 的合约数据缓存")
    else:
        _futures_cache.clear()
        logging.info("已清除所有合约数据缓存")


# ==================== 合约数据采集 ====================
_futures_cache = {}  # 合约数据缓存


def get_funding_rates(exchange_id: str, symbol: str = None) -> Optional[List[Dict[str, Any]]]:
    """
    获取合约资金费率
    :param exchange_id: 交易所ID
    :param symbol: 交易对（可选），如 BTC/USDT
    :return: 资金费率列表
    """
    exchange = get_exchange_instance(exchange_id)
    if not exchange:
        return None

    try:
        markets = exchange.load_markets()
        
        # 筛选合约交易对
        futures_symbols = [sym for sym, info in markets.items() 
                          if info.get('type') == 'swap' or info.get('type') == 'future']
        
        # 如果指定了交易对，进行匹配
        if symbol:
            symbol_upper = symbol.upper()
            # 尝试精确匹配
            matched_symbols = [s for s in futures_symbols 
                             if s.upper() == symbol_upper or 
                                s.upper().startswith(symbol_upper + ':') or
                                s.upper().startswith(symbol_upper.replace('/', ''))]
            if not matched_symbols:
                # 尝试模糊匹配
                matched_symbols = [s for s in futures_symbols 
                                 if symbol_upper.split('/')[0] in s.upper()]
            futures_symbols = matched_symbols[:10]  # 最多返回10个匹配
        
        if not futures_symbols:
            logging.warning(f"{exchange_id} 未找到合约交易对")
            return None

        funding_rates = []
        
        if hasattr(exchange, 'fetchFundingRates'):
            rates = exchange.fetchFundingRates()
            for sym, rate_info in rates.items():
                if sym in futures_symbols:
                    funding_rates.append({
                        'symbol': sym,
                        'funding_rate': rate_info.get('fundingRate'),
                        'funding_rate_percent': rate_info.get('fundingRate') * 100 if rate_info.get('fundingRate') else None,
                        'next_funding_time': rate_info.get('nextFundingTime'),
                        'timestamp': rate_info.get('timestamp')
                    })
        else:
            for sym in futures_symbols[:50]:
                try:
                    ticker = exchange.fetch_ticker(sym)
                    if 'fundingRate' in ticker:
                        funding_rates.append({
                            'symbol': sym,
                            'funding_rate': ticker.get('fundingRate'),
                            'funding_rate_percent': ticker.get('fundingRate') * 100 if ticker.get('fundingRate') else None,
                            'next_funding_time': ticker.get('info', {}).get('nextFundingTime'),
                            'timestamp': ticker.get('timestamp')
                        })
                except Exception as e:
                    logging.debug(f"{exchange_id} 获取 {sym} 资金费率失败: {e}")

        return funding_rates

    except ccxt.NetworkError as e:
        logging.error(f"{exchange_id} 网络错误: {str(e)[:80]}")
        return None
    except ccxt.ExchangeError as e:
        logging.error(f"{exchange_id} 交易所错误: {str(e)[:80]}")
        return None
    except Exception as e:
        logging.error(f"{exchange_id} 获取资金费率异常: {e}")
        return None


def get_open_interest(exchange_id: str, symbol: str = None) -> Optional[List[Dict[str, Any]]]:
    """
    获取合约持仓量
    :param exchange_id: 交易所ID
    :param symbol: 交易对（可选），如 BTC/USDT
    :return: 持仓量列表
    """
    exchange = get_exchange_instance(exchange_id)
    if not exchange:
        return None

    try:
        markets = exchange.load_markets()
        futures_symbols = [sym for sym, info in markets.items() 
                          if info.get('type') == 'swap' or info.get('type') == 'future']
        
        # 如果指定了交易对，进行匹配
        if symbol:
            symbol_upper = symbol.upper()
            matched_symbols = [s for s in futures_symbols 
                             if s.upper() == symbol_upper or 
                                s.upper().startswith(symbol_upper + ':') or
                                symbol_upper.split('/')[0] in s.upper()]
            futures_symbols = matched_symbols[:10]

        if not futures_symbols:
            logging.warning(f"{exchange_id} 未找到合约交易对")
            return None

        open_interest_data = []
        
        if hasattr(exchange, 'fetchOpenInterest'):
            for sym in futures_symbols[:30]:
                try:
                    oi = exchange.fetchOpenInterest(sym)
                    open_interest_data.append({
                        'symbol': sym,
                        'open_interest': oi.get('openInterest'),
                        'open_interest_usd': oi.get('openInterestUsd'),
                        'timestamp': oi.get('timestamp')
                    })
                except Exception as e:
                    logging.debug(f"{exchange_id} 获取 {sym} 持仓量失败: {e}")
        else:
            for sym in futures_symbols[:30]:
                try:
                    ticker = exchange.fetch_ticker(sym)
                    oi = ticker.get('openInterest')
                    if oi:
                        open_interest_data.append({
                            'symbol': sym,
                            'open_interest': oi,
                            'open_interest_usd': None,
                            'timestamp': ticker.get('timestamp')
                        })
                except Exception as e:
                    logging.debug(f"{exchange_id} 获取 {sym} 持仓量失败: {e}")

        return open_interest_data

    except ccxt.NetworkError as e:
        logging.error(f"{exchange_id} 网络错误: {str(e)[:80]}")
        return None
    except ccxt.ExchangeError as e:
        logging.error(f"{exchange_id} 交易所错误: {str(e)[:80]}")
        return None
    except Exception as e:
        logging.error(f"{exchange_id} 获取持仓量异常: {e}")
        return None


def get_liquidations(exchange_id: str, symbol: str = None) -> Optional[Dict[str, Any]]:
    """
    获取实时爆仓数据
    :param exchange_id: 交易所ID
    :param symbol: 交易对（可选），如 BTC/USDT
    :return: 爆仓数据
    """
    exchange = get_exchange_instance(exchange_id)
    if not exchange:
        return None

    try:
        # 先加载市场数据（有些交易所需要）
        exchange.load_markets()
        
        if hasattr(exchange, 'fetchLiquidations'):
            all_liquidations = []
            
            # 获取交易所支持的合约交易对
            futures_symbols = [sym for sym, info in exchange.markets.items() 
                              if info.get('type') == 'swap' or info.get('type') == 'future']
            
            # 根据交易所类型处理
            if exchange_id in ['okx', 'binance', 'bitget']:
                # 这些交易所的fetchLiquidations通常不需要参数
                try:
                    liquidations = exchange.fetchLiquidations()
                    all_liquidations.extend(liquidations)
                except Exception as e:
                    logging.debug(f"{exchange_id} fetchLiquidations无参数调用失败: {e}")
                    # 尝试带参数调用
                    if symbol:
                        try:
                            liq = exchange.fetchLiquidations(symbol)
                            if liq:
                                all_liquidations.extend(liq)
                        except Exception as e2:
                            logging.debug(f"{exchange_id} fetchLiquidations({symbol})失败: {e2}")
                    else:
                        # 尝试一些主流合约
                        test_symbols = ['BTC/USDT', 'ETH/USDT', 'BTC-USDT', 'ETH-USDT', 
                                       'BTC/USDT:USDT', 'ETH/USDT:USDT']
                        for sym in test_symbols:
                            try:
                                liq = exchange.fetchLiquidations(sym)
                                if liq:
                                    all_liquidations.extend(liq)
                            except Exception as e3:
                                pass
            elif exchange_id in ['coinbase', 'kraken']:
                # 这些交易所可能不支持或需要特殊处理
                logging.warning(f"{exchange_id} 爆仓数据接口可能不可用")
                return None
            else:
                # 默认处理
                try:
                    liquidations = exchange.fetchLiquidations()
                    all_liquidations.extend(liquidations)
                except TypeError:
                    # 需要参数
                    if symbol:
                        try:
                            liq = exchange.fetchLiquidations(symbol)
                            all_liquidations.extend(liq)
                        except Exception as e:
                            logging.debug(f"{exchange_id} fetchLiquidations({symbol})失败: {e}")

            # 如果指定了交易对，进行过滤
            if symbol and all_liquidations:
                symbol_upper = symbol.upper()
                all_liquidations = [liq for liq in all_liquidations 
                              if symbol_upper.split('/')[0] in liq.get('symbol', '').upper()]

            result = {
                'data': [],
                'total_long_usd': 0,
                'total_short_usd': 0,
                'total_usd': 0,
                'timestamp': None
            }

            long_sum = 0
            short_sum = 0
            for liq in all_liquidations:
                side = liq.get('side')
                amount = liq.get('amount', 0)
                price = liq.get('price', 0)
                
                usd_value = amount * price if amount and price else 0
                
                result['data'].append({
                    'symbol': liq.get('symbol'),
                    'side': side,
                    'amount': amount,
                    'price': price,
                    'usd_value': usd_value,
                    'timestamp': liq.get('timestamp')
                })

                if side == 'long':
                    long_sum += usd_value
                elif side == 'short':
                    short_sum += usd_value

            result['total_long_usd'] = long_sum
            result['total_short_usd'] = short_sum
            result['total_usd'] = long_sum + short_sum
            result['timestamp'] = all_liquidations[0].get('timestamp') if all_liquidations else None

            return result
        else:
            logging.warning(f"{exchange_id} 不支持 fetchLiquidations 接口")
            return None

    except ccxt.NetworkError as e:
        logging.error(f"{exchange_id} 网络错误: {str(e)[:80]}")
        return None
    except ccxt.ExchangeError as e:
        logging.error(f"{exchange_id} 交易所错误: {str(e)[:80]}")
        return None
    except Exception as e:
        logging.error(f"{exchange_id} 获取爆仓数据异常: {e}")
        return None


def get_futures_summary(exchange_id: str, symbol: str = None) -> Optional[Dict[str, Any]]:
    """
    获取合约综合数据（资金费率+持仓量+爆仓）
    :param exchange_id: 交易所ID
    :param symbol: 交易对（可选），如 BTC/USDT
    :return: 综合数据
    """
    # 检查缓存
    cache_key = f"{exchange_id}:{symbol or 'all'}"
    cache = _futures_cache.get(cache_key)
    if cache and (time.time() - cache['timestamp'] < CACHE_EXPIRE_SECONDS):
        logging.debug(f"使用缓存数据: {cache_key}")
        cache['data']['cached'] = True
        cache['data']['timestamp'] = int(time.time() * 1000)
        return cache['data']
    
    funding_rates = get_funding_rates(exchange_id, symbol)
    open_interest = get_open_interest(exchange_id, symbol)
    liquidations = get_liquidations(exchange_id, symbol)

    result = {
        'exchange': exchange_id,
        'funding_rates': funding_rates,
        'open_interest': open_interest,
        'liquidations': liquidations,
        'timestamp': int(time.time() * 1000),
        'cached': False
    }
    
    # 存入缓存
    _futures_cache[cache_key] = {
        'data': result,
        'timestamp': time.time()
    }
    
    return result


if __name__ == "__main__":
    target = "ETH"
    print(f"\n{'=' * 20} 实时比价看板 {'=' * 20}")
    res = get_all_exchange_prices(target)

    for ex, p in res.items():
        status = f"${p:,.2f}" if p else "连接失败"
        print(f"🏛️ {ex:12} | {status}")

    # 保存一次数据
    save_to_csv(res)
    print(f"\n✅ 数据已同步至本地 CSV")