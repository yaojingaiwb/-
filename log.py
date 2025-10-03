import time
import uuid
import requests
import schedule
import datetime
from eth_account import messages, Account
from loguru import logger
from web3 import Web3

class SaharaLogin:
    def __init__(self, wallet_address, proxy):
        self.base_url = "https://legends.saharalabs.ai/api/v1"
        self.wallet_address = wallet_address
        self.headers = {
            'Authorization': 'Bearer null',
            'Referer': 'https://legends.saharalabs.ai/',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Content-Type': 'application/json'
        }
        self.proxies = proxy

    def get_challenge(self):
        timestamp = str(int(time.time() * 1000) + 1000000)
        challenge_url = f"{self.base_url}/user/challenge"
        challenge_payload = {
            "address": self.wallet_address,
            "timestamp": timestamp
        }

        response = requests.post(challenge_url, json=challenge_payload, headers=self.headers, proxies=self.proxies)
        if response.status_code == 200:
            return response.json(), timestamp
        return None, None

    def login(self, sig):
        login_url = f"{self.base_url}/login/wallet"
        wallet_uuid = str(uuid.uuid4())
        timestamp = str(int(time.time() * 1000) + 1000000)

        login_payload = {
            "address": self.wallet_address,
            "sig": sig,
            "walletUUID": wallet_uuid,
            "walletName": "MetaMask",
            "timestamp": timestamp
        }
        response = requests.post(login_url, json=login_payload, headers=self.headers, proxies=self.proxies)
        if response.status_code == 200:
            return response.json()
        return None

    def get_task_status(self, bear):
        url = f"{self.base_url}/task/dataBatch"
        timestamp = str(int(time.time() * 1000) + 5000)

        payload = {
            "taskIDs": ["1001", "1002", "1004", "1104", "1110", "1105", "1111", "1106", "1108"],
            "timestamp": timestamp
        }
        self.headers['Authorization'] = f'Bearer {bear}'
        response = requests.request("POST", url, json=payload, headers=self.headers, proxies=self.proxies)
        if response.status_code == 200:
            return response.json()['1004']['status']
        return None

    def refresh_task(self, bear):
        url = f"{self.base_url}/task/flush"
        timestamp = str(int(time.time() * 1000))
        payload = {
            "taskID": "1004",
            "timestamp": timestamp
        }
        self.headers['Authorization'] = f'Bearer {bear}'
        response = requests.request("POST", url, json=payload, headers=self.headers, proxies=self.proxies)
        if response.status_code == 200 and response.text == '2':
            return True
        return False

    def claim_task(self, bear, max_retries=3, retry_delay=2):
        """
        尝试领取任务，如果失败则进行重试
        
        Args:
            bear: 认证令牌
            max_retries: 最大重试次数
            retry_delay: 每次重试之间的延迟（秒）
            
        Returns:
            bool: 领取是否成功
        """
        url = f"{self.base_url}/task/claim"
        
        for attempt in range(1, max_retries + 1):
            timestamp = str(int(time.time() * 1000))
            payload = {
                "taskID": "1004",
                "timestamp": timestamp
            }
            self.headers['Authorization'] = f'Bearer {bear}'
            response = requests.request("POST", url, json=payload, headers=self.headers, proxies=self.proxies)
            
            if response.status_code == 200 and response.json()[0]['amount'] == '20':
                logger.success('20碎片领取成功...')
                return True
            
            if attempt < max_retries:
                logger.warning(f'领取尝试 {attempt} 失败，{retry_delay}秒后重试...')
                time.sleep(retry_delay)
            else:
                logger.error(f'领取失败，已重试 {max_retries} 次')
                
        return False

def read_file_lines(filename):
    """读取文件并返回行列表，去除空行和首尾空格"""
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            return [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        logger.error(f"文件 {filename} 未找到")
        return []
    except Exception as e:
        logger.error(f"读取文件 {filename} 时出错: {str(e)}")
        return []

def main(private_key, proxy):
    web3 = Web3(Web3.HTTPProvider('https://rpc2.saharaa.info', request_kwargs={'proxies': proxy}))
    account = Account.from_key(private_key)
    wallet_address = account.address

    try:
        # 构建交易
        tx = {
            'chainId': 313313,
            'to': wallet_address,
            'value': 0,
            'nonce': web3.eth.get_transaction_count(wallet_address),
            'gas': 21000,
            'maxFeePerGas': web3.eth.gas_price,
            'maxPriorityFeePerGas': web3.eth.gas_price,
            'type': '0x2'  # EIP-1559 交易类型
        }
        
        # 签名交易
        signed_tx = web3.eth.account.sign_transaction(tx, private_key)
        
        # 发送交易
        send_tx = web3.eth.send_raw_transaction(signed_tx.rawTransaction)
        tx_hash = send_tx.hex()
        logger.info(f'交易已发送,等待Hash成功: {tx_hash}')
        
        # 等待交易确认
        tx_receipt = web3.eth.wait_for_transaction_receipt(send_tx)
        if tx_receipt.status == 1:
            logger.info(f'Hash确认成功,准备领取20碎片...')
            time.sleep(3)  # 添加延迟，等待链上状态同步
        else:
            logger.error(f'Hash确认失败！')
            return

        # 登录流程
        sahara_login = SaharaLogin(wallet_address, proxy)
        challenge_response, timestamp = sahara_login.get_challenge()
        logger.info(f"Challenge Response:{challenge_response}")
        if not challenge_response:
            logger.error("获取Challenge失败")
            return

        message = f"""Sign in to Sahara!
Challenge:{challenge_response['challenge']}"""
        signed_message = Account.sign_message(messages.encode_defunct(text=message), private_key)
        example_sig = signed_message.signature.hex()
        if not example_sig.startswith('0x'):
            example_sig = '0x' + example_sig

        login_response = sahara_login.login(example_sig)
        if not login_response:
            logger.error("登录失败")
            return
            
        bear_token = login_response['accessToken']
        logger.info('获取accessToken成功,准备获取任务状态...')
        
        # 任务处理流程
        task_status = sahara_login.get_task_status(bear_token)
        if not task_status:
            return
            
        if task_status == '1' or task_status == '2':
            do_claim = False
            if task_status == '1':
                logger.info('当前任务状态待刷新,准备刷新...')
                refresh_result = sahara_login.refresh_task(bear_token)
                if refresh_result:
                    logger.info('任务状态刷新成功...')
                    do_claim = True
            elif task_status == '2':
                logger.info('任务为待Claim状态...')
                do_claim = True
                
            if do_claim:
                logger.info('准备Claim 20碎片...')
                claim_success = sahara_login.claim_task(bear_token)
                
                # 如果领取失败，尝试重新获取任务状态并再次领取
                if not claim_success:
                    logger.info('第一次领取失败，重新检查任务状态...')
                    time.sleep(1)
                    new_task_status = sahara_login.get_task_status(bear_token)
                    
                    if new_task_status == '2':
                        logger.info('任务仍在待Claim状态，重新尝试领取...')
                        sahara_login.claim_task(bear_token)
        elif task_status == '3':
            logger.success('20碎片领取成功...')

    except Exception as e:
        logger.error(f"处理钱包 {wallet_address} 时出错: {str(e)}")
        return

if __name__ == "__main__":
    try:
        def job():
            try:
                # 从文件读取私钥和代理
                private_keys = read_file_lines('token.txt')
                proxies = read_file_lines('proxy.txt')

                if not private_keys:
                    logger.error("未找到任何私钥，程序退出")
                    return
                if not proxies:
                    logger.error("未找到任何代理，程序退出")
                    return

                # 遍历所有私钥和代理配对执行
                for i, private_key in enumerate(private_keys):
                    # 如果代理数量少于私钥数量，则循环使用代理
                    proxy_idx = i % len(proxies)
                    proxy = {'http': proxies[proxy_idx], 'https': proxies[proxy_idx]}
                    logger.info(f"处理账户 {i+1}/{len(private_keys)} - 地址: {Account.from_key(private_key).address}")
                    main(private_key, proxy)
                    logger.info(f"账户 {i+1} 处理完成\n{'='*50}")

            except Exception as e:
                logger.error(f"任务执行出错: {str(e)}")

        # 首次运行立即执行一次
        logger.info("首次运行，立即执行任务...")
        job()
        
        # 设置每天中午12点执行
        schedule.every().day.at("12:00").do(job)
        logger.info("定时任务已设置，将在每天中午12:00执行")

        # 保持程序运行并显示倒计时
        while True:
            # 运行所有待执行的任务
            schedule.run_pending()
            
            # 计算到下一次任务的时间
            next_run = schedule.next_run()
            if next_run:
                time_remaining = next_run - datetime.datetime.now()
                total_seconds = time_remaining.total_seconds()
                
                # 仅当总秒数为整数或每60秒显示一次倒计时
                if total_seconds > 0 and (total_seconds % 60 == 0 or total_seconds <= 60):
                    hours, remainder = divmod(int(total_seconds), 3600)
                    minutes, seconds = divmod(remainder, 60)
                    
                    # 格式化倒计时信息
                    countdown_msg = f"距离下次运行还有: {hours}小时 {minutes}分钟 {seconds}秒"
                    logger.info(countdown_msg)
            
            # 休眠1秒钟
            time.sleep(1)

    except Exception as e:
        logger.error(f"程序执行出错: {str(e)}")