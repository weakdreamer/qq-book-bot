"""
聊天记录存储插件
"""
import datetime
import time
import json

from loguru import logger

from plugins.base import BasePlugin


class ChatRecorderPlugin(BasePlugin):
    """
    聊天记录存储插件
    
    功能：
    - 记录所有群聊消息到数据库
    - 支持按群/时间/用户查询
    
    字段说明（参考MaiBot设计）：
    - user_nickname: QQ昵称
    - user_cardname: 群名片
    """
    
    name = "chat_recorder"
    version = "0.2.0"
    priority = 10  # 高优先级，优先记录
    description = "聊天记录存储插件"
    
    async def on_load(self, bot):
        await super().on_load(bot)
        logger.info("📝 聊天记录插件已加载")
        
    async def on_unload(self):
        await super().on_unload()
        logger.info("📝 聊天记录插件已卸载")
        
    async def handle_event(self, event_type: str, event):
        """处理事件"""
        if not self._enabled:
            return
            
        if event_type == "group_message":
            await self._record_group_message(event)
            
    async def _record_group_message(self, event):
        """记录群消息"""
        try:
            # 检查是否在启用的群列表中
            if self.bot.config.bot.enabled_groups:
                if event.group_id not in self.bot.config.bot.enabled_groups:
                    return
            
            # 使用当前时间戳（浮点数）
            timestamp = time.time()
                    
            await self.bot.db.execute("""
                INSERT INTO messages 
                (message_id, group_id, group_name, sender_id, user_nickname, user_cardname, 
                 content, message_type, raw_data, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                getattr(event, 'message_id', None),
                event.group_id,
                event.group_name,
                event.sender_id,
                getattr(event, 'user_nickname', event.sender_name),
                getattr(event, 'user_cardname', event.sender_card),
                event.message,
                event.message_type,
                json.dumps(event.raw_data, ensure_ascii=False),
                timestamp
            ))
            
            # 不每次都commit，由数据库自动管理
            await self.bot.db.commit()
            
            # 简短日志（消息内容截断显示）
            content_preview = event.message[:30] + "..." if len(event.message) > 30 else event.message
            logger.info(
                f"📝 [{event.group_name or event.group_id}] "
                f"{event.sender_card or event.sender_name}: {content_preview}"
            )
            
        except Exception as e:
            logger.error(f"📝 记录消息失败: {e}")
            
    async def get_messages(
        self,
        group_id: int = None,
        sender_id: int = None,
        start_time: float = None,
        end_time: float = None,
        limit: int = 100
    ) -> list:
        """
        查询消息
        
        Args:
            group_id: 群号
            sender_id: 发送者ID
            start_time: 开始时间（Unix时间戳）
            end_time: 结束时间（Unix时间戳）
            limit: 返回数量限制
            
        Returns:
            消息列表
        """
        conditions = []
        params = []
        
        if group_id:
            conditions.append("group_id = ?")
            params.append(group_id)
            
        if sender_id:
            conditions.append("sender_id = ?")
            params.append(sender_id)
            
        if start_time:
            conditions.append("timestamp >= ?")
            params.append(start_time)
            
        if end_time:
            conditions.append("timestamp <= ?")
            params.append(end_time)
            
        where_clause = " AND ".join(conditions) if conditions else "1=1"
        sql = f"""
            SELECT * FROM messages 
            WHERE {where_clause}
            ORDER BY timestamp DESC
            LIMIT ?
        """
        params.append(limit)
        
        return await self.bot.db.fetch_all(sql, tuple(params))
        
    async def get_stats(self, group_id: int = None) -> dict:
        """
        获取统计信息
        
        Args:
            group_id: 群号（可选，不传则统计所有）
            
        Returns:
            统计信息
        """
        # 今日开始时间戳
        today_start = datetime.datetime.now().replace(
            hour=0, minute=0, second=0, microsecond=0
        ).timestamp()
        
        if group_id:
            total = await self.bot.db.fetch_one(
                "SELECT COUNT(*) as count FROM messages WHERE group_id = ?",
                (group_id,)
            )
            today = await self.bot.db.fetch_one(
                "SELECT COUNT(*) as count FROM messages WHERE group_id = ? AND timestamp >= ?",
                (group_id, today_start)
            )
        else:
            total = await self.bot.db.fetch_one(
                "SELECT COUNT(*) as count FROM messages"
            )
            today = await self.bot.db.fetch_one(
                "SELECT COUNT(*) as count FROM messages WHERE timestamp >= ?",
                (today_start,)
            )
            
        return {
            "total_messages": total["count"] if total else 0,
            "today_messages": today["count"] if today else 0
        }
