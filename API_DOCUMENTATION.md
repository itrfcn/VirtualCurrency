# 虚拟货币价格采集与实时监控系统 API 文档

> 版本: 2.0  
> 更新时间: 2026-06-18  
> 基础URL: `http://localhost:5000`

---

## 目录

1. [价格接口](#1-价格接口)
2. [涨跌榜接口](#2-涨跌榜接口)
3. [合约数据接口](#3-合约数据接口)
4. [技术指标与预测接口](#4-技术指标与预测接口)
5. [市场情绪接口](#5-市场情绪接口)
6. [指标引擎接口](#6-指标引擎接口)
7. [币种管理接口](#7-币种管理接口)
8. [WebSocket实时接口](#8-websocket实时接口)

---

## 1. 价格接口

### 1.1 获取当前价格

```
GET /api/prices
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| symbol | string | 是 | 币种名称（如 BTC、ETH） |
| exchange | string | 否 | 交易所名称（如 okx、binance） |

**示例：**

```bash
# 获取BTC在所有交易所的价格
curl "http://localhost:5000/api/prices?symbol=BTC"

# 获取BTC在OKX的价格
curl "http://localhost:5000/api/prices?symbol=BTC&exchange=okx"
```

**响应示例：**

```json
{
  "symbol": "BTC",
  "prices": {
    "okx": 65820.0,
    "binance": 65825.5,
    "coinbase": 65830.0,
    "bitget": 65818.0,
    "kraken": 65815.0
  },
  "count": 5
}
```

---

### 1.2 获取历史K线

```
GET /api/prices/history
```

**参数：**

| 参数 | 类型 | 必填 | 说明 | 默认值 |
|------|------|------|------|--------|
| exchange | string | 是 | 交易所名称 | - |
| coin | string | 是 | 币种名称 | - |
| timeframe | string | 否 | 时间周期 | 1h |
| limit | int | 否 | 数据条数 | 100 |

**时间周期选项：** `1m`, `5m`, `15m`, `30m`, `1h`, `4h`, `1d`, `1w`

**示例：**

```bash
# 获取OKX交易所BTC的1小时K线数据（最近100条）
curl "http://localhost:5000/api/prices/history?exchange=okx&coin=BTC&timeframe=1h&limit=100"
```

**响应示例：**

```json
{
  "exchange": "okx",
  "symbol": "BTC",
  "timeframe": "1h",
  "count": 100,
  "data": [
    {
      "timestamp": 1718702400000,
      "datetime": "2024-06-18 08:00:00",
      "open": 65500.0,
      "high": 66000.0,
      "low": 65400.0,
      "close": 65820.0,
      "volume": 1250.5
    }
  ]
}
```

---

### 1.3 获取市场概览

```
GET /api/prices/overview
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| exchange | string | 否 | 交易所名称（不填则获取所有交易所） |

**示例：**

```bash
curl "http://localhost:5000/api/prices/overview?exchange=okx"
```

---

### 1.4 获取价差分析

```
GET /api/prices/spread
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| symbol | string | 是 | 币种名称 |

**示例：**

```bash
curl "http://localhost:5000/api/prices/spread?symbol=BTC"
```

---

### 1.5 套利分析

```
POST /api/arbitrage
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| ex_a | string | 是 | 买入交易所（如 okx、binance、coinbase） |
| ex_b | string | 是 | 卖出交易所 |
| symbol | string | 是 | 币种名称（如 BTC、ETH） |

**示例：**

```bash
curl -X POST "http://localhost:5000/api/arbitrage" \
  -H "Content-Type: application/json" \
  -d '{"ex_a": "okx", "ex_b": "coinbase", "symbol": "BTC"}'
```

**响应示例：**

```json
{
  "route": "okx -> coinbase",
  "price_a": 65407.85,
  "price_b": 65352.94,
  "gross_spread": -54.92,
  "fee_a": 0.0015,
  "fee_b": 0.012,
  "net_profit": -937.26,
  "net_roi_percent": -1.43,
  "is_profitable": false
}
```

**响应字段说明：**

| 字段 | 说明 |
|------|------|
| route | 交易路径 |
| price_a | 买入交易所价格 |
| price_b | 卖出交易所价格 |
| gross_spread | 毛价差（未扣手续费） |
| fee_a | 买入交易所手续费率 |
| fee_b | 卖出交易所手续费率 |
| net_profit | 净利润（扣除手续费后） |
| net_roi_percent | 收益率百分比 |
| is_profitable | 是否可盈利 |

---

## 2. 涨跌榜接口

### 2.1 获取涨跌榜（涨幅榜+暴跌榜）

```
GET /api/hot
```

**参数：**

| 参数 | 类型 | 必填 | 说明 | 默认值 |
|------|------|------|------|--------|
| exchange | string | 是 | 交易所名称 | - |
| limit | int | 否 | 返回数量 | 10 |
| refresh | bool | 否 | 是否强制刷新缓存 | false |

**示例：**

```bash
# 获取OKX涨幅前10
curl "http://localhost:5000/api/hot?exchange=okx&limit=10"

# 强制刷新缓存
curl "http://localhost:5000/api/hot?exchange=okx&limit=10&refresh=true"
```

**响应示例：**

```json
{
  "exchange": "okx",
  "gainers": [
    {
      "symbol": "SUI/USDT",
      "price": 1.25,
      "change_24h": 15.5,
      "volume_24h": 1250000
    }
  ],
  "losers": [
    {
      "symbol": "PEPE/USDT",
      "price": 0.000012,
      "change_24h": -8.3,
      "volume_24h": 890000
    }
  ]
}
```

---

### 2.2 获取涨幅榜

```
GET /api/hot/gainers
```

**参数：** 同上

**示例：**

```bash
curl "http://localhost:5000/api/hot/gainers?exchange=okx&limit=20"
```

---

### 2.3 获取暴跌榜

```
GET /api/hot/losers
```

**参数：** 同上

**示例：**

```bash
curl "http://localhost:5000/api/hot/losers?exchange=okx&limit=20"
```

---

## 3. 合约数据接口

### 3.1 获取资金费率

```
GET /api/futures/funding-rates
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| exchange | string | 否 | 交易所名称（不填则获取所有） |
| symbol | string | 否 | 交易对（如 BTC/USDT） |

**示例：**

```bash
# 获取所有交易所的资金费率
curl "http://localhost:5000/api/futures/funding-rates"

# 获取OKX的资金费率
curl "http://localhost:5000/api/futures/funding-rates?exchange=okx"

# 获取OKX的BTC资金费率
curl "http://localhost:5000/api/futures/funding-rates?exchange=okx&symbol=BTC/USDT"
```

---

### 3.2 获取持仓量

```
GET /api/futures/open-interest
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| exchange | string | 否 | 交易所名称 |
| symbol | string | 否 | 交易对 |

**示例：**

```bash
curl "http://localhost:5000/api/futures/open-interest?exchange=okx&symbol=BTC/USDT"
```

---

### 3.3 获取爆仓数据

```
GET /api/futures/liquidations
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| exchange | string | 否 | 交易所名称 |
| symbol | string | 否 | 交易对 |

**示例：**

```bash
curl "http://localhost:5000/api/futures/liquidations?exchange=okx&symbol=BTC/USDT"
```

---

### 3.4 获取合约市场摘要

```
GET /api/futures/summary
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| exchange | string | 否 | 交易所名称 |
| symbol | string | 否 | 交易对 |

**示例：**

```bash
curl "http://localhost:5000/api/futures/summary?exchange=okx&symbol=BTC/USDT"
```

---

## 4. 技术指标与预测接口

### 4.1 获取趋势预测

```
GET /api/prediction/trend
```

**参数：**

| 参数 | 类型 | 必填 | 说明 | 默认值 |
|------|------|------|------|--------|
| exchange | string | 是 | 交易所名称 | - |
| symbol | string | 是 | 币种名称 | - |
| timeframe | string | 否 | 时间周期 | 1h |
| period | int | 否 | 回溯周期 | 60 |

**示例：**

```bash
curl "http://localhost:5000/api/prediction/trend?exchange=okx&symbol=BTC&timeframe=1h"
```

**响应示例：**

```json
{
  "exchange": "okx",
  "symbol": "BTC",
  "timestamp": 1718702400000,
  "prediction": {
    "trend": "up",
    "confidence": 0.72,
    "signal": "bullish"
  },
  "indicators": {
    "rsi": 58.5,
    "rsi_signal": "neutral",
    "ma_trend": "up",
    "macd_signal": "bullish"
  }
}
```

---

### 4.2 获取技术指标

```
GET /api/prediction/indicators
```

**参数：**

| 参数 | 类型 | 必填 | 说明 | 默认值 |
|------|------|------|------|--------|
| exchange | string | 是 | 交易所名称 | - |
| symbol | string | 是 | 币种名称 | - |
| timeframe | string | 否 | 时间周期 | 1h |
| period | int | 否 | 回溯周期 | 60 |

**示例：**

```bash
curl "http://localhost:5000/api/prediction/indicators?exchange=okx&symbol=BTC&timeframe=1h"
```

---

## 5. 市场情绪接口

### 5.1 获取恐惧贪婪指数

```
GET /api/sentiment/fear-greed
```

**参数：** 无

**示例：**

```bash
curl "http://localhost:5000/api/sentiment/fear-greed"
```

**响应示例：**

```json
{
  "indicator": "Fear & Greed Index",
  "source": "Alternative.me",
  "value": 45,
  "value_classification": "Fear",
  "timestamp": 1718702400,
  "time_until_update": 3600
}
```

---

### 5.2 获取市场情绪

```
GET /api/sentiment/market
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| exchange | string | 否 | 交易所名称 |
| symbol | string | 否 | 币种名称 |

**示例：**

```bash
curl "http://localhost:5000/api/sentiment/market?exchange=okx&symbol=BTC"
```

---

### 5.3 获取BTC/ETH主导地位

```
GET /api/sentiment/dominance
```

**参数：** 无

**示例：**

```bash
curl "http://localhost:5000/api/sentiment/dominance"
```

---

### 5.4 获取加密货币新闻

```
GET /api/sentiment/news
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| limit | int | 否 | 返回数量（默认10） |

**示例：**

```bash
curl "http://localhost:5000/api/sentiment/news?limit=10"
```

---

### 5.5 获取市场情绪概览

```
GET /api/sentiment/overview
```

**示例：**

```bash
curl "http://localhost:5000/api/sentiment/overview"
```

---

## 6. 指标引擎接口

### 6.1 获取技术指标

```
GET /api/analytics/indicators
```

**参数：**

| 参数 | 类型 | 必填 | 说明 | 默认值 |
|------|------|------|------|--------|
| exchange | string | 是 | 交易所名称 | - |
| symbol | string | 是 | 币种名称 | - |
| timeframe | string | 否 | 时间周期 | 1h |
| limit | int | 否 | 数据条数 | 200 |

**返回指标：**

- **MA**: MA5, MA10, MA20, MA50
- **EMA**: EMA12, EMA26
- **RSI**: RSI14
- **MACD**: MACD线、信号线、柱状图
- **布林带**: 上轨、中轨、下轨
- **ATR**: 平均真实波动幅度
- **成交量分析**: 总成交量、平均成交量、趋势

**示例：**

```bash
curl "http://localhost:5000/api/analytics/indicators?exchange=okx&symbol=BTC&limit=100"
```

---

### 6.2 获取跨平台溢价

```
GET /api/analytics/premium
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| symbol | string | 否 | 币种名称（默认BTC） |

**说明：** 计算各交易所相对于基准价格的溢价百分比

**示例：**

```bash
curl "http://localhost:5000/api/analytics/premium?symbol=BTC"
```

**响应示例：**

```json
{
  "symbol": "BTC",
  "base_price": 65847.11,
  "premiums": {
    "okx": {"price": 65820.0, "premium_percent": -0.04},
    "coinbase": {"price": 65830.0, "premium_percent": -0.03}
  },
  "coinbase_premium": {
    "price": 65830.0,
    "premium_percent": -0.03,
    "premium_absolute": -17.11
  },
  "spread_range": 0.15
}
```

---

### 6.3 获取成交量加权全网均价

```
GET /api/analytics/weighted-price
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| symbol | string | 否 | 币种名称（默认BTC） |

**说明：** 按各平台成交量占比加权计算真实全网均价

**示例：**

```bash
curl "http://localhost:5000/api/analytics/weighted-price?symbol=BTC"
```

---

### 6.4 获取全网热度

```
GET /api/analytics/heat
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| symbol | string | 否 | 币种名称（默认BTC） |

**说明：** 基于交易量分布均匀度、价格波动、交易活跃度计算热度指数（0-100）

**示例：**

```bash
curl "http://localhost:5000/api/analytics/heat?symbol=BTC"
```

**响应示例：**

```json
{
  "symbol": "BTC",
  "heat_index": 72.5,
  "heat_level": "高热",
  "total_volume": 1250000,
  "avg_price_change_percent": 2.5,
  "distribution_score": 38.2,
  "volatility_score": 15.0,
  "activity_score": 19.3
}
```

---

### 6.5 获取综合分析摘要

```
GET /api/analytics/summary
```

**参数：**

| 参数 | 类型 | 必填 | 说明 | 默认值 |
|------|------|------|------|--------|
| exchange | string | 是 | 交易所名称 | - |
| symbol | string | 是 | 币种名称 | - |
| timeframe | string | 否 | 时间周期 | 1h |

**说明：** 综合技术指标、溢价、加权均价、热度的分析摘要

**示例：**

```bash
curl "http://localhost:5000/api/analytics/summary?exchange=okx&symbol=BTC"
```

---

## 7. 币种管理接口

### 7.1 获取交易所全部币种

```
GET /api/coins/all
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| exchange | string | 是 | 交易所名称 |

**说明：** 获取交易所全部币种列表（现货、合约分类），包含统计信息和热门USDT交易对

**示例：**

```bash
curl "http://localhost:5000/api/coins/all?exchange=okx"
```

---

### 7.2 按计价货币获取币种

```
GET /api/coins/by-quote
```

**参数：**

| 参数 | 类型 | 必填 | 说明 | 默认值 |
|------|------|------|------|--------|
| exchange | string | 是 | 交易所名称 | - |
| quote | string | 否 | 计价货币 | USDT |

**说明：** 获取指定计价货币的所有交易对

**示例：**

```bash
# 获取所有USDT交易对
curl "http://localhost:5000/api/coins/by-quote?exchange=okx&quote=USDT"

# 获取所有BTC交易对
curl "http://localhost:5000/api/coins/by-quote?exchange=okx&quote=BTC"
```

---

### 7.3 搜索币种

```
GET /api/coins/search
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| exchange | string | 是 | 交易所名称 |
| keyword | string | 是 | 搜索关键词 |

**示例：**

```bash
curl "http://localhost:5000/api/coins/search?exchange=okx&keyword=BTC"
```

---

### 7.4 获取所有交易所币种统计

```
GET /api/coins/stats
```

**示例：**

```bash
curl "http://localhost:5000/api/coins/stats"
```

---

### 7.5 获取热门币种

```
GET /api/coins/popular
```

**参数：**

| 参数 | 类型 | 必填 | 说明 | 默认值 |
|------|------|------|------|--------|
| limit | int | 否 | 返回数量 | 20 |

**示例：**

```bash
curl "http://localhost:5000/api/coins/popular?limit=20"
```

---

### 7.6 对比交易所币种

```
GET /api/coins/compare
```

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| symbol | string | 否 | 币种名称 |

**示例：**

```bash
# 对比BTC在各交易所的支持情况
curl "http://localhost:5000/api/coins/compare?symbol=BTC"
```

---

## 8. WebSocket实时接口

### 8.1 实时价格订阅

**连接地址：** `/ws`  
**命名空间：** `/realtime`

**订阅：**

```javascript
const socket = io('/realtime');

socket.on('connect', () => {
  socket.emit('subscribe', { symbol: 'BTC' });
});

socket.on('price_update', (data) => {
  console.log(data);
});
```

**推送数据格式：**

```json
{
  "symbol": "BTC",
  "prices": [
    {"exchange": "okx", "price": 65820.0},
    {"exchange": "binance", "price": 65825.5}
  ],
  "count": 5
}
```

---

### 8.2 历史K线订阅

**连接地址：** `/ws`  
**命名空间：** `/history`

**订阅：**

```javascript
const socket = io('/history');

socket.on('connect', () => {
  socket.emit('subscribe', {
    symbol: 'BTC',
    timeframe: '1m',
    limit: 300
  });
});

socket.on('history_update', (data) => {
  console.log(data);
});
```

**推送数据格式：**

```json
{
  "exchange": "okx",
  "symbol": "BTC",
  "timeframe": "1m",
  "data": [
    {
      "timestamp": 1718702400000,
      "datetime": "2024-06-18 08:00:00",
      "open": 65500.0,
      "high": 66000.0,
      "low": 65400.0,
      "close": 65820.0,
      "volume": 1250.5
    }
  ]
}
```

---

## 附录

### A. 支持的交易所

```
okx, binance, bitget, coinbase, kraken
```

### B. 支持的币种

所有主流加密货币（BTC, ETH, SOL, XRP, DOGE, TRX, BNB, ADA, DOT, AVAX等）  
及各交易所支持的山寨币

### C. 支持的时间周期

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

### D. 错误码

| 状态码 | 说明 |
|--------|------|
| 200 | 成功 |
| 400 | 请求参数错误 |
| 404 | 资源不存在 |
| 500 | 服务器内部错误 |

### E. 错误响应格式

```json
{
  "error": "错误信息描述"
}
```

---

## 使用示例

### 获取BTC完整分析

```bash
# 1. 获取当前价格
curl "http://localhost:5000/api/prices?symbol=BTC"

# 2. 获取技术指标
curl "http://localhost:5000/api/analytics/indicators?exchange=okx&symbol=BTC"

# 3. 获取趋势预测
curl "http://localhost:5000/api/prediction/trend?exchange=okx&symbol=BTC"

# 4. 获取市场情绪
curl "http://localhost:5000/api/sentiment/fear-greed"

# 5. 获取全网热度
curl "http://localhost:5000/api/analytics/heat?symbol=BTC"

# 6. 获取综合摘要
curl "http://localhost:5000/api/analytics/summary?exchange=okx&symbol=BTC"
```

### 获取合约数据

```bash
# 获取资金费率
curl "http://localhost:5000/api/futures/funding-rates?exchange=okx&symbol=BTC/USDT"

# 获取持仓量
curl "http://localhost:5000/api/futures/open-interest?exchange=okx&symbol=BTC/USDT"

# 获取爆仓数据
curl "http://localhost:5000/api/futures/liquidations?exchange=okx&symbol=BTC/USDT"
```

---

**文档版本：** 2.0  
**最后更新：** 2026-06-18  
**维护者：** VirtualCurrency Team
