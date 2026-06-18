"""
全量历史数据采集工具
支持抓取过去1-3年的OHLCV历史数据（分钟级），数据量级达百万条以上
"""

import asyncio
import sqlite3
import logging
import os
import sys
import time
import ccxt
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from pathlib import Path
from dataclasses import dataclass
from collections import defaultdict
import threading

# 将项目根目录添加到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent))

# 配置日志
DATA_DIR = Path(__file__).parent.parent / 'data'
DATA_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(DATA_DIR / 'data_fetcher.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)


@dataclass
class FetchConfig:
    """采集配置"""
    exchange_id: str
    symbol: str
    timeframe: str = '1m'
    start_date: Optional[str] = None  # '2021-01-01' 格式，None则自动计算
    years: int = 1  # 采集几年的数据
    batch_size: int = 1000  # ccxt单次最大获取条数
    rate_limit_delay: float = 0.5  # 请求间隔（秒）
    max_workers: int = 3  # 并行采集的交易对数量


@dataclass
class FetchProgress:
    """采集进度"""
    exchange_id: str
    symbol: str
    timeframe: str
    start_timestamp: int
    end_timestamp: int
    last_fetch_timestamp: int
    total_records: int
    last_updated: str = ''


class SymbolDatabase:
    """
    按交易对分库的数据库管理
    每个交易所+交易对 独立一个数据库文件
    结构: data/{exchange}_{symbol_normalized}.db
    例如: data/okx_btc_usdt.db
    """

    def __init__(self, db_dir: Path = None):
        self.db_dir = db_dir or DATA_DIR
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self._init_metadata_db()

    def _normalize_db_name(self, exchange_id: str, symbol: str) -> str:
        """生成数据库文件名"""
        symbol_normalized = symbol.replace('/', '_').replace('-', '_').lower()
        return f"{exchange_id}_{symbol_normalized}.db"

    def _get_db_path(self, exchange_id: str, symbol: str) -> Path:
        """获取数据库文件路径"""
        db_name = self._normalize_db_name(exchange_id, symbol)
        return self.db_dir / db_name

    def _init_metadata_db(self):
        """初始化元数据库（存储采集进度和统计）"""
        meta_db = self.db_dir / 'metadata.db'
        with sqlite3.connect(meta_db) as conn:
            # 采集进度表
            conn.execute('''
                CREATE TABLE IF NOT EXISTS fetch_progress (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    exchange TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    start_timestamp INTEGER NOT NULL,
                    end_timestamp INTEGER NOT NULL,
                    last_fetch_timestamp INTEGER NOT NULL,
                    total_records INTEGER DEFAULT 0,
                    last_updated TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(exchange, symbol, timeframe)
                )
            ''')
            # 全局统计表
            conn.execute('''
                CREATE TABLE IF NOT EXISTS global_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    exchange TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    record_count INTEGER DEFAULT 0,
                    date_from TEXT,
                    date_to TEXT,
                    last_updated TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(exchange, symbol, timeframe)
                )
            ''')
            conn.commit()
        logger.info(f"元数据库初始化完成: {meta_db}")

    def _get_ohlcv_table_schema(self) -> str:
        """获取OHLCV表DDL"""
        return '''
            CREATE TABLE IF NOT EXISTS ohlcv_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exchange TEXT NOT NULL,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                timestamp INTEGER NOT NULL,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                volume REAL NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(exchange, symbol, timeframe, timestamp)
            )
        '''

    def _ensure_table(self, db_path: Path):
        """确保表存在"""
        with sqlite3.connect(db_path) as conn:
            conn.execute(self._get_ohlcv_table_schema())
            conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_timestamp
                ON ohlcv_data(timestamp)
            ''')
            conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_timeframe_timestamp
                ON ohlcv_data(timeframe, timestamp)
            ''')
            conn.commit()

    def get_progress(self, exchange_id: str, symbol: str, timeframe: str) -> Optional[FetchProgress]:
        """获取采集进度"""
        meta_db = self.db_dir / 'metadata.db'
        with sqlite3.connect(meta_db) as conn:
            cursor = conn.execute('''
                SELECT exchange, symbol, timeframe, start_timestamp, end_timestamp,
                       last_fetch_timestamp, total_records, last_updated
                FROM fetch_progress
                WHERE exchange = ? AND symbol = ? AND timeframe = ?
            ''', (exchange_id, symbol, timeframe))
            row = cursor.fetchone()
            if row:
                return FetchProgress(*row)
        return None

    def save_progress(self, progress: FetchProgress):
        """保存采集进度"""
        meta_db = self.db_dir / 'metadata.db'
        with sqlite3.connect(meta_db) as conn:
            conn.execute('''
                INSERT OR REPLACE INTO fetch_progress
                (exchange, symbol, timeframe, start_timestamp, end_timestamp,
                 last_fetch_timestamp, total_records, last_updated)
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (
                progress.exchange_id, progress.symbol, progress.timeframe,
                progress.start_timestamp, progress.end_timestamp,
                progress.last_fetch_timestamp, progress.total_records
            ))
            conn.commit()

    def insert_ohlcv(self, data: List[Dict[str, Any]]):
        """批量插入OHLCV数据到对应交易对的数据库"""
        if not data:
            return 0

        # 按交易所+交易对分组
        grouped = defaultdict(list)
        for d in data:
            key = (d['exchange'], d['symbol'])
            grouped[key].append(d)

        total_inserted = 0
        for (exchange_id, symbol), records in grouped.items():
            db_path = self._get_db_path(exchange_id, symbol)
            self._ensure_table(db_path)

            records_to_insert = [
                (r['exchange'], r['symbol'], r['timeframe'], r['timestamp'],
                 r['open'], r['high'], r['low'], r['close'], r['volume'])
                for r in records
            ]

            with sqlite3.connect(db_path) as conn:
                conn.executemany('''
                    INSERT OR IGNORE INTO ohlcv_data
                    (exchange, symbol, timeframe, timestamp, open, high, low, close, volume)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', records_to_insert)
                total_inserted += conn.total_changes
                conn.commit()

                # 更新元数据库中的统计
                cursor = conn.execute(
                    'SELECT COUNT(*), MIN(timestamp), MAX(timestamp) FROM ohlcv_data WHERE timeframe = ?',
                    (records[0]['timeframe'],)
                )
                count, min_ts, max_ts = cursor.fetchone()

                meta_db = self.db_dir / 'metadata.db'
                with sqlite3.connect(meta_db) as meta_conn:
                    meta_conn.execute('''
                        INSERT OR REPLACE INTO global_stats
                        (exchange, symbol, timeframe, record_count, date_from, date_to, last_updated)
                        VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ''', (
                        exchange_id, symbol, records[0]['timeframe'],
                        count,
                        datetime.fromtimestamp(min_ts/1000).strftime('%Y-%m-%d') if min_ts else None,
                        datetime.fromtimestamp(max_ts/1000).strftime('%Y-%m-%d') if max_ts else None
                    ))
                    meta_conn.commit()

        return total_inserted

    def get_record_count(self, exchange_id: str = None, symbol: str = None,
                         timeframe: str = None) -> int:
        """获取记录数量"""
        if exchange_id and symbol:
            # 直接查询对应数据库
            db_path = self._get_db_path(exchange_id, symbol)
            if db_path.exists():
                with sqlite3.connect(db_path) as conn:
                    if timeframe:
                        cursor = conn.execute(
                            'SELECT COUNT(*) FROM ohlcv_data WHERE timeframe = ?',
                            (timeframe,)
                        )
                    else:
                        cursor = conn.execute('SELECT COUNT(*) FROM ohlcv_data')
                    return cursor.fetchone()[0]
            return 0

        # 查询元数据库的统计
        meta_db = self.db_dir / 'metadata.db'
        conditions = []
        params = []
        if exchange_id:
            conditions.append("exchange = ?")
            params.append(exchange_id)
        if symbol:
            conditions.append("symbol = ?")
            params.append(symbol)
        if timeframe:
            conditions.append("timeframe = ?")
            params.append(timeframe)

        where_clause = " AND ".join(conditions) if conditions else "1=1"

        with sqlite3.connect(meta_db) as conn:
            cursor = conn.execute(f'SELECT SUM(record_count) FROM global_stats WHERE {where_clause}', params)
            result = cursor.fetchone()[0]
            return result if result else 0

    def get_date_range(self, exchange_id: str, symbol: str, timeframe: str) -> tuple:
        """获取已存储数据的日期范围"""
        db_path = self._get_db_path(exchange_id, symbol)
        if not db_path.exists():
            return (None, None)

        with sqlite3.connect(db_path) as conn:
            cursor = conn.execute('''
                SELECT MIN(timestamp), MAX(timestamp)
                FROM ohlcv_data
                WHERE timeframe = ?
            ''', (timeframe,))
            row = cursor.fetchone()
            return (row[0], row[1]) if row and row[0] else (None, None)

    def get_all_databases(self) -> List[Dict[str, Any]]:
        """获取所有数据库的信息"""
        meta_db = self.db_dir / 'metadata.db'
        results = []

        with sqlite3.connect(meta_db) as conn:
            cursor = conn.execute('''
                SELECT exchange, symbol, timeframe, record_count, date_from, date_to
                FROM global_stats
                ORDER BY exchange, symbol, timeframe
            ''')
            for row in cursor:
                results.append({
                    'exchange': row[0],
                    'symbol': row[1],
                    'timeframe': row[2],
                    'record_count': row[3],
                    'date_from': row[4],
                    'date_to': row[5]
                })
        return results

    def get_db_path_for_query(self, exchange_id: str, symbol: str) -> Path:
        """获取数据库路径（用于外部查询）"""
        return self._get_db_path(exchange_id, symbol)


class HistoryDataFetcher:
    """全量历史数据采集器"""

    # 常见交易对（可根据需要扩展）
    DEFAULT_SYMBOLS = [
        'BTC/USDT', 'ETH/USDT', 'BNB/USDT', 'SOL/USDT', 'XRP/USDT',
        'DOGE/USDT', 'ADA/USDT', 'AVAX/USDT', 'DOT/USDT', 'LINK/USDT',
        'MATIC/USDT', 'UNI/USDT', 'LTC/USDT', 'ATOM/USDT', 'XLM/USDT'
    ]

    # 交易所配置
    EXCHANGES = ['okx', 'binance', 'bitget', 'coinbase', 'kraken']

    def __init__(self, config: FetchConfig, db: SymbolDatabase = None):
        self.config = config
        self.db = db or SymbolDatabase()
        self.exchange = None
        self.stats = {
            'total_requests': 0,
            'total_records': 0,
            'start_time': None,
            'errors': []
        }

    def _get_exchange(self):
        """获取交易所实例"""
        if self.exchange:
            return self.exchange

        # 从配置导入代理
        from config import COMMON_CONFIG
        
        exchange_class = getattr(ccxt, self.config.exchange_id)
        self.exchange = exchange_class({
            'enableRateLimit': True,
            'options': {'defaultType': 'spot'},
            'proxies': COMMON_CONFIG['proxies'],
            'timeout': COMMON_CONFIG.get('timeout', 20000),
        })
        self.exchange.loadMarkets()
        return self.exchange

    def _normalize_symbol(self, symbol: str) -> str:
        """标准化交易对"""
        s = symbol.replace('-', '/').upper()
        if '/' not in s:
            s = f"{s}/USDT"
        return s

    def _calculate_time_range(self) -> tuple:
        """计算采集时间范围"""
        if self.config.start_date:
            start = datetime.strptime(self.config.start_date, '%Y-%m-%d')
        else:
            start = datetime.now() - timedelta(days=365 * self.config.years)

        end = datetime.now()
        return int(start.timestamp() * 1000), int(end.timestamp() * 1000)

    def _get_progress(self) -> Optional[FetchProgress]:
        """获取断点续传进度"""
        return self.db.get_progress(
            self.config.exchange_id,
            self.config.symbol,
            self.config.timeframe
        )

    async def fetch_all_data(self, progress_callback=None) -> Dict[str, Any]:
        """
        全量采集历史数据（支持断点续传）
        """
        self.stats['start_time'] = time.time()

        exchange = self._get_exchange()
        symbol = self._normalize_symbol(self.config.symbol)

        start_ts, end_ts = self._calculate_time_range()

        # 检查断点续传
        progress = self._get_progress()
        if progress:
            logger.info(f"发现未完成的采集任务，从断点继续...")
            start_ts = progress.last_fetch_timestamp

        logger.info(f"开始采集: {self.config.exchange_id} {symbol} {self.config.timeframe}")
        logger.info(f"时间范围: {datetime.fromtimestamp(start_ts/1000)} -> {datetime.fromtimestamp(end_ts/1000)}")

        current_ts = start_ts
        all_data = []
        request_count = 0

        while current_ts < end_ts:
            try:
                # 获取OHLCV数据
                ohlcv = exchange.fetch_ohlcv(
                    symbol,
                    self.config.timeframe,
                    since=current_ts,
                    limit=self.config.batch_size
                )

                if not ohlcv:
                    logger.warning(f"未返回数据，可能已到达终点")
                    break

                # 解析数据
                for row in ohlcv:
                    all_data.append({
                        'exchange': self.config.exchange_id,
                        'symbol': symbol,
                        'timeframe': self.config.timeframe,
                        'timestamp': row[0],
                        'open': float(row[1]),
                        'high': float(row[2]),
                        'low': float(row[3]),
                        'close': float(row[4]),
                        'volume': float(row[5])
                    })

                # 更新进度
                last_ts = ohlcv[-1][0]
                current_ts = last_ts + 1  # 避免重复

                request_count += 1
                self.stats['total_requests'] += 1
                self.stats['total_records'] += len(ohlcv)

                # 批量存储（每10000条或结束时存储）
                if len(all_data) >= 10000:
                    inserted = self.db.insert_ohlcv(all_data)
                    all_data = []
                    logger.info(f"已存储 {inserted} 条记录，当前进度: {datetime.fromtimestamp(current_ts/1000)}")

                # 保存进度（每批次保存）
                self.db.save_progress(FetchProgress(
                    exchange_id=self.config.exchange_id,
                    symbol=symbol,
                    timeframe=self.config.timeframe,
                    start_timestamp=start_ts,
                    end_timestamp=end_ts,
                    last_fetch_timestamp=current_ts,
                    total_records=self.stats['total_records']
                ))

                # 回调通知
                if progress_callback:
                    progress_callback({
                        'current_timestamp': current_ts,
                        'end_timestamp': end_ts,
                        'records_collected': self.stats['total_records'],
                        'requests': request_count
                    })

                # 限流
                await asyncio.sleep(self.config.rate_limit_delay)

            except ccxt.RateLimitExceeded as e:
                logger.warning(f"触发限流，等待60秒...")
                await asyncio.sleep(60)
            except ccxt.NetworkError as e:
                logger.error(f"网络错误: {e}，等待10秒重试...")
                await asyncio.sleep(10)
            except Exception as e:
                logger.error(f"采集异常: {e}")
                self.stats['errors'].append(str(e))
                await asyncio.sleep(5)

        # 存储剩余数据
        if all_data:
            inserted = self.db.insert_ohlcv(all_data)
            logger.info(f"最后一批存储 {inserted} 条记录")

        elapsed = time.time() - self.stats['start_time']
        logger.info(f"采集完成! 共 {self.stats['total_records']} 条记录，耗时 {elapsed:.1f} 秒")

        return {
            'exchange': self.config.exchange_id,
            'symbol': symbol,
            'timeframe': self.config.timeframe,
            'total_records': self.stats['total_records'],
            'total_requests': self.stats['total_requests'],
            'elapsed_seconds': elapsed,
            'errors': self.stats['errors']
        }


class MultiSymbolFetcher:
    """多交易对并行采集器"""

    def __init__(self, config: FetchConfig, db: SymbolDatabase = None):
        self.config = config
        self.db = db or SymbolDatabase()
        self.semaphore = asyncio.Semaphore(config.max_workers)
        self.results = []
        self.lock = threading.Lock()

    async def fetch_single(self, symbol: str, exchange_id: str = None) -> Dict[str, Any]:
        """采集单个交易对"""
        async with self.semaphore:
            cfg = FetchConfig(
                exchange_id=exchange_id or self.config.exchange_id,
                symbol=symbol,
                timeframe=self.config.timeframe,
                years=self.config.years,
                rate_limit_delay=self.config.rate_limit_delay
            )
            fetcher = HistoryDataFetcher(cfg, self.db)
            result = await fetcher.fetch_all_data()
            with self.lock:
                self.results.append(result)
            return result

    async def fetch_all(self, symbols: List[str] = None, exchanges: List[str] = None) -> List[Dict[str, Any]]:
        """并行采集所有指定交易对"""
        symbols = symbols or HistoryDataFetcher.DEFAULT_SYMBOLS
        exchanges = exchanges or [self.config.exchange_id]

        tasks = []
        for exchange_id in exchanges:
            for symbol in symbols:
                tasks.append(self.fetch_single(symbol, exchange_id))

        logger.info(f"开始并行采集 {len(tasks)} 个任务...")
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 过滤异常结果
        valid_results = [r for r in results if isinstance(r, dict)]
        total_records = sum(r.get('total_records', 0) for r in valid_results)

        logger.info(f"全部采集完成! 共 {len(valid_results)} 个任务成功，总记录数: {total_records}")

        return valid_results


def run_cli():
    """命令行入口"""
    import argparse

    parser = argparse.ArgumentParser(description='全量历史数据采集工具')
    parser.add_argument('--exchange', '-e', default='okx', help='交易所ID')
    parser.add_argument('--symbol', '-s', default='BTC/USDT', help='交易对')
    parser.add_argument('--timeframe', '-t', default='1m', help='时间周期')
    parser.add_argument('--years', '-y', type=int, default=1, help='采集几年数据')
    parser.add_argument('--symbols-file', '-f', help='交易对列表文件（一行一个）')
    parser.add_argument('--db', '-d', default=str(DATA_DIR), help='数据存储目录')
    parser.add_argument('--workers', '-w', type=int, default=3, help='并行工作数')
    parser.add_argument('--list-exchanges', action='store_true', help='列出支持的交易所')

    args = parser.parse_args()

    if args.list_exchanges:
        print("支持的交易所:")
        for ex in HistoryDataFetcher.EXCHANGES:
            print(f"  - {ex}")
        return

    # 加载交易对列表
    symbols = [args.symbol]
    if args.symbols_file:
        if os.path.exists(args.symbols_file):
            with open(args.symbols_file, 'r') as f:
                symbols = [line.strip() for line in f if line.strip()]
        else:
            logger.error(f"交易对文件不存在: {args.symbols_file}")
            return

    # 初始化
    db_dir = Path(args.db) if args.db else DATA_DIR
    db = SymbolDatabase(db_dir)
    config = FetchConfig(
        exchange_id=args.exchange,
        symbol=args.symbol,
        timeframe=args.timeframe,
        years=args.years,
        max_workers=args.workers
    )

    # 显示统计信息
    record_count = db.get_record_count()
    logger.info(f"数据库当前记录数: {record_count:,}")

    # 如果是多交易对采集
    if len(symbols) > 1 or args.symbols_file:
        fetcher = MultiSymbolFetcher(config, db)
        asyncio.run(fetcher.fetch_all(symbols=symbols))
    else:
        # 单交易对采集
        fetcher = HistoryDataFetcher(config, db)

        def progress_callback(p):
            pct = (p['current_timestamp'] - p['end_timestamp'] + p.get('end_timestamp', 0)) / max(p['end_timestamp'], 1) * 100
            logger.info(f"进度: {p['records_collected']:,} 条 | 请求: {p['requests']} | 时间: {datetime.fromtimestamp(p['current_timestamp']/1000)}")

        asyncio.run(fetcher.fetch_all_data(progress_callback))

    # 最终统计
    logger.info("=" * 50)
    logger.info("采集统计:")
    for ex in args.exchange.split(','):
        for sym in symbols:
            count = db.get_record_count(exchange_id=ex.strip(), symbol=sym.strip())
            logger.info(f"  {ex}/{sym}: {count:,} 条")
    logger.info(f"数据库总记录数: {db.get_record_count():,}")
    logger.info("=" * 50)


if __name__ == '__main__':
    run_cli()
