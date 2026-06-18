@echo off
chcp 65001 >nul
title 邮件发送工具

echo ========================================
echo     虚拟货币行情邮件提醒工具
echo ========================================
echo.

cd /d "%~dp0"

REM 检查Python是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到Python，请先安装Python
    pause
    exit /b 1
)

REM 检查配置文件
if not exist "email_config.json" (
    echo [提示] 未找到配置文件，正在创建...
    copy "email_config.example.json" "email_config.json"
    echo.
    echo [重要] 请编辑 email_config.json 填入您的邮箱信息
    echo.
    echo 配置示例:
    echo {
    echo     "smtp_server": "smtp.gmail.com",
    echo     "port": 465,
    echo     "use_ssl": true,
    echo     "sender_email": "your_email@gmail.com",
    echo     "sender_password": "your_app_password",
    echo     "default_recipient": "recipient@example.com"
    echo }
    echo.
    pause
    exit /b 1
)

echo [信息] 配置文件已找到
echo.

REM 显示菜单
:menu
cls
echo ========================================
echo     邮件发送工具 - 主菜单
echo ========================================
echo.
echo  1. 发送简单文本邮件
echo  2. 发送HTML格式邮件
echo  3. 发送带附件的邮件
echo  4. 查看配置信息
echo  5. 编辑配置文件
echo  6. 退出
echo.
echo ========================================
echo.

set /p choice=请选择操作 (1-6): 

if "%choice%"=="1" goto send_text
if "%choice%"=="2" goto send_html
if "%choice%"=="3" goto send_attachment
if "%choice%"=="4" goto view_config
if "%choice%"=="5" goto edit_config
if "%choice%"=="6" goto end

echo [错误] 无效选择，请重新选择
timeout /t 2 >nul
goto menu

:send_text
cls
echo ========================================
echo     发送简单文本邮件
echo ========================================
echo.

set /p recipient=收件人邮箱: 
set /p subject=邮件主题: 
echo.
echo 请输入邮件内容 (完成后按 Ctrl+Z 回车结束输入):
echo.

python email_sender.py -c email_config.json -t "%recipient%" -sub "%subject%"

echo.
pause
goto menu

:send_html
cls
echo ========================================
echo     发送HTML格式邮件
echo ========================================
echo.
echo [提示] 请在 prompts 文件夹中准备 HTML 内容文件
echo.

set /p recipient=收件人邮箱: 
set /p subject=邮件主题: 
set /p htmlfile=HTML文件路径: 

if not exist "%htmlfile%" (
    echo [错误] 文件不存在: %htmlfile%
    timeout /t 2 >nul
    goto send_html
)

python email_sender.py -c email_config.json -t "%recipient%" -sub "%subject%" -f "%htmlfile%" --html

echo.
pause
goto menu

:send_attachment
cls
echo ========================================
echo     发送带附件的邮件
echo ========================================
echo.

set /p recipient=收件人邮箱: 
set /p subject=邮件主题: 
set /p message=邮件内容: 
set /p attachments=附件路径 (多个用空格分隔): 

python email_sender.py -c email_config.json -t "%recipient%" -sub "%subject%" -m "%message%" -a %attachments%

echo.
pause
goto menu

:view_config
cls
echo ========================================
echo     当前配置信息
echo ========================================
echo.

findstr /V "password" email_config.json

echo.
pause
goto menu

:edit_config
cls
echo ========================================
echo     编辑配置文件
echo ========================================
echo.

start notepad.exe email_config.json

echo [提示] 配置文件已在记事本中打开
echo [提示] 修改完成后保存并关闭记事本
pause
goto menu

:end
cls
echo ========================================
echo     感谢使用！
echo ========================================
timeout /t 2 >nul
exit /b 0