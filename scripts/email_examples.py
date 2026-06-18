"""
邮件发送工具使用示例
"""

from email_sender import EmailSender, load_config


def example_basic():
    """基础用法示例"""
    print("=== 基础用法示例 ===\n")
    
    # 方式1: 直接指定参数
    sender = EmailSender(
        smtp_server='smtp.gmail.com',
        port=465,
        sender_email='your_email@gmail.com',
        sender_password='your_app_password',
        use_ssl=True
    )
    
    if sender.connect():
        # 发送简单文本邮件
        sender.send_simple_email(
            to_email='recipient@example.com',
            subject='测试邮件',
            message='这是一封测试邮件'
        )
        
        # 发送HTML邮件
        html_content = """
        <html>
            <body>
                <h1>虚拟货币行情提醒</h1>
                <p>BTC价格已突破 $65,000!</p>
                <p>当前价格: <strong>$65,250.50</strong></p>
                <p>24小时涨幅: <span style="color: green;">+2.5%</span></p>
            </body>
        </html>
        """
        sender.send_html_email(
            to_email='recipient@example.com',
            subject='BTC价格提醒',
            html_content=html_content
        )
        
        sender.disconnect()


def example_with_config():
    """使用配置文件的示例"""
    print("=== 使用配置文件示例 ===\n")
    
    # 加载配置文件
    config = load_config('email_config.json')
    
    if not config:
        print("请先创建配置文件")
        return
    
    sender = EmailSender(
        smtp_server=config['smtp_server'],
        port=config['port'],
        sender_email=config['sender_email'],
        sender_password=config['sender_password'],
        use_ssl=config.get('use_ssl', True)
    )
    
    if sender.connect():
        # 发送邮件
        sender.send_email(
            to_emails=['user1@example.com', 'user2@example.com'],
            subject='多币种行情报告',
            body='''
            尊敬的用户，您好！
            
            以下是今日虚拟货币行情摘要：
            
            1. BTC/USDT: $65,250 (+2.5%)
            2. ETH/USDT: $3,450 (+1.8%)
            3. SOL/USDT: $145 (+5.2%)
            
            此致
            敬礼
            ''',
            is_html=False
        )
        
        sender.disconnect()


def example_with_context_manager():
    """使用上下文管理器的示例（推荐）"""
    print("=== 上下文管理器示例 ===\n")
    
    try:
        with EmailSender(
            smtp_server='smtp.gmail.com',
            port=465,
            sender_email='your_email@gmail.com',
            sender_password='your_app_password',
            use_ssl=True
        ) as sender:
            # 自动连接和断开
            sender.send_simple_email(
                to_email='recipient@example.com',
                subject='使用上下文管理器',
                message='这种方式更简洁，自动管理连接'
            )
            
    except Exception as e:
        print(f"发送失败: {str(e)}")


def example_with_attachments():
    """发送带附件的邮件"""
    print("=== 发送附件示例 ===\n")
    
    with EmailSender(
        smtp_server='smtp.gmail.com',
        port=465,
        sender_email='your_email@gmail.com',
        sender_password='your_app_password',
        use_ssl=True
    ) as sender:
        sender.send_email(
            to_emails=['recipient@example.com'],
            subject='数据报告',
            body='请查看附件中的详细数据报告',
            is_html=False,
            attachments=[
                'report.pdf',
                'data.xlsx'
            ]
        )


def example_html_template():
    """HTML邮件模板示例"""
    print("=== HTML模板示例 ===\n")
    
    # 行情提醒模板
    price_alert_template = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <style>
            body {{ font-family: Arial, sans-serif; }}
            .alert {{ 
                background-color: #f8d7da; 
                border: 1px solid #f5c6cb;
                padding: 15px;
                border-radius: 5px;
                margin: 10px 0;
            }}
            .price {{
                font-size: 24px;
                font-weight: bold;
                color: #28a745;
            }}
            table {{
                width: 100%;
                border-collapse: collapse;
            }}
            th, td {{
                padding: 10px;
                text-align: left;
                border-bottom: 1px solid #ddd;
            }}
            th {{ background-color: #f8f9fa; }}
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
                <th>状态</th>
            </tr>
            <tr>
                <td>BTC</td>
                <td class="price">$65,250.50</td>
                <td style="color: green;">+2.5%</td>
                <td>📈 上涨</td>
            </tr>
            <tr>
                <td>ETH</td>
                <td class="price">$3,450.25</td>
                <td style="color: red;">-1.2%</td>
                <td>📉 下跌</td>
            </tr>
            <tr>
                <td>SOL</td>
                <td class="price">$145.80</td>
                <td style="color: green;">+5.8%</td>
                <td>🚀 强势</td>
            </tr>
        </table>
        
        <p style="color: #6c757d; font-size: 12px;">
            此邮件由系统自动发送<br>
            生成时间: 2024-06-18 10:30:00
        </p>
    </body>
    </html>
    """
    
    with EmailSender(
        smtp_server='smtp.gmail.com',
        port=465,
        sender_email='your_email@gmail.com',
        sender_password='your_app_password',
        use_ssl=True
    ) as sender:
        sender.send_html_email(
            to_email='recipient@example.com',
            subject='📊 BTC价格预警 - 行情提醒',
            html_content=price_alert_template
        )


def main():
    """运行所有示例"""
    print("=" * 50)
    print("邮件发送工具示例")
    print("=" * 50)
    print()
    
    # 取消注释要运行的示例
    # example_basic()
    # example_with_config()
    # example_with_context_manager()
    # example_with_attachments()
    # example_html_template()
    
    print("\n示例代码已准备就绪")
    print("请根据您的需求修改参数后运行")


if __name__ == '__main__':
    main()
