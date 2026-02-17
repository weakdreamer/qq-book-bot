"""
Napcat WebSocket 客户端
"""
import asyncio
import json
import random
from typing import Callable, Any, Optional

import websockets
from loguru import logger

from utils.alert import get_alert_manager


class NapcatWSClient:
    """Napcat WebSocket客户端"""
    
    # 心跳检测间隔（秒）
    HEARTBEAT_INTERVAL = 60
    # 心跳超时（秒）
    HEARTBEAT_TIMEOUT = 30
    
    def __init__(
        self,
        host: str,
        port: int,
        token: str = "",
        message_handler: Callable = None
    ):
        self.host = host
        self.port = port
        self.token = token
        self.message_handler = message_handler
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self._connected = False
        self._should_stop = False  # 停止标志
        self._reconnect_delay = 1
        self._max_reconnect_delay = 60
        self._echo_counter = 0
        self._pending_requests: dict = {}
        self._heartbeat_task: Optional[asyncio.Task] = None  # 心跳任务
        self._last_heartbeat_ok = True  # 上次心跳是否正常
        
    @property
    def url(self) -> str:
        return f"ws://{self.host}:{self.port}"
        
    @property
    def is_connected(self) -> bool:
        """是否已连接"""
        return self._connected
        
    async def connect(self):
        """连接到Napcat"""
        while not self._should_stop:
            try:
                headers = {}
                if self.token:
                    headers["Authorization"] = f"Bearer {self.token}"
                    
                logger.info(f"正在连接 Napcat: {self.url}")
                self.ws = await websockets.connect(
                    self.url,
                    additional_headers=headers,
                    max_size=2**26,  # 64MB
                    ping_interval=30,
                    ping_timeout=10
                )
                self._connected = True
                self._reconnect_delay = 1  # 重置重连延迟
                logger.success("✅ Napcat 连接成功")
                
                # 启动心跳检测任务
                self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
                
                # 开始接收消息
                await self._receive_loop()
                
            except websockets.ConnectionClosed as e:
                logger.warning(f"Napcat 连接关闭: {e}")
                self._connected = False
                
            except Exception as e:
                logger.error(f"连接失败: {e}")
                self._connected = False
            
            # 检查是否应该停止
            if self._should_stop:
                break
                
            # 指数退避重连
            logger.info(f"⏳ {self._reconnect_delay}秒后重连...")
            await asyncio.sleep(self._reconnect_delay)
            self._reconnect_delay = min(
                self._reconnect_delay * 2,
                self._max_reconnect_delay
            )
        
        logger.info("WebSocket 连接循环已退出")
                
    async def disconnect(self):
        """断开连接"""
        self._should_stop = True  # 设置停止标志
        
        # 停止心跳任务
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
        
        if self.ws:
            await self.ws.close()
        self._connected = False
        logger.info("已断开 Napcat 连接")
            
    async def _receive_loop(self):
        """接收消息循环"""
        try:
            async for raw_message in self.ws:
                try:
                    data = json.loads(raw_message)
                    await self._handle_message(data)
                except json.JSONDecodeError:
                    logger.warning(f"无效JSON: {raw_message[:100]}")
                except Exception as e:
                    logger.error(f"消息处理错误: {e}")
                    
        except websockets.ConnectionClosed:
            logger.warning("Napcat 连接已关闭")
            self._connected = False
            # WebSocket 断开时触发下线告警
            asyncio.create_task(self._handle_offline_event("WebSocket 连接断开"))
            raise  # 让外层重连逻辑处理
            
    async def _handle_message(self, data: dict):
        """处理收到的消息"""
        # 检查是否是API响应
        if "echo" in data:
            echo = data.get("echo")
            if echo in self._pending_requests:
                future = self._pending_requests.pop(echo)
                future.set_result(data)
            return
            
        post_type = data.get("post_type")
        
        if post_type == "meta_event":
            # 心跳等元事件
            await self._handle_meta_event(data)
        elif post_type == "message":
            # 消息事件
            if self.message_handler:
                await self.message_handler(data)
        elif post_type == "notice":
            # 通知事件（入群、退群等）
            await self._handle_notice_event(data)
            if self.message_handler:
                await self.message_handler(data)
        elif post_type == "request":
            # 好友请求等
            logger.info(f"收到请求: {data}")
        else:
            # 未知事件类型 - 记录日志便于调试
            logger.debug(f"未知事件类型: {data}")
            # 检查是否是下线相关事件（部分 Napcat 版本可能不遵循标准格式）
            self._check_offline_keywords(data)
            
    async def _handle_notice_event(self, data: dict):
        """处理通知事件"""
        notice_type = data.get("notice_type")
        sub_type = data.get("sub_type", "")
        
        # 检测被踢、被禁言等风控相关事件
        if notice_type == "group_ban" and data.get("user_id") == data.get("self_id"):
            # 自己被禁言
            duration = data.get("duration", 0)
            await self._handle_offline_event(f"被禁言 {duration} 秒")
            
        elif notice_type == "group_decrease" and data.get("sub_type") == "kick_me":
            # 被踢出群
            group_id = data.get("group_id")
            await self._handle_offline_event(f"被踢出群 {group_id}")
            
        # 检测账号异常（部分 Napcat 版本会发送特定通知）
        elif notice_type in ("account_offline", "kb_online"):
            await self._handle_offline_event(f"账号异常: {notice_type}")
            
    def _check_offline_keywords(self, data: dict):
        """检查未知事件中是否包含下线关键词"""
        # 将整个事件转为字符串检查
        data_str = str(data).lower()
        offline_keywords = ["kickedoffline", "offline", "下线", "禁用", "disconnect"]
        
        for keyword in offline_keywords:
            if keyword in data_str:
                logger.warning(f"检测到潜在下线事件: {data}")
                # 异步触发告警
                asyncio.create_task(self._handle_offline_event(f"检测到关键词: {keyword}"))
                break
                
    async def _handle_meta_event(self, data: dict):
        """处理元事件"""
        meta_event_type = data.get("meta_event_type")
        if meta_event_type == "heartbeat":
            logger.debug("收到心跳")
        elif meta_event_type == "lifecycle":
            sub_type = data.get("sub_type")
            logger.info(f"生命周期事件: {sub_type}")
            
            # 检测下线事件
            if sub_type in ("disable", "disconnect"):
                await self._handle_offline_event(sub_type)
                
    async def _handle_offline_event(self, reason: str):
        """
        处理下线事件 - 发送告警邮件
        
        Args:
            reason: 下线原因
        """
        logger.warning(f"检测到下线事件: {reason}")
        
        alert_manager = get_alert_manager()
        if alert_manager:
            try:
                await alert_manager.send_offline_alert(reason)
            except Exception as e:
                logger.error(f"发送下线告警失败: {e}")
        else:
            logger.warning("告警管理器未初始化，跳过邮件通知")
    
    async def _heartbeat_loop(self):
        """心跳检测循环 - 定期检查账号状态"""
        await asyncio.sleep(30)  # 启动后等待30秒
        
        while not self._should_stop and self._connected:
            try:
                await asyncio.sleep(self.HEARTBEAT_INTERVAL)
                
                if not self._connected:
                    continue
                    
                # 调用 get_login_info 检查账号状态
                try:
                    response = await asyncio.wait_for(
                        self.call_api("get_login_info"),
                        timeout=self.HEARTBEAT_TIMEOUT
                    )
                    
                    if response.get("status") == "ok":
                        data = response.get("data", {})
                        nickname = data.get("nickname", "未知")
                        user_id = data.get("user_id", "未知")
                        logger.debug(f"心跳检测正常: {nickname} ({user_id})")
                        self._last_heartbeat_ok = True
                    else:
                        # API 返回错误
                        msg = response.get("message", "未知错误")
                        logger.warning(f"心跳检测异常: {msg}")
                        if self._last_heartbeat_ok:
                            await self._handle_offline_event(f"API 返回异常: {msg}")
                            self._last_heartbeat_ok = False
                            
                except asyncio.TimeoutError:
                    logger.warning("心跳检测超时")
                    if self._last_heartbeat_ok:
                        await self._handle_offline_event("心跳检测超时")
                        self._last_heartbeat_ok = False
                        
                except Exception as e:
                    logger.warning(f"心跳检测失败: {e}")
                    if self._last_heartbeat_ok:
                        await self._handle_offline_event(f"心跳检测失败: {e}")
                        self._last_heartbeat_ok = False
                        
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"心跳循环异常: {e}")
                
        logger.info("心跳检测循环已停止")
            
    async def call_api(self, action: str, params: dict = None, timeout: float = 10.0) -> dict:
        """
        调用Napcat API
        
        Args:
            action: API动作名
            params: 参数
            timeout: 超时时间（秒）
            
        Returns:
            API响应
        """
        if not self._connected or not self.ws:
            raise RuntimeError("未连接到 Napcat")
            
        self._echo_counter += 1
        echo = str(self._echo_counter)
        
        payload = {"action": action, "echo": echo}
        if params:
            payload["params"] = params
            
        # 创建Future等待响应
        future = asyncio.get_event_loop().create_future()
        self._pending_requests[echo] = future
        
        try:
            await self.ws.send(json.dumps(payload))
            response = await asyncio.wait_for(future, timeout=timeout)
            return response
        except asyncio.TimeoutError:
            self._pending_requests.pop(echo, None)
            raise TimeoutError(f"API调用超时: {action}")
            
    async def send_group_message(
        self,
        group_id: int,
        message: str,
        at_all: bool = False
    ) -> dict:
        """
        发送群消息
        
        Args:
            group_id: 群号
            message: 消息内容
            at_all: 是否@全体成员
            
        Returns:
            API响应
        """
        if at_all:
            message = f"[CQ:at,qq=all] {message}"
            
        return await self.call_api("send_group_msg", {
            "group_id": group_id,
            "message": message
        })
        
    async def send_private_message(
        self,
        user_id: int,
        message: str
    ) -> dict:
        """发送私聊消息"""
        return await self.call_api("send_private_msg", {
            "user_id": user_id,
            "message": message
        })
        
    async def get_group_member_info(
        self,
        group_id: int,
        user_id: int
    ) -> dict:
        """获取群成员信息"""
        return await self.call_api("get_group_member_info", {
            "group_id": group_id,
            "user_id": user_id
        })
        
    async def get_group_list(self) -> dict:
        """获取群列表"""
        return await self.call_api("get_group_list")
    
    async def get_login_info(self) -> dict:
        """获取登录信息（机器人QQ号等）"""
        return await self.call_api("get_login_info")
    
    async def broadcast_to_groups(
        self,
        group_ids: list,
        message: str,
        at_all: bool = False,
        interval_min: float = 2.0,
        interval_max: float = 5.0
    ) -> dict:
        """
        广播消息到多个群（逐一发送，模拟真人行为）
        
        Args:
            group_ids: 目标群号列表
            message: 消息内容
            at_all: 是否@全体成员
            interval_min: 发送间隔最小值（秒）
            interval_max: 发送间隔最大值（秒）
            
        Returns:
            {group_id: result/error} 字典
        """
        results = {}
        total = len(group_ids)
        
        for i, group_id in enumerate(group_ids, 1):
            try:
                logger.info(f"📤 广播 [{i}/{total}]: 群 {group_id}")
                result = await self.send_group_message(group_id, message, at_all)
                results[group_id] = {"status": "success", "data": result}
                
                # 最后一个不需要等待
                if i < total:
                    sleep_time = random.uniform(interval_min, interval_max)
                    logger.debug(f"⏳ 等待 {sleep_time:.1f} 秒")
                    await asyncio.sleep(sleep_time)
                    
            except Exception as e:
                logger.error(f"📤 广播失败 群 {group_id}: {e}")
                results[group_id] = {"status": "error", "message": str(e)}
                
        # 统计
        success = sum(1 for r in results.values() if r.get("status") == "success")
        logger.info(f"📤 广播完成: {success}/{total} 成功")
        
        return results
