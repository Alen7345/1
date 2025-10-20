import akshare as ak
import requests
import pandas as pd
import time
import threading
from datetime import datetime, time as dt_time
import hmac
import hashlib
import base64
import urllib.parse

# --- 配置区域 ---
# --- 钉钉机器人配置 ---
# 请在这里填入你的钉钉群机器人的 Webhook 地址
DINGTALK_WEBHOOK = "https://oapi.dingtalk.com/robot/send?access_token=e5535b977e16c9ab082b73bfbf870adde3f8a798d199854c40e5f17f68959570"
# 请在这里填入你的钉钉群机器人的密钥 (如果安全设置选择了“加签”)
DINGTALK_SECRET = "SEC0bc60bfab0f6caa5cf67a3fac3f5864240712989f1e84b42375990af01ef6532"


# --- Server酱配置 (已停用) ---
# SEND_KEY = "SCT289963TeskxM8DoonDE2bxnjnFUIG2D"

# 请在这里填入你想要监控的股票代码列表 (格式: '代码.市场')
# 例如: '600036.SH' (上证), '000002.SZ' (深证)
STOCK_LIST = [
    
    '000626.SZ',
    
    
    
    
]

# --- 全局变量 ---
# 用于存储每只股票的状态信息
# 结构: {'股票代码': {'pre_close': 昨日收盘价, 'limit_up_price': 涨停价, 'is_limit_up': 是否处于涨停状态, 'last_buy_one_vol': 上一次记录的买一量}}
stock_status = {}


def send_dingtalk_notification(title, markdown_text):
    """
    连续发送7次通知到钉钉, 以实现强提醒效果.
    :param title: 通知标题
    :param markdown_text: Markdown格式的消息内容
    """
    if not DINGTALK_WEBHOOK or "你的Webhook地址" in DINGTALK_WEBHOOK:
        print(f"[跳过发送] 未配置有效的钉钉 Webhook. 通知内容: {title}")
        return

    print(f"\n[通知任务] 准备为 '{title}' 启动 7 次连续通知...")

    # 内部函数，用于在线程中发送单次请求
    def _send_single_request(url, payload, index):
        try:
            response = requests.post(url, json=payload, headers={'Content-Type': 'application/json'})
            # 只在第一次请求时打印状态，避免刷屏
            if index == 0:
                result = response.json()
                if result.get('errcode') == 0:
                    print(f"\n[通知成功] 钉钉消息 '{payload['markdown']['title']}' 已发送.")
                else:
                    print(f"\n[通知失败] 钉钉消息发送失败, 原因: {result.get('errmsg', '未知错误')}")
        except Exception as e:
            if index == 0:
                print(f"\n[通知异常] 发送钉钉消息时发生错误: {e}")

    threads = []
    for i in range(7):
        # 每次循环都需要重新计算签名，因为时间戳是变化的
        final_url = DINGTALK_WEBHOOK
        if DINGTALK_SECRET and "你的加签密钥" not in DINGTALK_SECRET:
            timestamp = str(round(time.time() * 1000))
            secret_enc = DINGTALK_SECRET.encode('utf-8')
            string_to_sign = f'{timestamp}\n{DINGTALK_SECRET}'
            string_to_sign_enc = string_to_sign.encode('utf-8')
            hmac_code = hmac.new(secret_enc, string_to_sign_enc, digestmod=hashlib.sha256).digest()
            sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
            final_url = f"{DINGTALK_WEBHOOK}&timestamp={timestamp}&sign={sign}"

        # 为每条消息标题添加序号，防止被钉钉合并
        payload = {
            'msgtype': 'markdown',
            'markdown': {
                'title': f"{title} ({i + 1}/7)",
                'text': markdown_text
            }
        }
        
        # 创建并启动线程
        thread = threading.Thread(target=_send_single_request, args=(final_url, payload, i))
        threads.append(thread)
        thread.start()
        time.sleep(0.2)  # 短暂间隔，确保通知顺序并避免API频率限制

# def _send_request(url, payload, index):
#     """Helper function to send a single request in a thread."""
#     try:
#         response = requests.post(url, data=payload)
#         # To avoid flooding the console, only print the status for the first request.
#         if index == 0:
#             if response.json()["code"] == 0:
#                 print(f"\n[通知成功] {payload['title']}")
#             else:
#                 print(f"\n[通知失败] 原因: {response.text}")
#     except Exception as e:
#         if index == 0:
#             print(f"\n[通知异常] 发生错误: {e}")

# def send_notification(title, body):
#     """
#     并发发送7次通知到微信, 以实现连续振动提醒.
#     :param title: 通知标题
#     :param body: 通知内容
#     """
#     if not SEND_KEY or SEND_KEY == "你的SendKey":
#         print(f"[跳过发送] 未配置有效的 SendKey. 通知内容: {title} - {body}")
#         return
#
#     url = f"https://sctapi.ftqq.com/{SEND_KEY}.send"
#     threads = []
#     print(f"\n[通知任务] 准备为 '{title}' 启动 7 个并发通知...")
#     
#     for i in range(7):
#         # 在标题中加入序号, 避免被微信或Server酱合并
#         payload = {
#             'title': f"{title} ({i+1}/7)",
#             'desp': body
#         }
#         thread = threading.Thread(target=_send_request, args=(url, payload, i))
#         threads.append(thread)
#         thread.start()
#         time.sleep(0.1) # 短暂间隔, 确保通知顺序
#
#     # 等待所有线程完成不是必须的,因为我们希望尽快返回主循环
#     # for thread in threads:
#     #     thread.join()


def calculate_limit_up_price(stock_code, stock_info):
    """
    根据单只股票的信息计算其涨停价.
    :param stock_code: 股票代码 (e.g., '000001.SZ')
    :param stock_info: 包含该股票信息的 pandas Series
    :return: (昨日收盘价, 涨停价) 或 (None, None)
    """
    try:
        code_for_ak = stock_code.split('.')[0]
        pre_close = stock_info['昨收']
        stock_name = stock_info['名称']

        # 根据不同板块计算涨停价
        limit_up_price = round(pre_close * 1.1, 2)  # 默认10%
        if 'ST' in stock_name or '*ST' in stock_name:
            limit_up_price = round(pre_close * 1.05, 2)  # ST 5%
        elif code_for_ak.startswith('688'):  # 科创板 20%
            limit_up_price = round(pre_close * 1.2, 2)
        elif code_for_ak.startswith('300'):  # 创业板 20%
            limit_up_price = round(pre_close * 1.2, 2)

        return pre_close, limit_up_price
    except Exception as e:
        print(f"\n[计算错误] 处理 {stock_code} 数据时发生异常: {e}")
        return None, None

def initialize_stocks():
    """
    初始化所有监控股票的状态 (采用更稳定的方式).
    """
    print("--- 程序启动, 开始初始化股票信息 ---")
    all_stock_data = None
    # 1. 一次性获取所有A股快照, 带重试机制
    for i in range(3):
        try:
            all_stock_data = ak.stock_zh_a_spot_em()
            if not all_stock_data.empty:
                print("成功获取所有A股实时快照数据.")
                all_stock_data.set_index('代码', inplace=True)
                break
            raise ValueError("获取到的A股快照数据为空")
        except Exception as e:
            print(f"\n[初始化警告] 获取A股快照失败 (第 {i+1}/3 次尝试): {e}")
            # 原地刷新显示所有监控股票的状态
            display_lines = []
            for code, status in stock_status.items():
                if 'display_info' in status:
                    display_lines.append(status['display_info'])
            
            # 清屏并重新显示（使用ANSI转义序列）
            if display_lines:
                # 移动光标到行首，清除当前行，然后打印新内容
                print(f"\r\033[K", end="")  # 清除当前行
                for i, line in enumerate(display_lines):
                    if i > 0:
                        print(f"\n{line}", end="")
                    else:
                        print(f"{line}", end="")
                # 如果有多行，移动光标回到第一行
                if len(display_lines) > 1:
                    print(f"\033[{len(display_lines)-1}A", end="")  # 向上移动光标
                print("", flush=True)
            
            time.sleep(3)  # 每3秒检查一次  
    if all_stock_data is None or all_stock_data.empty:
        print("\n[致命错误] 3次尝试后仍无法获取A股快照, 程序无法运行, 请检查网络或稍后再试.")
        exit()

    # 2. 遍历监控列表, 从已获取的大表中提取信息
    for code in STOCK_LIST:
        code_for_ak = code.split('.')[0]
        if code_for_ak in all_stock_data.index:
            stock_info = all_stock_data.loc[code_for_ak]
            pre_close, limit_up_price = calculate_limit_up_price(code, stock_info)
            if pre_close is not None:
                stock_status[code] = {
                    'pre_close': pre_close,
                    'limit_up_price': limit_up_price,
                    'is_limit_up': False,
                    'notified': False,
                    'last_buy_one_vol': 0
                }
                print(f"[初始化成功] {stock_info['名称']}({code}): 昨收={pre_close}, 涨停价={limit_up_price}")
            else:
                 print(f"[初始化失败] {code} 数据计算异常, 将忽略.")
        else:
            print(f"[初始化失败] 在A股快照中未找到 {code}, 请检查代码是否正确.")
            
    print("--- 初始化完成, 进入实时监控 ---\n")

def monitor():
    """
    主监控函数.
    """
    initialize_stocks()

    # A股交易时间: 9:30 - 11:30, 13:00 - 15:00
    trade_start_am = dt_time(9, 30)
    trade_end_am = dt_time(11, 30)
    trade_start_pm = dt_time(13, 0)
    trade_end_pm = dt_time(15, 0)

    while True:
        now = datetime.now().time()
        # 判断是否在交易时间内
        is_trading_time = (trade_start_am <= now <= trade_end_am) or (trade_start_pm <= now <= trade_end_pm)

        if not is_trading_time:
            print(f"\r非交易时间, 程序休眠中... 当前时间: {now.strftime('%H:%M:%S')}", end="")
            time.sleep(60) # 非交易时间, 每分钟检查一次
            continue

        try:
            # 真正的性能优化：为每只股票单独获取实时数据，避免全市场数据获取
            for code, status in stock_status.items():
                code_for_ak = code.split('.')[0]
                stock_name = status.get('name', code)  # 使用初始化时保存的股票名称
                limit_up_price = status['limit_up_price']
                
                # 获取单只股票的买卖盘数据（包含买一价格和买一量）
                try:
                    # 使用akshare的买卖盘接口，专门获取单只股票的买卖盘数据
                    bid_ask_data = ak.stock_bid_ask_em(symbol=code_for_ak)
                    
                    if bid_ask_data.empty:
                        print(f"\n[警告] {stock_name}({code}) 买卖盘数据为空")
                        continue
                    
                    # akshare返回的是键值对格式: ['item', 'value']
                    # 将数据转换为字典以便查找
                    data_dict = dict(zip(bid_ask_data['item'], bid_ask_data['value']))
                    
                    # 从买卖盘数据中查找买一价格和买一量
                    # 可能的字段名: buy_1, bid_1, 买一 等
                    buy_one_price = None
                    buy_one_vol = None
                    
                    # 尝试不同的买一价格字段名
                    for field in ['buy_1', 'bid_1', '买一', 'buy1']:
                        if field in data_dict:
                            buy_one_price = float(data_dict[field])
                            break
                    
                    # 尝试不同的买一量字段名
                    for field in ['buy_1_vol', 'bid_1_vol', '买一量', 'buy1_vol']:
                        if field in data_dict:
                            buy_one_vol = float(data_dict[field])
                            break
                    
                    # 如果买卖盘数据中没有买一信息，使用个股信息接口获取最新价
                    if buy_one_price is None:
                        try:
                            # 备选方案：获取个股基本信息（包含最新价）
                            stock_info = ak.stock_individual_info_em(symbol=code_for_ak)
                            if not stock_info.empty:
                                # 从个股信息中提取最新价作为买一价格的替代
                                info_dict = dict(zip(stock_info['item'], stock_info['value']))
                                if '最新' in info_dict:
                                    buy_one_price = float(info_dict['最新'])
                        except Exception as e:
                            print(f"\n[调试] 获取个股信息失败: {e}")
                    
                    # 最后的备选：如果仍然获取不到，设置默认值
                    if buy_one_price is None:
                        buy_one_price = limit_up_price  # 假设仍在涨停
                        print(f"\n[警告] {stock_name} 无法获取买一价格，假设仍在涨停价 {limit_up_price}")
                    
                    if buy_one_vol is None:
                        buy_one_vol = 0
                        print(f"\n[调试] {stock_name} 买卖盘数据字段: {list(data_dict.keys())[:10]}...")  # 显示前10个字段
                        print(f"\n[警告] {stock_name} 无法获取买一量，设为0")
                        
                except Exception as e:
                    print(f"\n[错误] 获取 {code} 买卖盘数据失败: {e}")
                    # 发生错误时，尝试使用个股信息接口作为最后的备选
                    try:
                        stock_info = ak.stock_individual_info_em(symbol=code_for_ak)
                        if not stock_info.empty:
                            info_dict = dict(zip(stock_info['item'], stock_info['value']))
                            buy_one_price = float(info_dict.get('最新', limit_up_price))
                            buy_one_vol = 0  # 个股信息中没有买一量
                            print(f"\n[备选] {stock_name} 使用个股信息最新价 {buy_one_price}")
                        else:
                            raise Exception("个股信息也为空")
                    except:
                        # 最终备选：假设股票仍在涨停状态
                        buy_one_price = limit_up_price
                        buy_one_vol = status.get('last_buy_one_vol', 0)
                        print(f"\n[最终备选] {stock_name} 使用涨停价 {limit_up_price} 和上次封单量 {buy_one_vol}") 

                # 更新股票状态信息（用于原地刷新显示）
                vol_info = f", 封单: {status['last_buy_one_vol']}->{buy_one_vol}" if status['is_limit_up'] else ""
                status['display_info'] = f"[{datetime.now().strftime('%H:%M:%S')}] {stock_name}({code}) 买一价: {buy_one_price:.2f}, 涨停价: {limit_up_price:.2f}{vol_info}"

                # --- 高级开板判断逻辑 ---
                is_open_by_price = False
                is_open_by_volume = False

                if status['is_limit_up']:
                    # 条件1: 价格不再是涨停价, 视为开板
                    if buy_one_price < limit_up_price:
                        is_open_by_price = True
                    # 条件2: 价格仍是涨停价, 但封单量减少超过15%
                    elif status['last_buy_one_vol'] > 0 and buy_one_vol < status['last_buy_one_vol'] * 0.85:
                        is_open_by_volume = True
                    else:
                        # 价格和量都稳定, 更新封单量为当前值
                        status['last_buy_one_vol'] = buy_one_vol
                else:
                    # 检查是否新封板: 买一价达到涨停价
                    if buy_one_price >= limit_up_price:
                        status['is_limit_up'] = True
                        status['last_buy_one_vol'] = buy_one_vol # 记录初次封板的量
                        print(f"\n[状态变化] {stock_name} 已封板! 封单量: {buy_one_vol} 手\n")

                # --- 触发通知 ---
                if is_open_by_price or is_open_by_volume:
                    if not status['notified']:
                        reason = "价格跌落"
                        if is_open_by_volume:
                            reason = f"封单量骤减 (从 {status['last_buy_one_vol']}手 -> {buy_one_vol}手)"
                        
                        print(f"\n[!!!] 开板提醒! {stock_name} ({code}) 原因: {reason}\n")
                        
                        title = f"{stock_name} 开板提醒!"
                        # 钉钉的Markdown格式要求换行使用 \n\n
                        body = f"### {stock_name} 开板提醒!\n\n> **股票代码**: {code}\n\n> **提醒时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n> **开板原因**: {reason}\n\n> **当前买一价**: {buy_one_price:.2f}\n\n> **涨停价**: {limit_up_price:.2f}\n\n> ###### 请立即关注!"
                        send_dingtalk_notification(title, body)
                        status['notified'] = True # 标记为已通知

                    # 开板后重置状态
                    status['is_limit_up'] = False
                    status['last_buy_one_vol'] = 0

            # 原地刷新显示所有监控股票的状态
            display_lines = []
            for code, status in stock_status.items():
                if 'display_info' in status:
                    display_lines.append(status['display_info'])
            
            # 清屏并重新显示（使用ANSI转义序列）
            if display_lines:
                # 移动光标到行首，清除当前行，然后打印新内容
                print(f"\r\033[K", end="")  # 清除当前行
                for i, line in enumerate(display_lines):
                    if i > 0:
                        print(f"\n{line}", end="")
                    else:
                        print(f"{line}", end="")
                # 如果有多行，移动光标回到第一行
                if len(display_lines) > 1:
                    print(f"\033[{len(display_lines)-1}A", end="")  # 向上移动光标
                print("", flush=True)
            
            # 控制请求频率, 避免过于频繁访问接口
            time.sleep(3)

        except Exception as e:
            print(f"\n[监控异常] 发生错误: {e}, 10秒后重试...")
            time.sleep(10)

if __name__ == "__main__":
    monitor()
