import time
import logging
import numpy as np
from flask import jsonify, request
from flask import Blueprint
from core.collector import get_historical_data, get_all_exchange_prices, get_exchange_instance
from config import EXCHANGES_TO_WATCH

analytics_bp = Blueprint('analytics', __name__, url_prefix='/api/analytics')

logger = logging.getLogger(__name__)


# ==================== 指标引擎 ====================

def calculate_ma(data: list, period: int = 20) -> list:
    """计算移动平均线 (Moving Average)"""
    if not data or len(data) < period:
        return []
    
    closes = [d['close'] for d in data]
    ma_values = []
    
    for i in range(period - 1, len(closes)):
        ma = sum(closes[i - period + 1:i + 1]) / period
        ma_values.append(ma)
    
    return ma_values


def calculate_ema(data: list, period: int = 20) -> list:
    """计算指数移动平均线 (Exponential Moving Average)"""
    if not data or len(data) < period:
        return []
    
    closes = [d['close'] for d in data]
    ema_values = []
    
    # 初始EMA使用SMA
    initial_sma = sum(closes[:period]) / period
    ema_values.append(initial_sma)
    
    # EMA计算系数
    multiplier = 2 / (period + 1)
    
    for i in range(period, len(closes)):
        ema = (closes[i] - ema_values[-1]) * multiplier + ema_values[-1]
        ema_values.append(ema)
    
    return ema_values


def calculate_rsi(data: list, period: int = 14) -> list:
    """计算相对强弱指数 (Relative Strength Index)"""
    if not data or len(data) < period + 1:
        return []
    
    closes = [d['close'] for d in data]
    rsi_values = []
    
    # 计算价格变化
    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    
    # 分离上涨和下跌
    gains = [d if d > 0 else 0 for d in deltas]
    losses = [-d if d < 0 else 0 for d in deltas]
    
    # 初始平均
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    
    # 第一个RSI
    if avg_loss == 0:
        rsi_values.append(100)
    else:
        rs = avg_gain / avg_loss
        rsi_values.append(100 - (100 / (1 + rs)))
    
    # 后续RSI使用平滑平均
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        
        if avg_loss == 0:
            rsi_values.append(100)
        else:
            rs = avg_gain / avg_loss
            rsi_values.append(100 - (100 / (1 + rs)))
    
    return rsi_values


def calculate_macd(data: list, fast_period: int = 12, slow_period: int = 26, signal_period: int = 9) -> dict:
    """计算MACD指标 (Moving Average Convergence Divergence)"""
    if not data or len(data) < slow_period + signal_period:
        return {'macd_line': [], 'signal_line': [], 'histogram': []}
    
    # 计算快线EMA和慢线EMA
    fast_ema = calculate_ema(data, fast_period)
    slow_ema = calculate_ema(data, slow_period)
    
    # 对齐数据长度
    offset = slow_period - fast_period
    if offset > 0:
        fast_ema = fast_ema[offset:]
    
    # MACD线 = 快线EMA - 慢线EMA
    macd_line = [fast_ema[i] - slow_ema[i] for i in range(len(slow_ema))]
    
    # 信号线 = MACD线的EMA
    macd_data = [{'close': m} for m in macd_line]
    signal_line = calculate_ema(macd_data, signal_period)
    
    # 柱状图 = MACD线 - 信号线
    signal_offset = len(macd_line) - len(signal_line)
    histogram = [macd_line[i + signal_offset] - signal_line[i] for i in range(len(signal_line))]
    
    return {
        'macd_line': macd_line[-len(signal_line):],
        'signal_line': signal_line,
        'histogram': histogram
    }


def calculate_bollinger_bands(data: list, period: int = 20, std_dev: float = 2.0) -> dict:
    """计算布林带 (Bollinger Bands)"""
    if not data or len(data) < period:
        return {'upper': [], 'middle': [], 'lower': []}
    
    closes = [d['close'] for d in data]
    upper = []
    middle = []
    lower = []
    
    for i in range(period - 1, len(closes)):
        window = closes[i - period + 1:i + 1]
        sma = sum(window) / period
        std = np.std(window)
        
        middle.append(sma)
        upper.append(sma + std_dev * std)
        lower.append(sma - std_dev * std)
    
    return {
        'upper': upper,
        'middle': middle,
        'lower': lower
    }


def calculate_atr(data: list, period: int = 14) -> list:
    """计算平均真实波动幅度 (Average True Range)"""
    if not data or len(data) < period + 1:
        return []
    
    # 计算真实波动幅度
    tr_values = []
    for i in range(1, len(data)):
        high = data[i]['high']
        low = data[i]['low']
        prev_close = data[i - 1]['close']
        
        tr = max(
            high - low,
            abs(high - prev_close),
            abs(low - prev_close)
        )
        tr_values.append(tr)
    
    # 计算ATR（使用平滑平均）
    atr_values = []
    initial_atr = sum(tr_values[:period]) / period
    atr_values.append(initial_atr)
    
    for i in range(period, len(tr_values)):
        atr = (atr_values[-1] * (period - 1) + tr_values[i]) / period
        atr_values.append(atr)
    
    return atr_values


def calculate_volume_profile(data: list) -> dict:
    """计算成交量分布"""
    if not data:
        return {'total_volume': 0, 'avg_volume': 0, 'volume_trend': 'neutral'}
    
    volumes = [d['volume'] for d in data]
    total_volume = sum(volumes)
    avg_volume = total_volume / len(volumes)
    
    # 计算最近成交量趋势
    recent_avg = sum(volumes[-10:]) / 10 if len(volumes) >= 10 else avg_volume
    volume_ratio = recent_avg / avg_volume
    
    if volume_ratio > 1.5:
        trend = 'increasing'
    elif volume_ratio < 0.5:
        trend = 'decreasing'
    else:
        trend = 'stable'
    
    return {
        'total_volume': total_volume,
        'avg_volume': avg_volume,
        'recent_avg_volume': recent_avg,
        'volume_ratio': round(volume_ratio, 2),
        'volume_trend': trend
    }


# ==================== 跨平台溢价计算 ====================

def calculate_cross_platform_premium(symbol: str = 'BTC') -> dict:
    """计算跨平台溢价"""
    prices = get_all_exchange_prices(symbol)
    
    if not prices:
        return {'error': '无法获取价格数据'}
    
    # 过滤有效价格
    valid_prices = {k: v for k, v in prices.items() if v is not None}
    
    if not valid_prices:
        return {'error': '所有交易所价格获取失败'}
    
    # 计算基准价格（加权平均）
    base_price = sum(valid_prices.values()) / len(valid_prices)
    
    # 计算各平台溢价
    premiums = {}
    for exchange, price in valid_prices.items():
        premium_percent = ((price - base_price) / base_price) * 100
        premiums[exchange] = {
            'price': price,
            'premium_percent': round(premium_percent, 2),
            'premium_absolute': round(price - base_price, 2)
        }
    
    # Coinbase溢价（作为参考）
    coinbase_premium = premiums.get('coinbase', {})
    
    # 找出最高和最低溢价
    sorted_premiums = sorted(premiums.items(), key=lambda x: x[1]['premium_percent'])
    lowest = sorted_premiums[0]
    highest = sorted_premiums[-1]
    
    return {
        'symbol': symbol,
        'base_price': round(base_price, 2),
        'premiums': premiums,
        'coinbase_premium': coinbase_premium,
        'lowest_premium': {
            'exchange': lowest[0],
            **lowest[1]
        },
        'highest_premium': {
            'exchange': highest[0],
            **highest[1]
        },
        'spread_range': round(highest[1]['premium_percent'] - lowest[1]['premium_percent'], 2),
        'timestamp': int(time.time() * 1000)
    }


# ==================== 聚合统计 ====================

def get_volume_weighted_price(symbol: str = 'BTC') -> dict:
    """计算成交量加权全网均价"""
    volume_data = {}
    price_data = {}
    
    for exchange_id in EXCHANGES_TO_WATCH:
        try:
            exchange = get_exchange_instance(exchange_id)
            if exchange:
                # 获取24小时交易量数据
                ticker = exchange.fetch_ticker(f"{symbol}/USDT" if '/' not in symbol else symbol)
                if ticker:
                    price_data[exchange_id] = ticker['last']
                    volume_data[exchange_id] = ticker['baseVolume'] or 0
        except Exception as e:
            logger.error(f"{exchange_id} 获取交易量失败: {str(e)}")
    
    if not volume_data or not price_data:
        return {'error': '无法获取交易量数据'}
    
    # 过滤有效数据
    valid_data = {k: (price_data[k], volume_data[k]) for k in price_data if volume_data.get(k, 0) > 0}
    
    if not valid_data:
        return {'error': '无有效交易量数据'}
    
    # 计算加权均价
    total_volume = sum(v for _, v in valid_data.values())
    weighted_price = sum(p * v for p, v in valid_data.values()) / total_volume
    
    # 计算各平台占比
    volume_distribution = {}
    for exchange, (price, volume) in valid_data.items():
        volume_percent = (volume / total_volume) * 100
        volume_distribution[exchange] = {
            'price': price,
            'volume': volume,
            'volume_percent': round(volume_percent, 2),
            'price_deviation': round(((price - weighted_price) / weighted_price) * 100, 2)
        }
    
    return {
        'symbol': symbol,
        'weighted_price': round(weighted_price, 2),
        'total_volume': round(total_volume, 2),
        'volume_distribution': volume_distribution,
        'exchanges_count': len(valid_data),
        'timestamp': int(time.time() * 1000)
    }


def calculate_network_heat(symbol: str = 'BTC') -> dict:
    """计算全网热度"""
    # 获取各平台数据
    heat_scores = {}
    total_volume = 0
    total_trades = 0
    price_changes = {}
    
    for exchange_id in EXCHANGES_TO_WATCH:
        try:
            exchange = get_exchange_instance(exchange_id)
            if exchange:
                ticker = exchange.fetch_ticker(f"{symbol}/USDT" if '/' not in symbol else symbol)
                if ticker:
                    volume = ticker['baseVolume'] or 0
                    trades = ticker.get('info', {}).get('tradeCount', 0) or 0
                    price_change = ticker.get('percentage', 0) or 0
                    
                    total_volume += volume
                    total_trades += trades
                    price_changes[exchange_id] = price_change
                    
                    # 热度评分 = 交易量权重 + 交易次数权重 + 价格波动权重
                    # 这里使用相对评分
                    heat_scores[exchange_id] = {
                        'volume': volume,
                        'trades': trades,
                        'price_change_percent': price_change
                    }
        except Exception as e:
            logger.error(f"{exchange_id} 热度数据获取失败: {str(e)}")
    
    if not heat_scores:
        return {'error': '无法获取热度数据'}
    
    # 计算综合热度指数
    avg_price_change = sum(price_changes.values()) / len(price_changes) if price_changes else 0
    
    # 热度指数计算（0-100）
    # 基于交易量分布均匀度、价格波动、交易活跃度
    volume_entropy = 0
    if total_volume > 0:
        for data in heat_scores.values():
            p = data['volume'] / total_volume
            if p > 0:
                volume_entropy -= p * np.log2(p)
    
    # 熵值越大，分布越均匀（热度越高）
    max_entropy = np.log2(len(heat_scores))
    distribution_score = (volume_entropy / max_entropy) * 40 if max_entropy > 0 else 0
    
    # 价格波动贡献
    volatility_score = min(abs(avg_price_change) * 10, 30)
    
    # 交易活跃度贡献
    activity_score = min(total_trades / 100000, 30)
    
    heat_index = distribution_score + volatility_score + activity_score
    
    # 热度等级
    if heat_index > 70:
        heat_level = '极热'
    elif heat_index > 50:
        heat_level = '高热'
    elif heat_index > 30:
        heat_level = '中等'
    elif heat_index > 10:
        heat_level = '低'
    else:
        heat_level = '冷清'
    
    return {
        'symbol': symbol,
        'heat_index': round(heat_index, 2),
        'heat_level': heat_level,
        'total_volume': round(total_volume, 2),
        'total_trades': total_trades,
        'avg_price_change_percent': round(avg_price_change, 2),
        'distribution_score': round(distribution_score, 2),
        'volatility_score': round(volatility_score, 2),
        'activity_score': round(activity_score, 2),
        'exchange_details': heat_scores,
        'timestamp': int(time.time() * 1000)
    }


# ==================== API接口 ====================

@analytics_bp.route('/indicators', methods=['GET'])
def get_indicators():
    """
    获取技术指标
    GET /api/analytics/indicators?exchange=okx&symbol=BTC&timeframe=1h&limit=200
    
    返回: MA, EMA, RSI, MACD, 布林带, ATR等指标
    """
    exchange = request.args.get('exchange', 'okx')
    symbol = request.args.get('symbol', 'BTC')
    timeframe = request.args.get('timeframe', '1h')
    limit = int(request.args.get('limit', 200))
    
    if exchange not in EXCHANGES_TO_WATCH:
        return jsonify({'error': f'不支持的交易所: {exchange}'}), 400
    
    try:
        df = get_historical_data(exchange, symbol, timeframe, limit)
        if df is None or df.empty:
            return jsonify({'error': '无法获取历史数据'}), 500
        
        data = df.to_dict('records')
        
        # 计算各项指标
        indicators = {
            'exchange': exchange,
            'symbol': symbol,
            'timeframe': timeframe,
            'timestamp': int(time.time() * 1000),
            'current_price': data[-1]['close'] if data else None,
            'ma': {
                'ma_5': calculate_ma(data, 5)[-5:] if len(data) >= 5 else [],
                'ma_10': calculate_ma(data, 10)[-5:] if len(data) >= 10 else [],
                'ma_20': calculate_ma(data, 20)[-5:] if len(data) >= 20 else [],
                'ma_50': calculate_ma(data, 50)[-5:] if len(data) >= 50 else [],
            },
            'ema': {
                'ema_12': calculate_ema(data, 12)[-5:] if len(data) >= 12 else [],
                'ema_26': calculate_ema(data, 26)[-5:] if len(data) >= 26 else [],
            },
            'rsi': {
                'rsi_14': calculate_rsi(data, 14)[-5:] if len(data) >= 15 else [],
                'latest_rsi': calculate_rsi(data, 14)[-1] if len(data) >= 15 else None,
            },
            'macd': calculate_macd(data),
            'bollinger_bands': {
                'latest': {
                    'upper': calculate_bollinger_bands(data)['upper'][-1] if len(data) >= 20 else None,
                    'middle': calculate_bollinger_bands(data)['middle'][-1] if len(data) >= 20 else None,
                    'lower': calculate_bollinger_bands(data)['lower'][-1] if len(data) >= 20 else None,
                }
            },
            'atr': {
                'atr_14': calculate_atr(data, 14)[-5:] if len(data) >= 15 else [],
                'latest_atr': calculate_atr(data, 14)[-1] if len(data) >= 15 else None,
            },
            'volume_profile': calculate_volume_profile(data),
            'data_points': len(data)
        }
        
        return jsonify(indicators)
    
    except Exception as e:
        return jsonify({'error': f'计算指标失败: {str(e)}'}), 500


@analytics_bp.route('/premium', methods=['GET'])
def get_premium():
    """
    获取跨平台溢价
    GET /api/analytics/premium?symbol=BTC
    
    返回各交易所相对于基准价格的溢价百分比
    """
    symbol = request.args.get('symbol', 'BTC')
    
    try:
        result = calculate_cross_platform_premium(symbol)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': f'计算溢价失败: {str(e)}'}), 500


@analytics_bp.route('/weighted-price', methods=['GET'])
def get_weighted_price():
    """
    获取成交量加权全网均价
    GET /api/analytics/weighted-price?symbol=BTC
    
    返回按各平台成交量占比加权计算的真实全网均价
    """
    symbol = request.args.get('symbol', 'BTC')
    
    try:
        result = get_volume_weighted_price(symbol)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': f'计算加权均价失败: {str(e)}'}), 500


@analytics_bp.route('/heat', methods=['GET'])
def get_heat():
    """
    获取全网热度
    GET /api/analytics/heat?symbol=BTC
    
    返回全网热度指数（基于交易量分布、价格波动、交易活跃度）
    """
    symbol = request.args.get('symbol', 'BTC')
    
    try:
        result = calculate_network_heat(symbol)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': f'计算热度失败: {str(e)}'}), 500


@analytics_bp.route('/summary', methods=['GET'])
def get_summary():
    """
    获取综合分析摘要
    GET /api/analytics/summary?exchange=okx&symbol=BTC
    
    返回技术指标 + 溢价 + 加权均价 + 热度的综合分析
    """
    exchange = request.args.get('exchange', 'okx')
    symbol = request.args.get('symbol', 'BTC')
    timeframe = request.args.get('timeframe', '1h')
    
    try:
        # 获取各项数据
        df = get_historical_data(exchange, symbol, timeframe, 100)
        data = df.to_dict('records') if df is not None and not df.empty else []
        
        premium_data = calculate_cross_platform_premium(symbol)
        weighted_price_data = get_volume_weighted_price(symbol)
        heat_data = calculate_network_heat(symbol)
        
        # 计算关键指标
        rsi = calculate_rsi(data, 14)[-1] if len(data) >= 15 else None
        macd = calculate_macd(data)
        latest_macd = macd['histogram'][-1] if macd['histogram'] else None
        
        # 综合判断
        signals = []
        if rsi:
            if rsi > 70:
                signals.append('RSI超买，可能回调')
            elif rsi < 30:
                signals.append('RSI超卖，可能反弹')
        
        if latest_macd:
            if latest_macd > 0:
                signals.append('MACD多头信号')
            elif latest_macd < 0:
                signals.append('MACD空头信号')
        
        if weighted_price_data.get('weighted_price') and premium_data.get('base_price'):
            deviation = ((weighted_price_data['weighted_price'] - premium_data['base_price']) / premium_data['base_price']) * 100
            if abs(deviation) > 0.5:
                signals.append(f'加权均价偏离基准价格 {round(deviation, 2)}%')
        
        return jsonify({
            'exchange': exchange,
            'symbol': symbol,
            'timestamp': int(time.time() * 1000),
            'current_price': data[-1]['close'] if data else None,
            'key_indicators': {
                'rsi': rsi,
                'macd_histogram': latest_macd,
            },
            'premium_analysis': {
                'base_price': premium_data.get('base_price'),
                'coinbase_premium': premium_data.get('coinbase_premium'),
                'spread_range': premium_data.get('spread_range'),
            },
            'weighted_price': weighted_price_data.get('weighted_price'),
            'total_volume': weighted_price_data.get('total_volume'),
            'heat_index': heat_data.get('heat_index'),
            'heat_level': heat_data.get('heat_level'),
            'signals': signals,
            'data_sources': {
                'premium': premium_data.get('exchanges_count', 0),
                'volume': weighted_price_data.get('exchanges_count', 0),
                'heat': len(heat_data.get('exchange_details', {}))
            }
        })
    
    except Exception as e:
        return jsonify({'error': f'综合分析失败: {str(e)}'}), 500