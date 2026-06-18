import time
from flask import jsonify, request
from flask import Blueprint
from core.collector import (
    get_funding_rates,
    get_open_interest,
    get_liquidations,
    get_futures_summary,
    clear_futures_cache
)
from config import EXCHANGES_TO_WATCH

futures_bp = Blueprint('futures', __name__, url_prefix='/api/futures')


@futures_bp.route('/funding-rates', methods=['GET'])
def funding_rates():
    """
    获取合约资金费率
    GET /api/futures/funding-rates?exchange=okx&symbol=BTC/USDT
    GET /api/futures/funding-rates?exchange=okx
    GET /api/futures/funding-rates
    """
    exchange = request.args.get('exchange')
    symbol = request.args.get('symbol')

    if exchange:
        if exchange not in EXCHANGES_TO_WATCH:
            return jsonify({'error': f'不支持的交易所: {exchange}'}), 400
        
        rates = get_funding_rates(exchange, symbol)
        if rates is None:
            return jsonify({'error': f'无法获取 {exchange} 的资金费率'}), 500
        
        return jsonify({
            'exchange': exchange,
            'symbol': symbol or 'all',
            'funding_rates': rates,
            'count': len(rates),
            'timestamp': int(time.time() * 1000)
        })
    else:
        results = {}
        for ex in EXCHANGES_TO_WATCH:
            rates = get_funding_rates(ex, symbol)
            if rates:
                results[ex] = {
                    'funding_rates': rates,
                    'count': len(rates)
                }
        
        return jsonify({
            'symbol': symbol or 'all',
            'exchanges': results,
            'timestamp': int(time.time() * 1000)
        })


@futures_bp.route('/open-interest', methods=['GET'])
def open_interest():
    """
    获取合约持仓量
    GET /api/futures/open-interest?exchange=okx&symbol=BTC/USDT
    GET /api/futures/open-interest?exchange=okx
    GET /api/futures/open-interest
    """
    exchange = request.args.get('exchange')
    symbol = request.args.get('symbol')

    if exchange:
        if exchange not in EXCHANGES_TO_WATCH:
            return jsonify({'error': f'不支持的交易所: {exchange}'}), 400
        
        data = get_open_interest(exchange, symbol)
        if data is None:
            return jsonify({'error': f'无法获取 {exchange} 的持仓量'}), 500
        
        return jsonify({
            'exchange': exchange,
            'symbol': symbol or 'all',
            'open_interest': data,
            'count': len(data),
            'timestamp': int(time.time() * 1000)
        })
    else:
        results = {}
        for ex in EXCHANGES_TO_WATCH:
            data = get_open_interest(ex, symbol)
            if data:
                results[ex] = {
                    'open_interest': data,
                    'count': len(data)
                }
        
        return jsonify({
            'symbol': symbol or 'all',
            'exchanges': results,
            'timestamp': int(time.time() * 1000)
        })


@futures_bp.route('/liquidations', methods=['GET'])
def liquidations():
    """
    获取实时爆仓数据
    GET /api/futures/liquidations?exchange=okx&symbol=BTC/USDT
    GET /api/futures/liquidations?exchange=okx
    GET /api/futures/liquidations
    """
    exchange = request.args.get('exchange')
    symbol = request.args.get('symbol')

    if exchange:
        if exchange not in EXCHANGES_TO_WATCH:
            return jsonify({'error': f'不支持的交易所: {exchange}'}), 400
        
        data = get_liquidations(exchange, symbol)
        if data is None:
            return jsonify({'error': f'无法获取 {exchange} 的爆仓数据'}), 500
        
        return jsonify({
            'exchange': exchange,
            'symbol': symbol or 'all',
            **data
        })
    else:
        results = {}
        total_long = 0
        total_short = 0
        
        for ex in EXCHANGES_TO_WATCH:
            data = get_liquidations(ex, symbol)
            if data:
                results[ex] = data
                total_long += data.get('total_long_usd', 0)
                total_short += data.get('total_short_usd', 0)
        
        return jsonify({
            'symbol': symbol or 'all',
            'exchanges': results,
            'summary': {
                'total_long_usd': total_long,
                'total_short_usd': total_short,
                'total_usd': total_long + total_short
            },
            'timestamp': int(time.time() * 1000)
        })


@futures_bp.route('/summary', methods=['GET'])
def summary():
    """
    获取合约综合数据（资金费率+持仓量+爆仓）
    GET /api/futures/summary?exchange=okx&symbol=BTC/USDT
    GET /api/futures/summary?exchange=okx
    GET /api/futures/summary
    GET /api/futures/summary?refresh=true  强制刷新缓存
    """
    exchange = request.args.get('exchange')
    symbol = request.args.get('symbol')
    refresh = request.args.get('refresh', 'false').lower() == 'true'

    # 强制刷新时清除缓存
    if refresh:
        clear_futures_cache(exchange)

    if exchange:
        if exchange not in EXCHANGES_TO_WATCH:
            return jsonify({'error': f'不支持的交易所: {exchange}'}), 400
        
        data = get_futures_summary(exchange, symbol)
        if data is None:
            return jsonify({'error': f'无法获取 {exchange} 的合约数据'}), 500
        
        data['symbol'] = symbol or 'all'
        return jsonify(data)
    else:
        results = {}
        for ex in EXCHANGES_TO_WATCH:
            data = get_futures_summary(ex, symbol)
            if data:
                data['symbol'] = symbol or 'all'
                results[ex] = data
        
        return jsonify({
            'symbol': symbol or 'all',
            'exchanges': results,
            'timestamp': int(time.time() * 1000)
        })