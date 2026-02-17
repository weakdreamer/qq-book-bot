"""
邮件告警模块 - 使用 Resend API 发送告警邮件
"""
import asyncio
import time
from collections import defaultdict
from typing import Dict, Optional

import aiohttp
from loguru import logger


class AlertManager:
    """告警管理器（带防抖）"""
    
    # 默认冷却时间：24小时（一天一次）
    DEFAULT_COOLDOWN_HOURS = 24
    
    def __init__(
        self,
        resend_api_key: str,
        from_email: str,
        to_email: str,
        cooldown_hours: int = None
    ):
        self.resend_api_key = resend_api_key
        self.from_email = from_email
        self.to_email = to_email
        self._session: Optional[aiohttp.ClientSession] = None
        
        # 防抖：记录最后一次发送时间
        self._last_sent: Dict[str, float] = defaultdict(float)
        
        # 冷却时间（秒）
        self._cooldown = (cooldown_hours or self.DEFAULT_COOLDOWN_HOURS) * 3600
        
        # 告警计数（用于日志和调试）
        self._alert_counts: Dict[str, int] = defaultdict(int)
        
    def _is_in_cooldown(self, alert_type: str) -> bool:
        """
        检查是否在冷却期内
        
        Args:
            alert_type: 告警类型
            
        Returns:
            True 表示在冷却期内，应跳过发送
        """
        last_sent = self._last_sent.get(alert_type, 0)
        elapsed = time.time() - last_sent
        
        if elapsed < self._cooldown:
            remaining = int(self._cooldown - elapsed)
            logger.debug(f"告警 [{alert_type}] 在冷却期内，剩余 {remaining // 3600}小时{remaining % 3600 // 60}分钟")
            return True
        return False
        
    def _mark_sent(self, alert_type: str):
        """标记告警已发送"""
        self._last_sent[alert_type] = time.time()
        self._alert_counts[alert_type] += 1
        
    async def _get_session(self) -> aiohttp.ClientSession:
        """获取 HTTP 会话"""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session
        
    async def send_alert(self, subject: str, content: str, alert_type: str = "default") -> bool:
        """
        发送告警邮件（带防抖）
        
        Args:
            subject: 邮件主题
            content: 邮件内容
            alert_type: 告警类型（用于防抖）
            
        Returns:
            是否发送成功（冷却期内返回 False）
        """
        # 检查冷却
        if self._is_in_cooldown(alert_type):
            logger.info(f"告警 [{alert_type}] 已在冷却期内，跳过发送")
            return False
            
        try:
            session = await self._get_session()
            
            headers = {
                "Authorization": f"Bearer {self.resend_api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "from": self.from_email,
                "to": [self.to_email],
                "subject": subject,
                "text": content
            }
            
            async with session.post(
                "https://api.resend.com/emails",
                headers=headers,
                json=payload
            ) as response:
                if response.status == 200:
                    result = await response.json()
                    self._mark_sent(alert_type)
                    logger.success(f"告警邮件发送成功 [{alert_type}]: {result.get('id', 'unknown')}")
                    return True
                else:
                    error = await response.text()
                    logger.error(f"告警邮件发送失败: {response.status} - {error}")
                    return False
                    
        except Exception as e:
            logger.error(f"发送告警邮件异常: {e}")
            return False
            
    async def send_offline_alert(self, reason: str = "未知原因") -> bool:
        """
        发送 QQ 号下线告警
        
        Args:
            reason: 下线原因
            
        Returns:
            是否发送成功
        """
        alert_type = "offline"  # 统一使用 offline 类型，所有下线事件共享冷却
        
        if self._is_in_cooldown(alert_type):
            logger.info(f"离线告警已在冷却期内，跳过发送 (原因: {reason})")
            return False
            
        subject = "⚠️ QQ Book Bot 告警: QQ号已下线"
        cooldown_hours = self._cooldown // 3600
        content = f"""QQ Book Bot 检测到 QQ 号已被下线！

下线原因: {reason}
告警次数: {self._alert_counts.get(alert_type, 0) + 1}

请及时检查：
1. 登录 Napcat WebUI (http://<服务器IP>:6099) 查看状态
2. 检查是否需要重新扫码登录
3. 检查 QQ 号是否被限制登录

此邮件由 QQ Book Bot 自动发送。
冷却时间: {cooldown_hours} 小时内不再重复发送。
"""
        return await self.send_alert(subject, content, alert_type)
        
    async def send_custom_alert(self, title: str, message: str) -> bool:
        """
        发送自定义告警
        
        Args:
            title: 告警标题
            message: 告警消息
            
        Returns:
            是否发送成功
        """
        alert_type = f"custom_{title}"
        
        if self._is_in_cooldown(alert_type):
            return False
            
        subject = f"⚠️ QQ Book Bot 告警: {title}"
        return await self.send_alert(subject, message, alert_type)
        
    def get_stats(self) -> dict:
        """获取告警统计"""
        return {
            "counts": dict(self._alert_counts),
            "last_sent": {k: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(v)) 
                         for k, v in self._last_sent.items()}
        }
        
    async def close(self):
        """关闭会话"""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None


# 全局单例
_alert_manager: Optional[AlertManager] = None


def init_alert_manager(
    resend_api_key: str,
    from_email: str,
    to_email: str,
    cooldown_hours: int = None
) -> AlertManager:
    """初始化告警管理器"""
    global _alert_manager
    _alert_manager = AlertManager(
        resend_api_key=resend_api_key,
        from_email=from_email,
        to_email=to_email,
        cooldown_hours=cooldown_hours
    )
    return _alert_manager


def get_alert_manager() -> Optional[AlertManager]:
    """获取告警管理器实例"""
    return _alert_manager
