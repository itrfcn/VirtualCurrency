from flask import jsonify, request
from routes import price_bp
from core.collector import get_exchange_gainers_losers, clear_gainers_losers_cache


@price_bp.route('/hot', methods=['GET'])
def hot():
    """
    涨幅榜/暴跌榜资源
    GET /api/hot?exchange=okx&limit=10&refresh=false
    """
    exchange = request.args.get('exchange')
    limit = request.args.get('limit', 10, type=int)
    refresh = request.args.get('refresh', 'false').lower() == 'true'

    if not exchange:
        return jsonify({'error': '缺少 exchange 参数'}), 400

    if refresh:
        clear_gainers_losers_cache(exchange)

    result = get_exchange_gainers_losers(exchange, limit)
    if result is None:
        return jsonify({'error': f'无法获取 {exchange} 的涨跌榜数据'}), 404

    return jsonify(result)


@price_bp.route('/hot/gainers', methods=['GET'])
def gainers():
    """
    涨幅榜资源
    GET /api/hot/gainers?exchange=okx&limit=10&refresh=false
    """
    exchange = request.args.get('exchange')
    limit = request.args.get('limit', 10, type=int)
    refresh = request.args.get('refresh', 'false').lower() == 'true'

    if not exchange:
        return jsonify({'error': '缺少 exchange 参数'}), 400

    if refresh:
        clear_gainers_losers_cache(exchange)

    result = get_exchange_gainers_losers(exchange, limit)
    if result is None:
        return jsonify({'error': f'无法获取 {exchange} 的涨幅榜数据'}), 404

    return jsonify({
        'exchange': result['exchange'],
        'type': 'gainers',
        'data': result['gainers'],
        'count': len(result['gainers'])
    })


@price_bp.route('/hot/losers', methods=['GET'])
def losers():
    """
    暴跌榜资源
    GET /api/hot/losers?exchange=okx&limit=10&refresh=false
    """
    exchange = request.args.get('exchange')
    limit = request.args.get('limit', 10, type=int)
    refresh = request.args.get('refresh', 'false').lower() == 'true'

    if not exchange:
        return jsonify({'error': '缺少 exchange 参数'}), 400

    if refresh:
        clear_gainers_losers_cache(exchange)

    result = get_exchange_gainers_losers(exchange, limit)
    if result is None:
        return jsonify({'error': f'无法获取 {exchange} 的暴跌榜数据'}), 404

    return jsonify({
        'exchange': result['exchange'],
        'type': 'losers',
        'data': result['losers'],
        'count': len(result['losers'])
    })