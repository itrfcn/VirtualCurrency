"""
邮件发送模块
支持 SMTP/SSL/TLS 协议发送邮件
"""

import smtplib
import ssl
import argparse
import json
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from typing import List, Optional
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class EmailSender:
    """邮件发送类"""
    
    def __init__(self, smtp_server: str, port: int, sender_email: str, 
                 sender_password: str, use_ssl: bool = True):
        """
        初始化邮件发送器
        
        Args:
            smtp_server: SMTP服务器地址
            port: SMTP端口（25, 465, 587）
            sender_email: 发件人邮箱
            sender_password: 发件人密码或授权码
            use_ssl: 是否使用SSL加密（默认True）
        """
        self.smtp_server = smtp_server
        self.port = port
        self.sender_email = sender_email
        self.sender_password = sender_password
        self.use_ssl = use_ssl
        self.server = None
    
    def connect(self) -> bool:
        """
        连接到SMTP服务器
        
        Returns:
            连接是否成功
        """
        try:
            if self.use_ssl:
                # 使用SSL连接
                context = ssl.create_default_context()
                self.server = smtplib.SMTP_SSL(self.smtp_server, self.port, context=context)
            else:
                # 普通连接
                self.server = smtplib.SMTP(self.smtp_server, self.port)
                self.server.ehlo()
                # 如果端口是587，使用TLS
                if self.port == 587:
                    self.server.starttls()
                    self.server.ehlo()
            
            # 登录
            self.server.login(self.sender_email, self.sender_password)
            logger.info(f"成功连接到SMTP服务器: {self.smtp_server}:{self.port}")
            return True
            
        except Exception as e:
            logger.error(f"连接SMTP服务器失败: {str(e)}")
            return False
    
    def disconnect(self):
        """断开SMTP服务器连接"""
        if self.server:
            try:
                self.server.quit()
                logger.info("已断开SMTP服务器连接")
            except Exception as e:
                logger.error(f"断开连接时出错: {str(e)}")
    
    def send_email(self, to_emails: List[str], subject: str, body: str,
                   is_html: bool = False, attachments: List[str] = None) -> bool:
        """
        发送邮件
        
        Args:
            to_emails: 收件人邮箱列表
            subject: 邮件主题
            body: 邮件正文
            is_html: 是否为HTML格式
            attachments: 附件文件路径列表
        
        Returns:
            发送是否成功
        """
        if not self.server:
            logger.error("未连接到SMTP服务器")
            return False
        
        try:
            # 创建邮件
            message = MIMEMultipart()
            message['From'] = self.sender_email
            message['To'] = ', '.join(to_emails)
            message['Subject'] = subject
            
            # 添加邮件正文
            if is_html:
                message.attach(MIMEText(body, 'html'))
            else:
                message.attach(MIMEText(body, 'plain'))
            
            # 添加附件
            if attachments:
                for file_path in attachments:
                    try:
                        with open(file_path, 'rb') as attachment:
                            part = MIMEBase('application', 'octet-stream')
                            part.set_payload(attachment.read())
                        
                        encoders.encode_base64(part)
                        
                        # 获取文件名
                        filename = file_path.split('/')[-1] if '/' in file_path else file_path.split('\\')[-1]
                        part.add_header(
                            'Content-Disposition',
                            f'attachment; filename= {filename}'
                        )
                        message.attach(part)
                        logger.info(f"已添加附件: {filename}")
                    except Exception as e:
                        logger.error(f"添加附件失败 {file_path}: {str(e)}")
            
            # 发送邮件
            self.server.sendmail(self.sender_email, to_emails, message.as_string())
            logger.info(f"邮件发送成功: 主题='{subject}', 收件人={to_emails}")
            return True
            
        except Exception as e:
            logger.error(f"发送邮件失败: {str(e)}")
            return False
    
    def send_simple_email(self, to_email: str, subject: str, message: str) -> bool:
        """
        发送简单文本邮件（快捷方法）
        
        Args:
            to_email: 收件人邮箱
            subject: 邮件主题
            message: 邮件内容
        
        Returns:
            发送是否成功
        """
        return self.send_email([to_email], subject, message, is_html=False)
    
    def send_html_email(self, to_email: str, subject: str, html_content: str) -> bool:
        """
        发送HTML格式邮件（快捷方法）
        
        Args:
            to_email: 收件人邮箱
            subject: 邮件主题
            html_content: HTML格式的邮件内容
        
        Returns:
            发送是否成功
        """
        return self.send_email([to_email], subject, html_content, is_html=True)
    
    def __enter__(self):
        """上下文管理器入口"""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口"""
        self.disconnect()


def load_config(config_file: str) -> dict:
    """
    从JSON文件加载邮件配置
    
    Args:
        config_file: 配置文件路径
    
    Returns:
        配置字典
    """
    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            config = json.load(f)
        logger.info(f"已加载配置文件: {config_file}")
        return config
    except Exception as e:
        logger.error(f"加载配置文件失败: {str(e)}")
        return {}


def save_config(config_file: str, config: dict):
    """
    保存邮件配置到JSON文件
    
    Args:
        config_file: 配置文件路径
        config: 配置字典
    """
    try:
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=4, ensure_ascii=False)
        logger.info(f"配置已保存到: {config_file}")
    except Exception as e:
        logger.error(f"保存配置文件失败: {str(e)}")


def create_default_config():
    """创建默认配置示例"""
    default_config = {
        "smtp_server": "smtp.gmail.com",
        "port": 465,
        "use_ssl": True,
        "sender_email": "your_email@example.com",
        "sender_password": "your_password_or_app_password",
        "default_recipient": "recipient@example.com"
    }
    
    config_file = "email_config.json"
    save_config(config_file, default_config)
    print(f"已创建默认配置文件: {config_file}")
    print("请编辑配置文件，填入您的邮箱信息")


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='邮件发送工具')
    
    parser.add_argument('-c', '--config', type=str, 
                       help='配置文件路径（JSON格式）')
    parser.add_argument('-s', '--server', type=str,
                       help='SMTP服务器地址')
    parser.add_argument('-p', '--port', type=int, default=465,
                       help='SMTP端口（默认465）')
    parser.add_argument('-e', '--sender', type=str,
                       help='发件人邮箱')
    parser.add_argument('-pwd', '--password', type=str,
                       help='发件人密码或授权码')
    parser.add_argument('-t', '--to', type=str,
                       help='收件人邮箱（多个用逗号分隔）')
    parser.add_argument('-sub', '--subject', type=str,
                       help='邮件主题')
    parser.add_argument('-m', '--message', type=str,
                       help='邮件内容')
    parser.add_argument('-f', '--file', type=str,
                       help='邮件内容文件路径')
    parser.add_argument('--html', action='store_true',
                       help='使用HTML格式')
    parser.add_argument('-a', '--attach', type=str, nargs='+',
                       help='附件文件路径')
    parser.add_argument('--init-config', action='store_true',
                       help='创建默认配置文件')
    
    args = parser.parse_args()
    
    # 初始化配置
    if args.init_config:
        create_default_config()
        return
    
    # 获取配置
    config = {}
    if args.config:
        config = load_config(args.config)
    
    # 命令行参数覆盖配置文件
    smtp_server = args.server or config.get('smtp_server')
    port = args.port or config.get('port', 465)
    sender_email = args.sender or config.get('sender_email')
    sender_password = args.password or config.get('sender_password')
    default_recipient = args.to or config.get('default_recipient')
    
    # 验证必要参数
    if not all([smtp_server, sender_email, sender_password, default_recipient]):
        print("错误: 缺少必要的参数")
        print("请提供: SMTP服务器、发件人邮箱、发件人密码、收件人邮箱")
        print("使用 --help 查看帮助")
        return
    
    # 获取邮件内容
    if args.file:
        try:
            with open(args.file, 'r', encoding='utf-8') as f:
                message = f.read()
        except Exception as e:
            print(f"读取文件失败: {str(e)}")
            return
    else:
        message = args.message or input("请输入邮件内容:\n")
    
    subject = args.subject or input("请输入邮件主题:\n")
    
    # 解析收件人
    to_emails = [e.strip() for e in default_recipient.split(',')]
    
    # 发送邮件
    use_ssl = config.get('use_ssl', True)
    
    print(f"\n正在连接到 {smtp_server}:{port}...")
    
    try:
        with EmailSender(smtp_server, port, sender_email, sender_password, use_ssl) as sender:
            success = sender.send_email(
                to_emails=to_emails,
                subject=subject,
                body=message,
                is_html=args.html,
                attachments=args.attach
            )
            
            if success:
                print("\n✓ 邮件发送成功!")
            else:
                print("\n✗ 邮件发送失败!")
                
    except KeyboardInterrupt:
        print("\n操作已取消")
    except Exception as e:
        print(f"\n错误: {str(e)}")


if __name__ == '__main__':
    main()
