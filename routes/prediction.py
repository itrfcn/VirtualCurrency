import time
from flask import jsonify, request
from flask import Blueprint
from core.collector import get_historical_data
from config import EXCHANGES_TO_WATCH
import numpy as np

prediction_bp = Blueprint('prediction', __name__, url_prefix='/api/prediction')


def calculate_rsi(data, period=14):
    """计算相对强弱指数(RSI)"""
    if len(data) < period + 1:
        return None
    
    prices = np.array([d['close'] for d in data])
    deltas = np.diff(prices)
    
    gains = deltas.copy()
    gains[gains < 0] = 0
    
    losses = -deltas.copy()
    losses[losses < 0] = 0
    
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])
    
    if avg_loss == 0:
        rsi_values = [100.0] * period
    else:
        rs = avg_gain / avg_loss
        rsi_values = [100 - (100 / (1 + rs))]
    
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        
        if avg_loss == 0:
            rsi = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))
        
        rsi_values.append(rsi)
    
    return rsi_values


def calculate_ma(data, period=20):
    """计算移动平均线(MA)"""
    if len(data) < period:
        return None
    
    prices = np.array([d['close'] for d in data])
    ma_values = []
    
    for i in range(len(prices)):
        if i < period - 1:
            ma_values.append(None)
        else:
            ma_values.append(np.mean(prices[i-period+1:i+1]))
    
    return ma_values


def calculate_macd(data, short_period=12, long_period=26, signal_period=9):
    """计算MACD指标"""
    if len(data) < long_period + signal_period:
        return None, None, None
    
    prices = np.array([d['close'] for d in data])
    
    # 计算EMA
    def ema(values, period):
        ema_values = []
        multiplier = 2 / (period + 1)
        ema_values.append(values[0])
        
        for i in range(1, len(values)):
            ema = (values[i] - ema_values[-1]) * multiplier + ema_values[-1]
            ema_values.append(ema)
        
        return np.array(ema_values)
    
    ema_short = ema(prices, short_period)
    ema_long = ema(prices, long_period)
    
    macd_line = ema_short - ema_long
    signal_line = ema(macd_line, signal_period)
    histogram = macd_line - signal_line
    
    return macd_line, signal_line, histogram


def predict_trend(data, lookback_period=60):
    """
    基于技术指标预测涨跌趋势
    :param data: 历史K线数据
    :param lookback_period: 回溯周期
    :return: 预测结果 {'trend': 'up'|'down'|'neutral', 'confidence': 0-1, 'indicators': {...}}
    """
    if len(data) < lookback_period:
        return {
            'trend': 'neutral',
            'confidence': 0.0,
            'error': '数据不足，至少需要{}条数据'.format(lookback_period)
        }
    
    # 使用最近的数据
    recent_data = data[-lookback_period:]
    
    # 计算指标
    rsi_values = calculate_rsi(recent_data)
    ma_20 = calculate_ma(recent_data, 20)
    ma_50 = calculate_ma(recent_data, 50)
    macd_line, signal_line, histogram = calculate_macd(recent_data)
    
    # 获取最新值
    current_price = recent_data[-1]['close']
    prev_price = recent_data[-2]['close'] if len(recent_data) > 1 else current_price
    
    # 价格变化
    price_change = (current_price - prev_price) / prev_price * 100
    
    # 趋势分数（-1到1）
    trend_score = 0
    indicators = {}
    
    # RSI分析
    if rsi_values:
        current_rsi = rsi_values[-1]
        indicators['rsi'] = current_rsi
        
        if current_rsi < 30:
            trend_score += 0.3  # 超卖，可能上涨
            indicators['rsi_signal'] = 'oversold'
        elif current_rsi > 70:
            trend_score -= 0.3  # 超买，可能下跌
            indicators['rsi_signal'] = 'overbought'
        else:
            indicators['rsi_signal'] = 'neutral'
    
    # MA分析
    if ma_20 and ma_50 and ma_20[-1] and ma_50[-1]:
        indicators['ma_20'] = ma_20[-1]
        indicators['ma_50'] = ma_50[-1]
        
        if ma_20[-1] > ma_50[-1]:
            trend_score += 0.2  # 黄金交叉
            indicators['ma_signal'] = 'golden_cross'
        elif ma_20[-1] < ma_50[-1]:
            trend_score -= 0.2  # 死亡交叉
            indicators['ma_signal'] = 'death_cross'
        else:
            indicators['ma_signal'] = 'neutral'
        
        # 价格与MA的关系
        if current_price > ma_20[-1]:
            trend_score += 0.1
        else:
            trend_score -= 0.1
    
    # MACD分析
    if macd_line is not None and len(macd_line) > 0:
        current_macd = macd_line[-1]
        current_signal = signal_line[-1] if signal_line is not None and len(signal_line) > 0 else 0
        current_histogram = histogram[-1] if histogram is not None and len(histogram) > 0 else 0
        
        indicators['macd'] = current_macd
        indicators['macd_signal'] = current_signal
        indicators['macd_histogram'] = current_histogram
        
        if current_macd > current_signal:
            trend_score += 0.2
            indicators['macd_signal'] = 'bullish'
        else:
            trend_score -= 0.2
            indicators['macd_signal'] = 'bearish'
    
    # 最近价格趋势
    recent_prices = [d['close'] for d in recent_data[-20:]]
    if len(recent_prices) >= 2:
        trend_slope = np.polyfit(range(len(recent_prices)), recent_prices, 1)[0]
        indicators['trend_slope'] = trend_slope
        
        if trend_slope > 0:
            trend_score += 0.1 * (trend_slope / np.mean(recent_prices) * 1000)
        else:
            trend_score -= 0.1 * abs(trend_slope / np.mean(recent_prices) * 1000)
    
    # 归一化分数
    max_abs_score = 1.0  # 最大可能分数
    trend_score = max(min(trend_score, max_abs_score), -max_abs_score)
    
    # 确定趋势和置信度
    if trend_score > 0.2:
        trend = 'up'
    elif trend_score < -0.2:
        trend = 'down'
    else:
        trend = 'neutral'
    
    # 计算置信度（基于指标的完整性）
    indicator_count = sum(1 for k in ['rsi', 'ma_20', 'macd'] if k in indicators)
    confidence = min(0.3 + indicator_count * 0.2 + abs(trend_score) * 0.2, 0.95)
    
    return {
        'trend': trend,
        'confidence': round(confidence, 2),
        'trend_score': round(trend_score, 2),
        'current_price': current_price,
        'price_change_percent': round(price_change, 2),
        'indicators': indicators,
        'lookback_period': lookback_period,
        'data_points': len(data)
    }


@prediction_bp.route('/trend', methods=['GET'])
def trend_prediction():
    """
    预测货币涨跌趋势
    GET /api/prediction/trend?exchange=okx&symbol=BTC&timeframe=1h&limit=200
    
    参数:
    - exchange: 交易所（必填）
    - symbol: 交易对（必填），如 BTC/USDT 或 BTC
    - timeframe: 时间周期（可选），默认1h
    - limit: 数据条数（可选），默认200
    
    返回:
    - trend: up/down/neutral
    - confidence: 置信度 0-1
    - indicators: 技术指标详情
    """
    exchange = request.args.get('exchange')
    symbol = request.args.get('symbol')
    timeframe = request.args.get('timeframe', '1h')
    limit = int(request.args.get('limit', 200))
    
    # 参数验证
    if not exchange:
        return jsonify({'error': '缺少 exchange 参数'}), 400
    if not symbol:
        return jsonify({'error': '缺少 symbol 参数'}), 400
    if exchange not in EXCHANGES_TO_WATCH:
        return jsonify({'error': f'不支持的交易所: {exchange}'}), 400
    
    # 获取历史数据
    try:
        df = get_historical_data(exchange, symbol, timeframe, limit)
        if df is None or df.empty:
            return jsonify({'error': f'无法获取 {exchange} 的 {symbol} 历史数据'}), 500
        
        # 转换为字典列表
        data = df.to_dict('records')
        
        # 执行预测
        result = predict_trend(data, lookback_period=min(limit, 100))
        
        return jsonify({
            'exchange': exchange,
            'symbol': symbol,
            'timeframe': timeframe,
            'timestamp': int(time.time() * 1000),
            **result
        })
    
    except Exception as e:
        return jsonify({'error': f'预测失败: {str(e)}'}), 500


@prediction_bp.route('/indicators', methods=['GET'])
def get_indicators():
    """
    获取技术指标详情
    GET /api/prediction/indicators?exchange=okx&symbol=BTC&timeframe=1h&limit=100
    """
    exchange = request.args.get('exchange')
    symbol = request.args.get('symbol')
    timeframe = request.args.get('timeframe', '1h')
    limit = int(request.args.get('limit', 100))
    
    if not exchange or not symbol:
        return jsonify({'error': '缺少 exchange 或 symbol 参数'}), 400
    
    try:
        df = get_historical_data(exchange, symbol, timeframe, limit)
        if df is None or df.empty:
            return jsonify({'error': f'无法获取历史数据'}), 500
        
        # 转换为字典列表
        data = df.to_dict('records')
        
        rsi_values = calculate_rsi(data)
        ma_20 = calculate_ma(data, 20)
        ma_50 = calculate_ma(data, 50)
        macd_line, signal_line, histogram = calculate_macd(data)
        
        return jsonify({
            'exchange': exchange,
            'symbol': symbol,
            'timeframe': timeframe,
            'indicators': {
                'rsi': rsi_values[-5:] if rsi_values else None,
                'ma_20': ma_20[-5:] if ma_20 else None,
                'ma_50': ma_50[-5:] if ma_50 else None,
                'macd': {
                    'macd_line': macd_line[-5:].tolist() if macd_line is not None else None,
                    'signal_line': signal_line[-5:].tolist() if signal_line is not None else None,
                    'histogram': histogram[-5:].tolist() if histogram is not None else None
                }
            },
            'latest_price': data[-1]['close'] if data else None,
            'timestamp': int(time.time() * 1000)
        })
    
    except Exception as e:
        return jsonify({'error': f'获取指标失败: {str(e)}'}), 500