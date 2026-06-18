from flask_socketio import emit, join_room, leave_room, Namespace
from config import EXCHANGES_TO_WATCH, proxy_url
from core.ws_collector import UnifiedCryptoLib
from core.history_collector import UnifiedHistoryLib
import asyncio
import threading
import logging

logger = logging.getLogger(__name__)

socketio = None


class RealtimeNamespace(Namespace):
    def on_connect(self):
        logger.info('Realtime namespace connected')
        emit('connected', {'status': 'connected', 'namespace': '/realtime'})

    def on_disconnect(self):
        logger.info('Realtime namespace disconnected')

    def on_subscribe(self, data):
        symbol = data.get('symbol', 'BTC')
        room = symbol.upper()
        join_room(room)
        pusher.start(room)
        logger.info(f'Subscribed to realtime price: {symbol}')
        emit('subscribed', {'symbol': symbol.upper(), 'message': f'已订阅 {symbol} 实时价格'})

    def on_unsubscribe(self, data):
        symbol = data.get('symbol', 'BTC')
        room = symbol.upper()
        leave_room(room)
        pusher.stop(room)
        logger.info(f'Unsubscribed from realtime price: {symbol}')
        emit('unsubscribed', {'symbol': symbol.upper(), 'message': f'已取消订阅 {symbol}'})

    def on_query_price(self, data):
        exchange = data.get('exchange')
        symbol = data.get('symbol', 'BTC')

        if not exchange:
            emit('error', {'message': '缺少 exchange 参数'})
            return

        crypto = UnifiedCryptoLib(proxy=proxy_url)

        async def fetch():
            return await crypto.get_ticker(exchange, symbol)

        result = asyncio.run(fetch())
        if result:
            emit('price_response', result)
        else:
            emit('error', {'message': f'无法获取 {exchange} 的 {symbol} 价格'})


class HistoryNamespace(Namespace):
    def on_connect(self):
        logger.info('History namespace connected')
        emit('connected', {'status': 'connected', 'namespace': '/history'})

    def on_disconnect(self):
        logger.info('History namespace disconnected')

    def on_subscribe(self, data):
        symbol = data.get('symbol', 'BTC').upper()
        timeframe = data.get('timeframe', '1m')
        limit = data.get('limit', 300)
        exchanges = data.get('exchanges', EXCHANGES_TO_WATCH)
        room = f"{symbol}_{timeframe}"
        join_room(room)
        for exchange in exchanges:
            ex_room = f"{symbol}_{exchange}"
            history_pusher.start(ex_room, exchange, symbol, timeframe, limit)
        logger.info(f'Subscribed to history data: {symbol} @ {exchanges} ({timeframe})')
        emit('subscribed', {
            'symbol': symbol,
            'exchanges': exchanges,
            'timeframe': timeframe,
            'message': f'已订阅 {symbol} {timeframe} 多交易所历史数据'
        })

    def on_unsubscribe(self, data):
        symbol = data.get('symbol', 'BTC').upper()
        timeframe = data.get('timeframe', '1m')
        exchanges = data.get('exchanges', EXCHANGES_TO_WATCH)
        room = f"{symbol}_{timeframe}"
        leave_room(room)
        for exchange in exchanges:
            ex_room = f"{symbol}_{exchange}"
            history_pusher.stop(ex_room)
        logger.info(f'Unsubscribed from history data: {symbol} @ {exchanges} ({timeframe})')
        emit('unsubscribed', {'message': f'已取消订阅 {symbol} {timeframe} 多交易所历史数据'})


class PricePusher:
    def __init__(self, sio):
        self.threads = {}
        self.sio = sio
        self.failed_attempts = {}  # 记录失败次数
        self.max_failures = 5     # 最大失败次数

    def start(self, room):
        # 强制停止并删除现有线程
        if room in self.threads:
            self.threads[room]['running'] = False
            # 等待线程退出
            import time
            time.sleep(0.1)
            del self.threads[room]
        # 重置失败计数
        self.failed_attempts[room] = 0
        # 创建新线程
        self.threads[room] = {'running': True}
        t = threading.Thread(target=self._run, args=(room,), daemon=True)
        self.threads[room]['thread'] = t
        t.start()
        logger.info(f'Started price pusher thread for: {room}')

    def stop(self, room):
        if room in self.threads:
            self.threads[room]['running'] = False
            logger.info(f'Stopped price pusher thread for: {room}')
        if room in self.failed_attempts:
            del self.failed_attempts[room]

    def _run(self, room):
        symbol = room
        crypto = UnifiedCryptoLib(proxy=proxy_url)
        task_list = [(ex, symbol) for ex in EXCHANGES_TO_WATCH]

        async def push_prices():
            try:
                consecutive_failures = 0
                while self.threads[room]['running']:
                    try:
                        tasks = [crypto.get_ticker(ex, sym) for ex, sym in task_list]
                        results = await asyncio.gather(*tasks, return_exceptions=True)
                        data = [r for r in results if r is not None and not isinstance(r, Exception)]

                        if data and self.sio:
                            self.sio.emit('price_update', {
                                'symbol': symbol.upper(),
                                'prices': data,
                                'count': len(data)
                            }, namespace='/realtime')
                            consecutive_failures = 0  # 成功则重置失败计数
                        else:
                            consecutive_failures += 1
                            if consecutive_failures >= self.max_failures:
                                logger.warning(f"价格推送连续失败{self.max_failures}次，停止: {symbol}")
                                self.threads[room]['running'] = False
                                break

                        await asyncio.sleep(1)
                    except Exception as e:
                        consecutive_failures += 1
                        if consecutive_failures >= self.max_failures:
                            logger.warning(f"价格推送异常连续失败{self.max_failures}次: {str(e)[:50]}")
                            self.threads[room]['running'] = False
                            break
            finally:
                await crypto.close()

        asyncio.run(push_prices())


class HistoryPusher:
    def __init__(self, sio):
        self.threads = {}
        self.sio = sio
        self.failed_attempts = {}  # 记录失败次数
        self.max_failures = 3      # 最大失败次数

    def start(self, room, exchange, symbol, timeframe='1h', limit=100):
        if room in self.threads:
            existing = self.threads[room]
            if existing['thread'].is_alive():
                existing['running'] = False
                existing['thread'].join(timeout=2)
            del self.threads[room]
        
        # 重置失败计数
        self.failed_attempts[room] = 0
        
        self.threads[room] = {'running': True}
        t = threading.Thread(target=self._run, args=(room, exchange, symbol, timeframe, limit), daemon=True)
        self.threads[room]['thread'] = t
        t.start()
        logger.info(f'Started history pusher thread for: {symbol} @ {exchange} ({timeframe})')

    def stop(self, room):
        if room in self.threads:
            self.threads[room]['running'] = False
            logger.info(f'Stopped history pusher thread for: {room}')
        if room in self.failed_attempts:
            del self.failed_attempts[room]

    def _run(self, room, exchange, symbol, timeframe, limit):
        async def push_history():
            crypto = UnifiedHistoryLib(proxy=proxy_url)
            try:
                # 首次获取数据
                df = await crypto.get_historical(exchange, symbol, timeframe, limit)
                if df is not None and self.sio:
                    self.sio.emit('history_update', {
                        'exchange': exchange,
                        'symbol': symbol.upper(),
                        'timeframe': timeframe,
                        'data': df.to_dict(orient='records')
                    }, namespace='/history')
                    self.failed_attempts[room] = 0  # 成功则重置失败计数
                    
                    # 首次成功后继续定期更新
                    while self.threads[room]['running']:
                        await asyncio.sleep(5)  # 5秒更新一次
                        if not self.threads[room]['running']:
                            break
                        
                        try:
                            df = await crypto.get_historical(exchange, symbol, timeframe, limit)
                            if df is not None and self.sio:
                                self.sio.emit('history_update', {
                                    'exchange': exchange,
                                    'symbol': symbol.upper(),
                                    'timeframe': timeframe,
                                    'data': df.to_dict(orient='records')
                                }, namespace='/history')
                                self.failed_attempts[room] = 0  # 重置失败计数
                        except Exception as e:
                            self.failed_attempts[room] = self.failed_attempts.get(room, 0) + 1
                            if self.failed_attempts[room] >= self.max_failures:
                                logger.warning(f"{exchange} {symbol} 连续失败{self.max_failures}次，停止推送")
                                self.sio.emit('error', {
                                    'message': f'{exchange} {symbol} 获取失败，停止订阅'
                                }, namespace='/history')
                                self.threads[room]['running'] = False
                                break
                else:
                    # 首次获取失败，记录失败
                    self.failed_attempts[room] = self.failed_attempts.get(room, 0) + 1
                    logger.warning(f"{exchange} {symbol} 首次获取失败 ({self.failed_attempts[room]}/{self.max_failures})")
                    
            except Exception as e:
                if self.sio:
                    self.sio.emit('error', {'message': str(e)}, namespace='/history')
            finally:
                await crypto.close()

        asyncio.run(push_history())


pusher = None
history_pusher = None


def register_handlers(sio):
    global pusher, history_pusher
    pusher = PricePusher(sio)
    history_pusher = HistoryPusher(sio)

    sio.on_namespace(RealtimeNamespace('/realtime'))
    sio.on_namespace(HistoryNamespace('/history'))