# 采集配置
# 代理配置
proxy_url = 'http://127.0.0.1:10808'
COMMON_CONFIG = {
    'proxies': {
        'http': proxy_url,
        'https': proxy_url,
    },
    'timeout': 20000,
    'enableRateLimit': True,
    'rateLimit': 1000,  # 最小请求间隔（毫秒），防止触发限流
}
# 交易所
EXCHANGES_TO_WATCH = ['okx', 'bitget', 'coinbase', 'kraken']

