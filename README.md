
> **⚠️ 开发中**
> 
> 目前仅完成了基础功能，后续会继续完善。

# VirtualCurrency - 虚拟货币价格采集与实时监控系统

一个基于 Flask 的虚拟货币数据采集与实时监控系统，支持多交易所数据聚合、实时推送、技术分析和趋势预测。

## 功能特性

### 📊 核心功能
- **多交易所实时价格采集** - 支持 OKX、Binance、Bitget、Coinbase、Kraken 等主流交易所
- **实时 WebSocket 推送** - 毫秒级价格更新，支持历史 K 线订阅
- **涨跌榜分析** - 自动获取涨幅榜和暴跌榜，带缓存优化
- **合约数据监控** - 资金费率、持仓量、爆仓数据实时追踪
- **技术指标引擎** - RSI、MACD、布林带等专业指标计算
- **趋势预测** - 基于多指标的趋势分析和信号生成
- **市场情绪分析** - 恐惧贪婪指数、BTC/ETH 主导地位等
- **套利分析** - 跨交易所价差计算，扣除手续费后的净利润分析

### 🔧 技术亮点
- 单例模式交易所连接管理，减少内存开销
- 智能缓存机制，5分钟自动过期
- 完善的异常捕获和错误处理
- 支持代理配置，突破网络限制
- 断点续传的历史数据采集器
- SQLite 数据库持久化存储

## 项目结构

```
VirtualCurrency/
├── app.py                    # Flask 应用入口
├── config.py                 # 配置文件（代理、限流等）
├── API_DOCUMENTATION.md      # API 接口文档
├── core/                     # 核心数据采集模块
│   ├── collector.py          # 实时数据采集器
│   ├── history_collector.py  # 历史数据采集器
│   └── ws_collector.py       # WebSocket 采集器
├── routes/                   # API 路由模块
│   ├── __init__.py
│   ├── price.py              # 价格接口
│   ├── futures.py            # 合约数据接口
│   ├── prediction.py         # 预测接口
│   ├── sentiment.py          # 市场情绪接口
│   ├── analytics.py          # 指标引擎接口
│   ├── coins.py              # 币种管理接口
│   ├── realtime.py           # WebSocket 实时推送
│   └── hot.py                # 涨跌榜接口
├── templates/                # 前端页面模板
│   ├── index.html            # 首页
│   ├── chart.html            # 图表页
│   ├── sentiment.html        # 情绪分析页
│   ├── prediction.html       # 预测页
│   ├── analytics.html        # 指标引擎页
│   └── ...
├── tool/                     # 工具模块
│   └── data_fetcher.py       # 全量历史数据采集工具
└── scripts/                  # 脚本工具
    ├── email_sender.py       # 邮件推送脚本
    └── email_config.example.json
```

## 快速开始

### 环境要求
- Python 3.8+
- pip 包管理工具

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置代理（可选）

编辑 `config.py`，配置代理服务器（如需访问境外交易所）：

```python
proxy_url = 'http://127.0.0.1:10808'
```

### 启动服务

```bash
python app.py
```

服务将在 `http://localhost:5000` 启动。

## API 接口

### 价格接口
| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/prices` | GET | 获取当前价格 |
| `/api/prices/history` | GET | 获取历史 K 线 |
| `/api/prices/overview` | GET | 获取市场概览 |
| `/api/prices/spread` | GET | 获取价差分析 |
| `/api/arbitrage` | POST | 套利分析 |

### 涨跌榜接口
| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/hot` | GET | 获取涨跌榜 |
| `/api/hot/gainers` | GET | 获取涨幅榜 |
| `/api/hot/losers` | GET | 获取暴跌榜 |

### 合约数据接口
| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/futures/funding-rates` | GET | 获取资金费率 |
| `/api/futures/open-interest` | GET | 获取持仓量 |
| `/api/futures/liquidations` | GET | 获取爆仓数据 |
| `/api/futures/summary` | GET | 获取合约市场摘要 |

### 预测与分析接口
| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/prediction/trend` | GET | 获取趋势预测 |
| `/api/prediction/indicators` | GET | 获取技术指标 |
| `/api/analytics/indicators` | GET | 指标引擎 |
| `/api/analytics/heat` | GET | 全网热度 |
| `/api/analytics/summary` | GET | 综合分析摘要 |

### 市场情绪接口
| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/sentiment/fear-greed` | GET | 恐惧贪婪指数 |
| `/api/sentiment/market` | GET | 市场情绪 |
| `/api/sentiment/dominance` | GET | BTC/ETH 主导地位 |
| `/api/sentiment/news` | GET | 加密货币新闻 |

### 币种管理接口
| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/coins/all` | GET | 获取全部币种 |
| `/api/coins/search` | GET | 搜索币种 |
| `/api/coins/popular` | GET | 获取热门币种 |
| `/api/coins/compare` | GET | 对比交易所币种 |

### WebSocket 实时接口
- **连接地址**: `/ws`
- **命名空间**: `/realtime`（实时价格）, `/history`（历史 K 线）

详细 API 文档请参考 [API_DOCUMENTATION.md](API_DOCUMENTATION.md)

## 支持的交易所

- ✅ OKX
- ✅ Binance
- ✅ Bitget
- ✅ Coinbase
- ✅ Kraken

## 支持的时间周期

| 周期 | 说明 |
|------|------|
| 1m | 1分钟 |
| 5m | 5分钟 |
| 15m | 15分钟 |
| 30m | 30分钟 |
| 1h | 1小时 |
| 4h | 4小时 |
| 1d | 1天 |
| 1w | 1周 |

## 历史数据采集

使用 `tool/data_fetcher.py` 采集历史数据：

```bash
# 采集 OKX 的 BTC/USDT 1分钟数据，持续1年
python tool/data_fetcher.py -e okx -s BTC/USDT -t 1m -y 1

# 并行采集多个交易对
python tool/data_fetcher.py -e okx -f symbols.txt -w 3
```

## 邮件推送（可选）

1. 复制 `email_config.example.json` 为 `email_config.json`
2. 配置 SMTP 服务器信息
3. 运行发送脚本：

```bash
python scripts/email_sender.py
```

## 技术栈

- **后端框架**: Flask 2.x
- **实时通信**: Flask-SocketIO
- **交易所接口**: ccxt
- **数据分析**: pandas
- **数据库**: SQLite
- **前端**: HTML/CSS/JavaScript (Chart.js)

## 注意事项

1. 本系统仅供学习和研究使用
2. 虚拟货币交易存在风险，请谨慎投资
3. 使用前请确保遵守相关法律法规
4. 建议配置代理以提高数据采集稳定性

## License

MIT License

---

**免责声明**: 本项目仅供学习和研究目的，不构成任何投资建议。使用本系统产生的任何风险由使用者自行承担。