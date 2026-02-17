"""
漂流瓶插件 - 跨群聊天功能

功能：
1. 扔漂流瓶：将消息投入"大海"，随机被其他群捞到
2. 捞漂流瓶：从"大海"中随机获取一条消息
3. 可配置开启群聊、漂流瓶保留时间等
"""
import random
import time
from datetime import datetime
from typing import Optional, Dict, List

from loguru import logger

from plugins.base import BasePlugin, CommandInfo


class DriftBottlePlugin(BasePlugin):
    """漂流瓶插件"""
    
    name = "drift_bottle"
    version = "1.0.0"
    priority = 27
    description = "跨群漂流瓶插件"
    
    def __init__(self):
        super().__init__()
        
    async def on_load(self, bot):
        await super().on_load(bot)
        
        # 初始化数据库表
        await self._init_database()
        
        # 注册命令
        self._register_commands()
        
        logger.info("🍾 漂流瓶插件已加载")
        
    async def on_unload(self):
        await super().on_unload()
        logger.info("🍺 漂流瓶插件已卸载")
        
    async def _init_database(self):
        """初始化数据库表"""
        await self.bot.db.execute("""
            CREATE TABLE IF NOT EXISTS drift_bottles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                sender_id INTEGER NOT NULL,
                sender_name TEXT,
                source_group_id INTEGER NOT NULL,
                source_group_name TEXT,
                created_at REAL NOT NULL,
                picked_at REAL,
                picked_by INTEGER,
                picked_group_id INTEGER,
                enabled INTEGER DEFAULT 1
            )
        """)
        await self.bot.db.commit()
        
    def _register_commands(self):
        """注册命令"""
        self._commands = {
            "扔瓶子": CommandInfo(
                name="扔瓶子",
                handler=self._cmd_throw_bottle,
                description="扔出一个漂流瓶",
                usage="扔瓶子 [内容]",
                aliases=["扔漂流瓶", "投瓶子"],
                admin_only=False
            ),
            "捞瓶子": CommandInfo(
                name="捞瓶子",
                handler=self._cmd_pick_bottle,
                description="捞一个漂流瓶",
                usage="捞瓶子",
                aliases=["捞漂流瓶", "捡瓶子"],
                admin_only=False
            ),
            "我的瓶子": CommandInfo(
                name="我的瓶子",
                handler=self._cmd_my_bottles,
                description="查看自己扔出的瓶子",
                usage="我的瓶子",
                aliases=["我的漂流瓶"],
                admin_only=False
            ),
        }
        
    async def handle_event(self, event_type: str, event):
        """处理群消息命令"""
        if event_type != "group_message":
            return

        message = event.message.strip()

        # 匹配命令
        for cmd_name, cmd_info in self._commands.items():
            if message.startswith(cmd_name):
                args = message[len(cmd_name):].strip()
                try:
                    await cmd_info.handler(event, args)
                except Exception as e:
                    logger.error(f"🍺 命令执行错误 {cmd_name}: {e}")
                return
        
    def _is_enabled_for_group(self, group_id: int) -> bool:
        """检查群是否启用"""
        config = self.get_config("enabled_groups", [])
        if not config:
            return True
        return group_id in config
        
    # ==================== 命令处理 ====================
    
    async def _cmd_throw_bottle(self, event, args: str):
        """扔漂流瓶"""
        group_id = event.group_id
        user_id = event.sender_id
        user_name = event.sender_card or event.sender_name
        
        if not self._is_enabled_for_group(group_id):
            await self.send_group_message(group_id, "本群未启用漂流瓶功能")
            return
            
        content = args.strip()
        if not content:
            await self.send_group_message(group_id, "❌ 瓶子里得装点东西吧？\n用法：扔瓶子 [你想说的话]")
            return
            
        if len(content) > 500:
            await self.send_group_message(group_id, "漂流瓶内容太长了，最多500字~")
            return
            
        # 保存漂流瓶
        await self.bot.db.execute("""
            INSERT INTO drift_bottles 
            (content, sender_id, sender_name, source_group_id, source_group_name, created_at, enabled)
            VALUES (?, ?, ?, ?, ?, ?, 1)
        """, (content, user_id, user_name, group_id, event.group_name, time.time()))
        await self.bot.db.commit()
        
        await self.send_group_message(
            group_id, 
            f"🍾 你的漂流瓶已经扔进大海啦~\n希望能被有缘人捞到！"
        )
        
        logger.info(f"🍺 漂流瓶扔出: 用户{user_id} -> {content[:30]}...")
        
    async def _cmd_pick_bottle(self, event, args: str):
        """捞漂流瓶"""
        group_id = event.group_id
        user_id = event.sender_id
        
        if not self._is_enabled_for_group(group_id):
            await self.send_group_message(group_id, "本群未启用漂流瓶功能")
            return
            
        # 获取一个未被捡过的漂流瓶（排除自己扔的）
        bottle = await self.bot.db.fetch_one("""
            SELECT * FROM drift_bottles 
            WHERE enabled = 1 AND picked_at IS NULL AND sender_id != ?
            AND source_group_id != ?
            ORDER BY RANDOM() LIMIT 1
        """, (user_id, group_id))
        
        if not bottle:
            await self.send_group_message(group_id, "大海空空如也，暂时没有漂流瓶~\n不如你扔一个试试？")
            return
            
        # 标记为已捡
        await self.bot.db.execute("""
            UPDATE drift_bottles 
            SET picked_at = ?, picked_by = ?, picked_group_id = ?
            WHERE id = ?
        """, (time.time(), user_id, group_id, bottle['id']))
        await self.bot.db.commit()
        
        # 格式化时间
        throw_time = datetime.fromtimestamp(bottle['created_at']).strftime("%Y-%m-%d %H:%M")
        
        # 获取来源信息
        source_user = bottle['sender_name'] or '神秘人'
        source_group = bottle['source_group_name'] or '神秘群'
        
        # 发送消息
        msg = (
            f"🍾 你捞到了一个漂流瓶！\n\n"
            f"📅 投放时间: {throw_time}\n"
            f"👤 来自: {source_user}（{source_group}）\n\n"
            f"📝 内容:\n{bottle['content']}\n"
        )
        
        await self.send_group_message(group_id, msg)
        
        logger.info(f"🍺 漂流瓶被捞: 瓶子{bottle['id']} -> 用户{user_id}")
        
    async def _cmd_my_bottles(self, event, args: str):
        """查看自己的瓶子"""
        group_id = event.group_id
        user_id = event.sender_id
        
        if not self._is_enabled_for_group(group_id):
            return
            
        # 获取用户扔的瓶子（最近5个）
        bottles = await self.bot.db.fetch_all("""
            SELECT id, content, created_at, picked_at, picked_group_id
            FROM drift_bottles 
            WHERE sender_id = ?
            ORDER BY created_at DESC
            LIMIT 5
        """, (user_id,))
        
        if not bottles:
            await self.send_group_message(group_id, "你还没有扔过漂流瓶~\n试试：扔漂流瓶 [内容]")
            return
            
        msg = "🍾 你的漂流瓶状态:\n\n"
        for bottle in bottles:
            status = "🟢 漂流中" if not bottle['picked_at'] else "🔴 已被捞"
            throw_time = datetime.fromtimestamp(bottle['created_at']).strftime("%m-%d %H:%M")
            content_preview = bottle['content'][:20] + "..." if len(bottle['content']) > 20 else bottle['content']
            msg += f"{status} [{throw_time}] {content_preview}\n"
            
        # 统计
        total = len(bottles)
        picked = sum(1 for b in bottles if b['picked_at'])
        msg += f"\n共 {total} 个瓶子，{picked} 个被捞到"
        
        await self.send_group_message(group_id, msg)
        
    # ==================== 定时清理 ====================
    
    async def cleanup_old_bottles(self, days: int = 30):
        """清理过期的漂流瓶"""
        cutoff_time = time.time() - days * 86400
        
        result = await self.bot.db.execute(
            "DELETE FROM drift_bottles WHERE created_at < ? AND picked_at IS NOT NULL",
            (cutoff_time,)
        )
        await self.bot.db.commit()
        
        logger.info(f"🍺 清理了过期漂流瓶")
