from flask import jsonify, request
from routes import price_bp
from core.collector import (
    get_exchange_price,
    get_all_exchange_prices,
    get_historical_data,
    get_market_overview,
    get_net_spread_analysis
)


@price_bp.route('/prices', methods=['GET'])
def prices():
    """
    价格资源
    - GET /api/prices?symbol=BTC&exchange=okx  单个交易所价格
    - GET /api/prices?symbol=BTC              所有交易所价格
    """
    symbol = request.args.get('symbol')
    exchange = request.args.get('exchange')

    if not symbol:
        return jsonify({'error': '缺少 symbol 参数'}), 400

    if exchange:
        price = get_exchange_price(exchange, symbol)
        if price is None:
            return jsonify({'error': f'无法获取 {exchange} 的 {symbol} 价格'}), 404
        return jsonify({
            'symbol': symbol.upper(),
            'exchange': exchange,
            'price': price
        })
    else:
        results = get_all_exchange_prices(symbol)
        return jsonify({
            'symbol': symbol.upper(),
            'prices': results,
            'count': len([v for v in results.values() if v is not None])
        })


@price_bp.route('/prices/history', methods=['GET'])
def prices_history():
    """
    历史K线资源
    GET /api/prices/history?exchange=okx&coin=BTC&timeframe=1h&limit=100
    """
    exchange = request.args.get('exchange')
    coin = request.args.get('coin')
    timeframe = request.args.get('timeframe', '1h')
    limit = request.args.get('limit', 100, type=int)

    if not exchange or not coin:
        return jsonify({'error': '缺少 exchange 或 coin 参数'}), 400

    df = get_historical_data(exchange, coin, timeframe, limit)
    if df is None:
        return jsonify({'error': f'无法获取 {exchange} 的 {coin} 历史数据'}), 404

    return jsonify({
        'exchange': exchange,
        'symbol': coin.upper(),
        'timeframe': timeframe,
        'data': df.to_dict(orient='records')
    })


@price_bp.route('/prices/market', methods=['GET'])
def prices_market():
    """
    市场概况资源
    GET /api/prices/market?exchange=okx&symbol=BTC
    """
    exchange = request.args.get('exchange')
    symbol = request.args.get('symbol')

    if not exchange or not symbol:
        return jsonify({'error': '缺少 exchange 或 symbol 参数'}), 400

    info = get_market_overview(exchange, symbol)
    if info is None:
        return jsonify({'error': f'无法获取 {exchange} 的市场概况'}), 404
    return jsonify(info)


@price_bp.route('/prices/overview', methods=['GET'])
def prices_overview():
    """
    市场概览资源（获取所有交易所的市场概览）
    GET /api/prices/overview?exchange=okx&symbol=BTC
    """
    exchange = request.args.get('exchange')
    symbol = request.args.get('symbol', 'BTC')

    if exchange:
        # 获取指定交易所的市场概览
        info = get_market_overview(exchange, symbol)
        if info is None:
            return jsonify({'error': f'无法获取 {exchange} 的市场概览'}), 404
        return jsonify(info)
    else:
        # 获取所有主要交易所的市场概览
        exchanges = ['okx', 'binance', 'coinbase', 'bitget', 'kraken']
        results = {}
        for ex in exchanges:
            info = get_market_overview(ex, symbol)
            if info:
                results[ex] = info
        return jsonify({
            'symbol': symbol.upper(),
            'exchanges': results,
            'count': len(results)
        })


@price_bp.route('/prices/spread', methods=['GET'])
def prices_spread():
    """
    价差分析资源
    GET /api/prices/spread?symbol=BTC
    """
    symbol = request.args.get('symbol', 'BTC')

    # 分析主要交易对之间的价差
    exchanges = ['okx', 'binance', 'coinbase', 'bitget', 'kraken']
    prices = {}

    for ex in exchanges:
        info = get_market_overview(ex, symbol)
        if info and 'last_price' in info:
            prices[ex] = info['last_price']

    if len(prices) < 2:
        return jsonify({'error': '无法获取足够的数据进行价差分析'}), 404

    price_values = list(prices.values())
    max_price = max(price_values)
    min_price = min(price_values)
    avg_price = sum(price_values) / len(price_values)

    max_ex = [k for k, v in prices.items() if v == max_price][0]
    min_ex = [k for k, v in prices.items() if v == min_price][0]

    return jsonify({
        'symbol': symbol.upper(),
        'prices': prices,
        'analysis': {
            'max_price': max_price,
            'max_exchange': max_ex,
            'min_price': min_price,
            'min_exchange': min_ex,
            'avg_price': avg_price,
            'spread': max_price - min_price,
            'spread_percent': ((max_price - min_price) / avg_price) * 100
        }
    })


@price_bp.route('/arbitrage', methods=['POST'])
def arbitrage():
    """
    套利分析资源
    POST /api/arbitrage
    Body: {"ex_a": "okx", "ex_b": "coinbase", "symbol": "BTC"}
    """
    data = request.get_json()
    if not data:
        return jsonify({'error': '请求体不能为空'}), 400

    ex_a = data.get('ex_a')
    ex_b = data.get('ex_b')
    symbol = data.get('symbol')

    if not all([ex_a, ex_b, symbol]):
        return jsonify({'error': '缺少 ex_a、ex_b 或 symbol 参数'}), 400

    result = get_net_spread_analysis(ex_a, ex_b, symbol)
    if result is None:
        return jsonify({'error': f'无法计算 {ex_a} 与 {ex_b} 的套利分析'}), 404
    return jsonify(result)