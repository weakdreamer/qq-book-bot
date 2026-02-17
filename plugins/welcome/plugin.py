"""
迎新插件
"""
import time
from loguru import logger

from plugins.base import BasePlugin


class WelcomePlugin(BasePlugin):
    """
    迎新插件
    
    功能：
    - 新成员入群时发送欢迎消息
    - 支持自定义欢迎语模板
    """
    
    name = "welcome"
    version = "0.1.0"
    priority = 20
    description = "迎新通知插件"
    
    # 默认欢迎语模板
    DEFAULT_TEMPLATE = "欢迎 {nickname} 加入本群！"
    
    async def on_load(self, bot):
        await super().on_load(bot)
        logger.info("👋 迎新插件已加载")
        
    async def on_unload(self):
        await super().on_unload()
        logger.info("👋 迎新插件已卸载")
        
    async def handle_event(self, event_type: str, event):
        """处理事件"""
        if not self._enabled:
            return
            
        if event_type == "group_increase":
            await self._handle_group_increase(event)
            
    async def _handle_group_increase(self, event):
        """处理入群事件"""
        try:
            group_id = event.group_id
            user_id = event.sender_id
            
            # 检查是否在启用的群列表中
            if self.bot.config.bot.enabled_groups:
                if group_id not in self.bot.config.bot.enabled_groups:
                    logger.debug(f"👋 群 {group_id} 不在启用列表，跳过迎新")
                    return
                    
            # 检查是否是机器人自己入群
            # 这里需要获取机器人自己的QQ号，暂时跳过
            
            logger.info(f"👋 检测到新成员入群: 群{group_id} 用户{user_id}")
            
            # 优先从配置文件读取默认欢迎语
            template = self.get_config("default_message", self.DEFAULT_TEMPLATE)
            
            # 获取群配置中的欢迎语（可覆盖默认配置）
            group_config = await self.bot.db.fetch_one(
                "SELECT welcome_message FROM group_configs WHERE group_id = ?",
                (group_id,)
            )
            
            if group_config and group_config.get("welcome_message"):
                template = group_config["welcome_message"]
            
            # 获取新成员信息
            try:
                member_info = await self.bot.ws_client.get_group_member_info(
                    group_id, user_id
                )
                nickname = member_info.get("data", {}).get(
                    "card", 
                    member_info.get("data", {}).get("nickname", "新成员")
                )
            except Exception:
                nickname = "新成员"
                
            # 替换模板变量
            message = template.format(
                nickname=nickname,
                user_id=user_id,
                group_id=group_id
            )
            
            # 发送欢迎消息
            await self.bot.ws_client.send_group_message(group_id, message)
            
            logger.info(f"👋 欢迎消息已发送: 群{group_id} 用户{user_id} ({nickname})")
            
            # 记录操作日志
            await self.bot.db.execute(
                """INSERT INTO operation_logs (operation, status, message, timestamp)
                   VALUES (?, ?, ?, ?)""",
                ("welcome", "success", f"群{group_id} 用户{user_id}", time.time())
            )
            await self.bot.db.commit()
            
        except Exception as e:
            logger.error(f"👋 迎新处理失败: {e}")
