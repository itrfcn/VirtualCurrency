import time
import logging
from flask import jsonify, request
from flask import Blueprint
from core.collector import get_exchange_instance
from config import EXCHANGES_TO_WATCH

coins_bp = Blueprint('coins', __name__, url_prefix='/api/coins')

logger = logging.getLogger(__name__)


def get_all_coins_from_exchange(exchange_id: str) -> dict:
    """获取交易所全部币种列表"""
    exchange = get_exchange_instance(exchange_id)
    if not exchange:
        return {'error': f'无法连接交易所 {exchange_id}'}
    
    try:
        # 加载市场数据
        markets = exchange.load_markets()
        
        if not markets:
            return {'error': f'{exchange_id} 无市场数据'}
        
        # 分类整理币种
        spot_coins = []
        futures_coins = []
        other_coins = []
        
        for symbol, market in markets.items():
            coin_info = {
                'symbol': symbol,
                'base': market.get('base', ''),
                'quote': market.get('quote', ''),
                'active': market.get('active', False),
                'type': market.get('type', 'spot'),
                'contract': market.get('contract', False),
                'taker_fee': market.get('taker', 0),
                'maker_fee': market.get('maker', 0),
                'precision': {
                    'price': market.get('precision', {}).get('price'),
                    'amount': market.get('precision', {}).get('amount')
                },
                'limits': {
                    'amount': market.get('limits', {}).get('amount', {}).get('min'),
                    'price': market.get('limits', {}).get('price', {}).get('min'),
                    'cost': market.get('limits', {}).get('cost', {}).get('min')
                }
            }
            
            # 按类型分类
            market_type = market.get('type', 'spot')
            if market_type == 'spot':
                spot_coins.append(coin_info)
            elif market_type in ['future', 'swap', 'option']:
                futures_coins.append(coin_info)
            else:
                other_coins.append(coin_info)
        
        # 统计信息
        stats = {
            'total_count': len(markets),
            'spot_count': len(spot_coins),
            'futures_count': len(futures_coins),
            'active_count': sum(1 for m in markets.values() if m.get('active', False)),
            'usdt_pairs': sum(1 for s in markets.keys() if 'USDT' in s),
            'usd_pairs': sum(1 for s in markets.keys() if 'USD' in s and 'USDT' not in s),
            'btc_pairs': sum(1 for s in markets.keys() if 'BTC' in s and s != 'BTC/USDT'),
            'eth_pairs': sum(1 for s in markets.keys() if 'ETH' in s and s != 'ETH/USDT')
        }
        
        # 获取热门币种（USDT交易对）
        popular_usdt = [c for c in spot_coins if c['quote'] == 'USDT' and c['active']][:50]
        
        return {
            'exchange': exchange_id,
            'timestamp': int(time.time() * 1000),
            'stats': stats,
            'popular_usdt_pairs': popular_usdt,
            'spot_coins': spot_coins,
            'futures_coins': futures_coins,
            'other_coins': other_coins
        }
    
    except Exception as e:
        logger.error(f"{exchange_id} 获取币种失败: {str(e)}")
        return {'error': f'获取币种失败: {str(e)}'}


def get_coins_by_quote(exchange_id: str, quote_currency: str = 'USDT') -> dict:
    """获取指定计价货币的所有币种"""
    exchange = get_exchange_instance(exchange_id)
    if not exchange:
        return {'error': f'无法连接交易所 {exchange_id}'}
    
    try:
        markets = exchange.load_markets()
        
        if not markets:
            return {'error': f'{exchange_id} 无市场数据'}
        
        # 过滤指定计价货币的交易对
        filtered_coins = []
        for symbol, market in markets.items():
            if market.get('quote', '') == quote_currency and market.get('active', False):
                coin_info = {
                    'symbol': symbol,
                    'base': market.get('base', ''),
                    'quote': market.get('quote', ''),
                    'active': True,
                    'taker_fee': market.get('taker', 0),
                    'maker_fee': market.get('maker', 0)
                }
                filtered_coins.append(coin_info)
        
        # 按币种名称排序
        filtered_coins.sort(key=lambda x: x['base'])
        
        return {
            'exchange': exchange_id,
            'quote_currency': quote_currency,
            'timestamp': int(time.time() * 1000),
            'total_count': len(filtered_coins),
            'coins': filtered_coins
        }
    
    except Exception as e:
        logger.error(f"{exchange_id} 获取{quote_currency}交易对失败: {str(e)}")
        return {'error': f'获取交易对失败: {str(e)}'}


def search_coin(exchange_id: str, keyword: str) -> dict:
    """搜索币种"""
    exchange = get_exchange_instance(exchange_id)
    if not exchange:
        return {'error': f'无法连接交易所 {exchange_id}'}
    
    try:
        markets = exchange.load_markets()
        
        if not markets:
            return {'error': f'{exchange_id} 无市场数据'}
        
        keyword_upper = keyword.upper()
        results = []
        
        for symbol, market in markets.items():
            # 搜索匹配
            base = market.get('base', '').upper()
            quote = market.get('quote', '').upper()
            
            if keyword_upper in base or keyword_upper in symbol.upper():
                coin_info = {
                    'symbol': symbol,
                    'base': market.get('base', ''),
                    'quote': market.get('quote', ''),
                    'active': market.get('active', False),
                    'type': market.get('type', 'spot'),
                    'taker_fee': market.get('taker', 0),
                    'maker_fee': market.get('maker', 0)
                }
                results.append(coin_info)
        
        return {
            'exchange': exchange_id,
            'keyword': keyword,
            'timestamp': int(time.time() * 1000),
            'total_count': len(results),
            'results': results[:100]  # 限制返回100个结果
        }
    
    except Exception as e:
        logger.error(f"{exchange_id} 搜索币种失败: {str(e)}")
        return {'error': f'搜索失败: {str(e)}'}


def get_all_exchanges_coins() -> dict:
    """获取所有交易所的币种统计"""
    all_stats = {}
    
    for exchange_id in EXCHANGES_TO_WATCH:
        try:
            result = get_all_coins_from_exchange(exchange_id)
            if 'error' not in result:
                all_stats[exchange_id] = {
                    'total_count': result['stats']['total_count'],
                    'spot_count': result['stats']['spot_count'],
                    'futures_count': result['stats']['futures_count'],
                    'active_count': result['stats']['active_count'],
                    'usdt_pairs': result['stats']['usdt_pairs']
                }
            else:
                all_stats[exchange_id] = {'error': result['error']}
        except Exception as e:
            all_stats[exchange_id] = {'error': str(e)}
    
    # 计算汇总
    total_all = sum(s.get('total_count', 0) for s in all_stats.values() if 'error' not in s)
    total_usdt = sum(s.get('usdt_pairs', 0) for s in all_stats.values() if 'error' not in s)
    
    return {
        'timestamp': int(time.time() * 1000),
        'exchanges': all_stats,
        'summary': {
            'exchanges_count': len(EXCHANGES_TO_WATCH),
            'total_coins_all_exchanges': total_all,
            'total_usdt_pairs': total_usdt
        }
    }


# 预设热门币种列表（用于自动补全）
POPULAR_COINS = [
    {'symbol': 'BTC', 'name': 'Bitcoin'},
    {'symbol': 'ETH', 'name': 'Ethereum'},
    {'symbol': 'SOL', 'name': 'Solana'},
    {'symbol': 'XRP', 'name': 'Ripple'},
    {'symbol': 'DOGE', 'name': 'Dogecoin'},
    {'symbol': 'BNB', 'name': 'Binance Coin'},
    {'symbol': 'ADA', 'name': 'Cardano'},
    {'symbol': 'MATIC', 'name': 'Polygon'},
    {'symbol': 'DOT', 'name': 'Polkadot'},
    {'symbol': 'AVAX', 'name': 'Avalanche'},
    {'symbol': 'LINK', 'name': 'Chainlink'},
    {'symbol': 'UNI', 'name': 'Uniswap'},
    {'symbol': 'LTC', 'name': 'Litecoin'},
    {'symbol': 'BCH', 'name': 'Bitcoin Cash'},
    {'symbol': 'XLM', 'name': 'Stellar'},
    {'symbol': 'TRX', 'name': 'TRON'},
    {'symbol': 'ATOM', 'name': 'Cosmos'},
    {'symbol': 'NEAR', 'name': 'Near Protocol'},
    {'symbol': 'SUI', 'name': 'Sui'},
    {'symbol': 'OP', 'name': 'Optimism'},
    {'symbol': 'ARB', 'name': 'Arbitrum'},
    {'symbol': 'ICP', 'name': 'Internet Computer'},
    {'symbol': 'FIL', 'name': 'Filecoin'},
    {'symbol': 'SHIB', 'name': 'Shiba Inu'},
    {'symbol': 'LUNA', 'name': 'Terra'},
]


# ==================== API接口 ====================

@coins_bp.route('/list', methods=['GET'])
def get_coins_list():
    """
    获取币种列表（用于自动补全）
    GET /api/coins/list
    
    返回:
    - 热门币种列表
    """
    return jsonify({
        'timestamp': int(time.time() * 1000),
        'count': len(POPULAR_COINS),
        'coins': POPULAR_COINS
    })


@coins_bp.route('/all', methods=['GET'])
def get_all_coins():
    """
    获取交易所全部币种
    GET /api/coins/all?exchange=okx
    
    参数:
    - exchange: 交易所ID（必填）
    
    返回:
    - 全部币种列表（现货、合约分类）
    - 统计信息
    - 热门USDT交易对
    """
    exchange = request.args.get('exchange')
    
    if not exchange:
        return jsonify({'error': '缺少 exchange 参数'}), 400
    
    if exchange not in EXCHANGES_TO_WATCH:
        return jsonify({'error': f'不支持的交易所: {exchange}'}), 400
    
    try:
        result = get_all_coins_from_exchange(exchange)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': f'获取失败: {str(e)}'}), 500


@coins_bp.route('/by-quote', methods=['GET'])
def get_coins_quote():
    """
    获取指定计价货币的所有币种
    GET /api/coins/by-quote?exchange=okx&quote=USDT
    
    参数:
    - exchange: 交易所ID（必填）
    - quote: 计价货币（可选，默认USDT）
    
    返回:
    - 指定计价货币的所有交易对
    """
    exchange = request.args.get('exchange')
    quote = request.args.get('quote', 'USDT')
    
    if not exchange:
        return jsonify({'error': '缺少 exchange 参数'}), 400
    
    if exchange not in EXCHANGES_TO_WATCH:
        return jsonify({'error': f'不支持的交易所: {exchange}'}), 400
    
    try:
        result = get_coins_by_quote(exchange, quote)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': f'获取失败: {str(e)}'}), 500


@coins_bp.route('/search', methods=['GET'])
def search_coins():
    """
    搜索币种
    GET /api/coins/search?exchange=okx&keyword=BTC
    
    参数:
    - exchange: 交易所ID（必填）
    - keyword: 搜索关键词（必填）
    
    返回:
    - 匹配的币种列表
    """
    exchange = request.args.get('exchange')
    keyword = request.args.get('keyword')
    
    if not exchange:
        return jsonify({'error': '缺少 exchange 参数'}), 400
    
    if not keyword:
        return jsonify({'error': '缺少 keyword 参数'}), 400
    
    if exchange not in EXCHANGES_TO_WATCH:
        return jsonify({'error': f'不支持的交易所: {exchange}'}), 400
    
    try:
        result = search_coin(exchange, keyword)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': f'搜索失败: {str(e)}'}), 500


@coins_bp.route('/stats', methods=['GET'])
def get_coins_stats():
    """
    获取所有交易所币种统计
    GET /api/coins/stats
    
    返回:
    - 各交易所币种数量统计
    - 汇总信息
    """
    try:
        result = get_all_exchanges_coins()
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': f'获取统计失败: {str(e)}'}), 500


@coins_bp.route('/popular', methods=['GET'])
def get_popular_coins():
    """
    获取热门币种（各交易所USDT交易对）
    GET /api/coins/popular?limit=20
    
    参数:
    - limit: 返回数量（可选，默认20）
    
    返回:
    - 各交易所热门USDT交易对
    """
    limit = int(request.args.get('limit', 20))
    
    popular_all = {}
    
    for exchange_id in EXCHANGES_TO_WATCH:
        try:
            result = get_all_coins_from_exchange(exchange_id)
            if 'error' not in result and 'popular_usdt_pairs' in result:
                popular_all[exchange_id] = result['popular_usdt_pairs'][:limit]
            else:
                popular_all[exchange_id] = []
        except Exception as e:
            popular_all[exchange_id] = {'error': str(e)}
    
    return jsonify({
        'timestamp': int(time.time() * 1000),
        'limit': limit,
        'exchanges': popular_all
    })


@coins_bp.route('/compare', methods=['GET'])
def compare_coins():
    """
    对比各交易所支持的币种
    GET /api/coins/compare?symbol=BTC
    
    参数:
    - symbol: 币种名称（可选，默认对比所有）
    
    返回:
    - 各交易所是否支持该币种
    """
    symbol = request.args.get('symbol')
    
    if symbol:
        # 对比单个币种
        symbol_upper = symbol.upper()
        support_status = {}
        
        for exchange_id in EXCHANGES_TO_WATCH:
            try:
                exchange = get_exchange_instance(exchange_id)
                if exchange:
                    markets = exchange.load_markets()
                    # 查找该币种的交易对
                    pairs = [s for s in markets.keys() 
                            if markets[s].get('base', '').upper() == symbol_upper 
                            and markets[s].get('active', False)]
                    support_status[exchange_id] = {
                        'supported': len(pairs) > 0,
                        'pairs': pairs,
                        'count': len(pairs)
                    }
            except Exception as e:
                support_status[exchange_id] = {'supported': False, 'error': str(e)}
        
        return jsonify({
            'symbol': symbol_upper,
            'timestamp': int(time.time() * 1000),
            'support_status': support_status
        })
    
    else:
        # 对比所有交易所的币种数量
        return jsonify(get_all_exchanges_coins())