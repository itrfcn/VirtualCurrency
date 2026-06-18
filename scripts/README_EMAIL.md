# 邮件发送工具

本工具用于发送虚拟货币行情提醒邮件，支持 SMTP/SSL/TLS 协议。

## 目录结构

```
scripts/
├── email_sender.py           # 邮件发送核心模块
├── email_examples.py         # 使用示例
├── email_config.example.json # 配置文件示例
├── send_email.bat           # Windows 快速启动脚本
└── README.md                # 使用说明
```

## 快速开始

### 1. 环境要求

- Python 3.6+
- 无需额外依赖（使用标准库）

### 2. 配置邮件账号

#### Gmail 邮箱

1. 登录 Google 账号
2. 进入 [Google 账户安全设置](https://myaccount.google.com/security)
3. 开启 **两步验证**
4. 生成 **应用专用密码**：
   - 进入"应用密码"页面
   - 选择"邮件"->"Windows电脑"
   - 生成密码并复制

#### QQ/163/企业邮箱

使用邮箱登录密码或授权码

### 3. 创建配置文件

复制配置文件示例并编辑：

```bash
copy email_config.example.json email_config.json
```

编辑 `email_config.json`：

```json
{
    "smtp_server": "smtp.gmail.com",
    "port": 465,
    "use_ssl": true,
    "sender_email": "your_email@gmail.com",
    "sender_password": "your_app_password",
    "default_recipient": "recipient@example.com"
}
```

### 4. 发送邮件

#### 方式一：Windows 快捷方式

双击 `send_email.bat`，按提示操作

#### 方式二：命令行

```bash
# 发送简单邮件
python email_sender.py -c email_config.json -t "recipient@example.com" -sub "测试" -m "邮件内容"

# 发送HTML邮件
python email_sender.py -c email_config.json -t "recipient@example.com" -sub "BTC行情" -f email_content.html --html

# 发送带附件的邮件
python email_sender.py -c email_config.json -t "recipient@example.com" -sub "报告" -m "请查看附件" -a report.pdf data.xlsx

# 不使用配置文件，直接指定参数
python email_sender.py -s smtp.gmail.com -p 465 -e your_email@gmail.com -pwd your_password -t recipient@example.com -sub "主题" -m "内容"
```

#### 方式三：在 Python 代码中使用

```python
from email_sender import EmailSender

# 使用上下文管理器（推荐）
with EmailSender(
    smtp_server='smtp.gmail.com',
    port=465,
    sender_email='your_email@gmail.com',
    sender_password='your_app_password',
    use_ssl=True
) as sender:
    # 发送简单文本邮件
    sender.send_simple_email(
        to_email='recipient@example.com',
        subject='BTC价格提醒',
        message='BTC已突破 $65,000!'
    )
    
    # 或发送HTML邮件
    sender.send_html_email(
        to_email='recipient@example.com',
        subject='每日行情报告',
        html_content='<h1>今日行情</h1><p>BTC: $65,250</p>'
    )
```

## 常用 SMTP 服务器配置

| 邮箱服务 | SMTP 服务器 | 端口 | SSL |
|---------|------------|------|-----|
| Gmail | smtp.gmail.com | 465 | ✓ |
| QQ邮箱 | smtp.qq.com | 465 | ✓ |
| 163邮箱 | smtp.163.com | 465 | ✓ |
| Outlook | smtp.office365.com | 587 | STARTTLS |

## 命令行参数

| 参数 | 说明 |
|------|------|
| `-c, --config` | 配置文件路径 |
| `-s, --server` | SMTP服务器地址 |
| `-p, --port` | SMTP端口（默认465） |
| `-e, --sender` | 发件人邮箱 |
| `-pwd, --password` | 发件人密码 |
| `-t, --to` | 收件人邮箱（多个用逗号分隔） |
| `-sub, --subject` | 邮件主题 |
| `-m, --message` | 邮件内容 |
| `-f, --file` | 从文件读取邮件内容 |
| `--html` | 使用HTML格式 |
| `-a, --attach` | 附件文件路径 |
| `--init-config` | 创建默认配置文件 |

## HTML 邮件模板

```html
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body { font-family: Arial, sans-serif; }
        .price-up { color: #28a745; }
        .price-down { color: #dc3545; }
        .alert { background-color: #fff3cd; padding: 15px; border-radius: 5px; }
    </style>
</head>
<body>
    <h2>📊 虚拟货币行情提醒</h2>
    
    <div class="alert">
        <strong>⚠️ 价格预警</strong>
        <p>BTC价格波动超过5%!</p>
    </div>
    
    <h3>行情概览</h3>
    <table>
        <tr>
            <th>币种</th>
            <th>价格</th>
            <th>24h变化</th>
        </tr>
        <tr>
            <td>BTC</td>
            <td>$65,250</td>
            <td class="price-up">+2.5%</td>
        </tr>
        <tr>
            <td>ETH</td>
            <td>$3,450</td>
            <td class="price-down">-1.2%</td>
        </tr>
    </table>
    
    <p style="color: #6c757d; font-size: 12px;">
        此邮件由系统自动发送<br>
        生成时间: {timestamp}
    </p>
</body>
</html>
```

## 集成到行情监控系统

可以将邮件功能集成到现有系统中：

```python
from core.collector import get_price
from scripts.email_sender import EmailSender

def check_and_alert():
    """检查价格并发送提醒"""
    btc_price = get_price('okx', 'BTC/USDT')
    
    # 价格预警条件
    if btc_price and btc_price['last'] > 65000:
        sender = EmailSender(
            smtp_server='smtp.gmail.com',
            port=465,
            sender_email='your_email@gmail.com',
            sender_password='your_app_password'
        )
        
        if sender.connect():
            sender.send_html_email(
                to_email='recipient@example.com',
                subject=f'🚨 BTC突破 ${btc_price["last"]}!',
                html_content=f'''
                <h2>BTC价格预警</h2>
                <p>当前价格: <strong>${btc_price["last"]}</strong></p>
                <p>24h涨幅: {btc_price.get('percentage', 0):.2f}%</p>
                '''
            )
            sender.disconnect()
```

## 常见问题

### 1. Gmail 发送失败

- 检查是否开启了"低安全性应用访问"
- 推荐使用应用专用密码而非账号密码
- 确认两步验证已开启

### 2. 连接超时

- 检查网络连接
- 确认防火墙未阻止 SMTP 端口
- 尝试更换端口（465/587）

### 3. 认证失败

- 确认邮箱密码正确
- Gmail 需要使用应用专用密码
- 确认发件人邮箱与登录账号一致

## 许可证

MIT License
