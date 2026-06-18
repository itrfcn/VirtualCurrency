import time
import logging
from flask import jsonify, request
from flask import Blueprint
import requests
from core.collector import get_historical_data, get_all_exchange_prices
from config import EXCHANGES_TO_WATCH, proxy_url

sentiment_bp = Blueprint('sentiment', __name__, url_prefix='/api/sentiment')

logger = logging.getLogger(__name__)

# 代理配置
proxies = {
    'http': proxy_url,
    'https': proxy_url,
}


def fetch_fear_greed_index() -> dict:
    """获取恐惧贪婪指数（来自 Alternative.me）"""
    try:
        response = requests.get('https://api.alternative.me/fng/', timeout=10, proxies=proxies)
        if response.status_code == 200:
            data = response.json()
            data_item = data['data'][0]
            return {
                'source': 'Alternative.me',
                'value': int(data_item['value']),
                'value_classification': data_item['value_classification'],
                'timestamp': int(data_item['timestamp']),
                'time_until_update': int(data_item['time_until_update'])
            }
        else:
            logger.error(f"FNG API返回错误状态码: {response.status_code}")
    except Exception as e:
        logger.error(f"FNG API获取异常: {str(e)}")
    
    # 备用数据源
    return fetch_alternative_fng()


def fetch_alternative_fng() -> dict:
    """备用：从 CoinGecko 计算替代情绪指数"""
    try:
        response = requests.get('https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids=bitcoin,ethereum&order=market_cap_desc&per_page=2&page=1&sparkline=false&price_change_percentage=24h', 
                               timeout=15, proxies=proxies)
        if response.status_code == 200:
            data = response.json()
            if data:
                avg_change = sum(coin.get('price_change_percentage_24h', 0) for coin in data) / len(data)
                fng_value = min(max(50 + avg_change * 3, 10), 90)
                
                classification = 'Extreme Fear' if fng_value < 25 else \
                                'Fear' if fng_value < 45 else \
                                'Neutral' if fng_value < 55 else \
                                'Greed' if fng_value < 75 else 'Extreme Greed'
                
                return {
                    'source': 'CoinGecko (Alternative)',
                    'value': round(fng_value),
                    'value_classification': classification,
                    'timestamp': int(time.time()),
                    'time_until_update': 300,
                    'based_on': 'BTC/ETH 24h price change'
                }
    except Exception as e:
        logger.error(f"备用FNG获取失败: {str(e)}")
    
    return None


def fetch_coin_gecko_data(symbols: list = None) -> dict:
    """从 CoinGecko 获取真实市场数据"""
    if symbols is None:
        symbols = ['bitcoin', 'ethereum', 'solana']
    
    try:
        ids = ','.join(symbols)
        url = f'https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids={ids}&order=market_cap_desc&per_page=100&page=1&sparkline=false&price_change_percentage=24h'
        response = requests.get(url, timeout=15, proxies=proxies)
        if response.status_code == 200:
            data = response.json()
            result = {}
            for coin in data:
                result[coin['id']] = {
                    'name': coin['name'],
                    'symbol': coin['symbol'].upper(),
                    'price': coin['current_price'],
                    'market_cap': coin['market_cap'],
                    'market_cap_rank': coin['market_cap_rank'],
                    '24h_change': coin['price_change_percentage_24h'],
                    'volume_24h': coin['total_volume'],
                    'circulating_supply': coin['circulating_supply']
                }
            return result
    except Exception as e:
        pass
    
    return None


def calculate_market_momentum(data) -> dict:
    """计算市场动量指标"""
    if not data or len(data) < 20:
        return {'momentum': 0, 'volatility': 0, 'trend': 'neutral', 'price_change_percent': 0}
    
    prices = [d['close'] for d in data]
    volumes = [d['volume'] for d in data]
    
    recent_prices = prices[-20:]
    price_change = (recent_prices[-1] - recent_prices[0]) / recent_prices[0] * 100
    
    returns = [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]
    volatility = (sum(r**2 for r in returns) / len(returns)) ** 0.5 * 100
    
    if price_change > 3:
        trend = 'bullish'
        momentum = min(price_change / 5, 1)
    elif price_change < -3:
        trend = 'bearish'
        momentum = max(price_change / -5, -1)
    else:
        trend = 'neutral'
        momentum = 0
    
    return {
        'momentum': round(momentum, 2),
        'volatility': round(volatility, 2),
        'trend': trend,
        'price_change_percent': round(price_change, 2)
    }


def calculate_volume_analysis(data) -> dict:
    """计算交易量分析"""
    if not data or len(data) < 10:
        return {'volume_score': 0, 'volume_trend': 'neutral', 'recent_avg_volume': 0, 'overall_avg_volume': 0, 'volume_ratio': 1}
    
    volumes = [d['volume'] for d in data]
    recent_volumes = volumes[-10:]
    avg_volume = sum(volumes) / len(volumes)
    recent_avg = sum(recent_volumes) / len(recent_volumes)
    
    volume_ratio = recent_avg / avg_volume if avg_volume > 0 else 1
    
    if volume_ratio > 1.5:
        volume_trend = 'high'
        volume_score = min((volume_ratio - 1) * 2, 1)
    elif volume_ratio < 0.5:
        volume_trend = 'low'
        volume_score = max((volume_ratio - 1) * 2, -1)
    else:
        volume_trend = 'normal'
        volume_score = 0
    
    return {
        'volume_score': round(volume_score, 2),
        'volume_trend': volume_trend,
        'recent_avg_volume': round(recent_avg, 2),
        'overall_avg_volume': round(avg_volume, 2),
        'volume_ratio': round(volume_ratio, 2)
    }


def calculate_dominance_index() -> dict:
    """计算BTC和ETH主导地位指数（使用真实数据）"""
    coingecko_data = fetch_coin_gecko_data(['bitcoin', 'ethereum'])
    
    if coingecko_data:
        btc = coingecko_data.get('bitcoin', {})
        eth = coingecko_data.get('ethereum', {})
        
        btc_market_cap = btc.get('market_cap', 0)
        eth_market_cap = eth.get('market_cap', 0)
        
        # 获取总市值
        try:
            response = requests.get('https://api.coingecko.com/api/v3/global', timeout=10, proxies=proxies)
            if response.status_code == 200:
                global_data = response.json()
                total_market_cap = global_data['data']['total_market_cap']['usd']
            else:
                total_market_cap = btc_market_cap + eth_market_cap * 3
        except:
            total_market_cap = btc_market_cap + eth_market_cap * 3
        
        btc_dominance = (btc_market_cap / total_market_cap) * 100 if total_market_cap > 0 else 0
        eth_dominance = (eth_market_cap / total_market_cap) * 100 if total_market_cap > 0 else 0
        
        return {
            'source': 'CoinGecko',
            'btc_dominance': round(btc_dominance, 2),
            'eth_dominance': round(eth_dominance, 2),
            'btc_price': round(btc.get('price', 0), 2),
            'eth_price': round(eth.get('price', 0), 2),
            'btc_market_cap_billion': round(btc_market_cap / 1e9, 2) if btc_market_cap else 0,
            'eth_market_cap_billion': round(eth_market_cap / 1e9, 2) if eth_market_cap else 0,
            'total_market_cap_billion': round(total_market_cap / 1e9, 2) if total_market_cap else 0
        }
    
    return None


def fetch_crypto_news() -> dict:
    """获取真实加密货币新闻"""
    # 尝试获取真实新闻
    try:
        response = requests.get('https://cryptopanic.com/api/v1/posts/?public=true&filter=rising', timeout=10, proxies=proxies)
        if response.status_code == 200:
            data = response.json()
            news_items = []
            for post in data.get('results', [])[:5]:
                sentiment_score = 0
                tags = post.get('tags', [])
                if 'bullish' in tags:
                    sentiment_score = 0.7
                elif 'bearish' in tags:
                    sentiment_score = -0.7
                elif 'neutral' in tags:
                    sentiment_score = 0
                
                news_items.append({
                    'title': post.get('title', ''),
                    'sentiment': sentiment_score,
                    'source': post.get('source', {}).get('title', 'CryptoPanic'),
                    'url': post.get('url', ''),
                    'tags': tags
                })
            
            avg_sentiment = sum(item['sentiment'] for item in news_items) / len(news_items) if news_items else 0
            
            return {
                'source': 'CryptoPanic',
                'news_count': len(news_items),
                'average_sentiment': round(avg_sentiment, 2),
                'sentiment_summary': 'positive' if avg_sentiment > 0.2 else 'negative' if avg_sentiment < -0.2 else 'neutral',
                'headlines': news_items
            }
    except Exception as e:
        pass
    
    # 回退到备用新闻源
    try:
        response = requests.get('https://api.coingecko.com/api/v3/search/trending', timeout=10, proxies=proxies)
        if response.status_code == 200:
            data = response.json()
            trending_items = []
            for item in data.get('coins', [])[:5]:
                coin = item.get('item', {})
                trending_items.append({
                    'title': f"{coin.get('name')} ({coin.get('symbol')}) 正在热门",
                    'sentiment': 0.5,
                    'source': 'CoinGecko Trending',
                    'url': f"https://www.coingecko.com/en/coins/{coin.get('id')}",
                    'tags': ['trending']
                })
            
            return {
                'source': 'CoinGecko Trending',
                'news_count': len(trending_items),
                'average_sentiment': 0.5,
                'sentiment_summary': 'positive',
                'headlines': trending_items
            }
    except Exception as e:
        pass
    
    return None


def calculate_market_sentiment(exchange_id: str, symbol: str, timeframe: str = '1h', limit: int = 100) -> dict:
    """综合计算市场情绪"""
    # 获取历史数据
    try:
        import pandas as pd
        
        df = get_historical_data(exchange_id, symbol, timeframe, limit)
        if df is None or df.empty:
            data = []
        else:
            data = df.to_dict('records')
    except:
        data = []
    
    # 获取各个指标（使用真实数据）
    fear_greed = fetch_fear_greed_index()
    momentum = calculate_market_momentum(data)
    volume = calculate_volume_analysis(data)
    dominance = calculate_dominance_index()
    news = fetch_crypto_news()
    
    # 使用真实数据计算分数，如果真实数据不可用则使用默认值
    fng_score = 0
    if fear_greed:
        fng_score = (fear_greed['value'] - 50) / 50
    
    momentum_score = momentum['momentum']
    volume_score = volume['volume_score']
    
    news_score = 0
    if news:
        news_score = news['average_sentiment']
    
    dominance_score = 0
    if dominance:
        dominance_score = (50 - dominance['btc_dominance']) / 50
    
    # 综合情绪分数（权重分配）
    overall_score = (
        fng_score * 0.30 +
        momentum_score * 0.25 +
        volume_score * 0.20 +
        news_score * 0.15 +
        dominance_score * 0.10
    )
    
    # 确定情绪标签
    if overall_score > 0.3:
        sentiment = 'bullish'
        sentiment_label = '看涨'
    elif overall_score < -0.3:
        sentiment = 'bearish'
        sentiment_label = '看跌'
    else:
        sentiment = 'neutral'
        sentiment_label = '中性'
    
    # 计算置信度（基于数据完整性）
    data_points = len(data)
    data_sources = sum([1 for x in [fear_greed, dominance, news] if x is not None])
    confidence = min(0.3 + (data_points / 200) * 0.2 + data_sources * 0.15 + abs(overall_score) * 0.2, 0.95)
    
    return {
        'exchange': exchange_id,
        'symbol': symbol,
        'timeframe': timeframe,
        'timestamp': int(time.time() * 1000),
        'sentiment': sentiment,
        'sentiment_label': sentiment_label,
        'sentiment_score': round(overall_score, 2),
        'confidence': round(confidence, 2),
        'data_sources_available': data_sources,
        'data_sources_total': 3,
        'indicators': {
            'fear_greed': fear_greed if fear_greed else {'source': 'unavailable', 'error': '无法获取恐惧贪婪指数'},
            'momentum': momentum,
            'volume': volume,
            'dominance': dominance if dominance else {'source': 'unavailable', 'error': '无法获取市值数据'},
            'news': news if news else {'source': 'unavailable', 'error': '无法获取新闻数据'}
        }
    }


@sentiment_bp.route('/market', methods=['GET'])
def market_sentiment():
    """
    获取市场情绪分析（使用真实数据）
    GET /api/sentiment/market?exchange=okx&symbol=BTC&timeframe=1h&limit=100
    """
    exchange = request.args.get('exchange', 'okx')
    symbol = request.args.get('symbol', 'BTC')
    timeframe = request.args.get('timeframe', '1h')
    limit = int(request.args.get('limit', 100))
    
    if exchange and exchange not in EXCHANGES_TO_WATCH:
        return jsonify({'error': f'不支持的交易所: {exchange}'}), 400
    
    try:
        result = calculate_market_sentiment(exchange, symbol, timeframe, limit)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': f'分析失败: {str(e)}'}), 500


@sentiment_bp.route('/fear-greed', methods=['GET'])
def fear_greed():
    """
    获取恐惧贪婪指数（真实数据）
    GET /api/sentiment/fear-greed
    """
    try:
        result = fetch_fear_greed_index()
        if result:
            return jsonify({
                'indicator': 'Fear & Greed Index',
                **result
            })
        else:
            return jsonify({'error': '无法获取恐惧贪婪指数'}), 500
    except Exception as e:
        return jsonify({'error': f'获取失败: {str(e)}'}), 500


@sentiment_bp.route('/dominance', methods=['GET'])
def dominance():
    """
    获取BTC/ETH主导地位（真实数据）
    GET /api/sentiment/dominance
    """
    try:
        result = calculate_dominance_index()
        if result:
            return jsonify(result)
        else:
            return jsonify({'error': '无法获取市值数据'}), 500
    except Exception as e:
        return jsonify({'error': f'获取失败: {str(e)}'}), 500


@sentiment_bp.route('/news', methods=['GET'])
def news():
    """
    获取加密货币新闻（真实数据）
    GET /api/sentiment/news
    """
    try:
        result = fetch_crypto_news()
        if result:
            return jsonify(result)
        else:
            return jsonify({'error': '无法获取新闻数据'}), 500
    except Exception as e:
        return jsonify({'error': f'获取失败: {str(e)}'}), 500


@sentiment_bp.route('/overview', methods=['GET'])
def sentiment_overview():
    """
    获取多个币种的情绪概览
    GET /api/sentiment/overview?symbols=BTC,ETH,SOL
    """
    symbols = request.args.get('symbols', 'BTC,ETH,SOL').split(',')
    exchange = request.args.get('exchange', 'okx')
    
    # 只获取一次外部数据
    fear_greed = fetch_fear_greed_index()
    dominance = calculate_dominance_index()
    news = fetch_crypto_news()
    
    # 计算基础分数（所有币种共享）
    fng_score = 0
    if fear_greed:
        fng_score = (fear_greed['value'] - 50) / 50
    
    news_score = 0
    if news:
        news_score = news['average_sentiment']
    
    dominance_score = 0
    if dominance:
        dominance_score = (50 - dominance['btc_dominance']) / 50
    
    results = {}
    for symbol in symbols:
        symbol = symbol.strip().upper()
        try:
            # 获取历史数据
            try:
                df = get_historical_data(exchange, symbol, '4h', 50)
                data = df.to_dict('records') if df is not None and not df.empty else []
            except:
                data = []
            
            # 计算动量和交易量
            momentum = calculate_market_momentum(data)
            volume = calculate_volume_analysis(data)
            
            momentum_score = momentum['momentum']
            volume_score = volume['volume_score']
            
            # 综合情绪分数（权重分配）
            overall_score = (
                fng_score * 0.30 +
                momentum_score * 0.25 +
                volume_score * 0.20 +
                news_score * 0.15 +
                dominance_score * 0.10
            )
            
            # 确定情绪标签
            if overall_score > 0.3:
                sentiment = 'bullish'
                sentiment_label = '看涨'
            elif overall_score < -0.3:
                sentiment = 'bearish'
                sentiment_label = '看跌'
            else:
                sentiment = 'neutral'
                sentiment_label = '中性'
            
            # 计算置信度
            data_points = len(data)
            data_sources = sum([1 for x in [fear_greed, dominance, news] if x is not None])
            confidence = min(0.3 + (data_points / 100) * 0.2 + data_sources * 0.15 + abs(overall_score) * 0.2, 0.95)
            
            results[symbol] = {
                'sentiment': sentiment,
                'sentiment_label': sentiment_label,
                'sentiment_score': round(overall_score, 2),
                'confidence': round(confidence, 2),
                'data_sources': data_sources
            }
        except Exception as e:
            results[symbol] = {'error': str(e)}
    
    return jsonify({
        'exchange': exchange,
        'symbols': results,
        'timestamp': int(time.time() * 1000)
    })