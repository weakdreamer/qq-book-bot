"""
发言榜插件 - 统计群聊发言数据

功能：
1. 天榜（全局）：总榜/年榜/月榜/日榜，所有群发言数量
2. 地榜（本群）：总榜/年榜/月榜/日榜，本群前十
3. 人榜（个人）：本群发言条数和占比
4. 江湖榜（跨群个人）：所有群发言条数，前十排名
"""
import io
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Tuple

from loguru import logger
from PIL import Image, ImageDraw, ImageFont

from plugins.base import BasePlugin, CommandInfo


class RankingPlugin(BasePlugin):
    """发言榜插件"""
    
    name = "ranking"
    version = "1.0.0"
    priority = 26
    description = "群聊发言排行榜插件"
    
    def __init__(self):
        super().__init__()
        self._earliest_record_time: Optional[float] = None
        self._excluded_users: List[int] = []  # 排除的用户ID列表
        
    async def on_load(self, bot):
        await super().on_load(bot)
        
        # 注册命令
        self._register_commands()
        
        # 获取排除用户列表
        self._excluded_users = self.get_config("excluded_users", [])
        
        # 获取最早记录时间
        await self._get_earliest_time()
        
        logger.info(f"📊 发言榜插件已加载，排除用户: {self._excluded_users}")
        
    async def on_unload(self):
        await super().on_unload()
        logger.info("📊 发言榜插件已卸载")
        
    def _register_commands(self):
        """注册命令"""
        self._commands = {
            "查询天榜": CommandInfo(
                name="天榜",
                handler=self._cmd_global_ranking,
                description="查询全局发言榜",
                usage="查询天榜 [总榜/年榜/月榜/日榜]",
                aliases=["天榜"],
                admin_only=False
            ),
            "查询地榜": CommandInfo(
                name="地榜",
                handler=self._cmd_group_ranking,
                description="查询本群发言榜",
                usage="查询地榜 [总榜/年榜/月榜/日榜]",
                aliases=["地榜", "群榜"],
                admin_only=False
            ),
            "查询人榜": CommandInfo(
                name="人榜",
                handler=self._cmd_personal_ranking,
                description="查询个人发言统计",
                usage="查询人榜 [年/月/日]",
                aliases=["人榜", "我的发言", "发言统计"],
                admin_only=False
            ),
            "查询江湖榜": CommandInfo(
                name="江湖榜",
                handler=self._cmd_cross_group_ranking,
                description="查询跨群发言榜",
                usage="查询江湖榜 [总榜/年榜/月榜/日榜]",
                aliases=["江湖榜", "跨群榜"],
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
                    logger.error(f"📊 命令执行错误 {cmd_name}: {e}")
                return
        
    def _is_enabled_for_group(self, group_id: int) -> bool:
        """检查群是否启用"""
        config = self.get_config("enabled_groups", [])
        if not config:
            return True
        return group_id in config
        
    async def _get_earliest_time(self):
        """获取最早记录时间"""
        try:
            row = await self.bot.db.fetch_one(
                "SELECT MIN(timestamp) as earliest FROM messages"
            )
            if row and row['earliest']:
                self._earliest_record_time = row['earliest']
        except Exception as e:
            logger.error(f"📊 获取最早记录时间失败: {e}")
            
    def _get_time_range(self, period: str) -> Tuple[float, float]:
        """获取时间范围"""
        now = time.time()
        
        if period == "日榜" or period == "day":
            # 今天0点到现在
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            start = today.timestamp()
            return start, now
        elif period == "月榜" or period == "month":
            # 本月1日到现在
            month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            start = month_start.timestamp()
            return start, now
        elif period == "年榜" or period == "year":
            # 今年1月1日到现在
            year_start = datetime.now().replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
            start = year_start.timestamp()
            return start, now
        else:  # 总榜
            return 0, now
            
    # ==================== 命令处理 ====================
    
    def _build_excluded_users_condition(self) -> str:
        """构建排除用户的SQL条件"""
        if not self._excluded_users:
            return ""
        placeholders = ",".join("?" * len(self._excluded_users))
        return f" AND sender_id NOT IN ({placeholders})"
        
    async def _cmd_global_ranking(self, event, args: str):
        """天榜：全局发言统计"""
        group_id = event.group_id
        
        if not self._is_enabled_for_group(group_id):
            return
            
        period = args.strip() or "总榜"
        start_time, end_time = self._get_time_range(period)
        
        # 构建排除条件
        exclude_condition = self._build_excluded_users_condition()
        params = [start_time, end_time] + self._excluded_users
        
        # 统计所有群的消息数
        rows = await self.bot.db.fetch_all(
            f"""SELECT group_id, group_name, COUNT(*) as count 
               FROM messages 
               WHERE timestamp >= ? AND timestamp <= ?{exclude_condition}
               GROUP BY group_id 
               ORDER BY count DESC 
               LIMIT 10""",
            params
        )
        
        if not rows:
            await self.send_group_message(group_id, f"暂无{period}数据")
            return
            
        # 准备数据
        ranking_data = []
        for row in rows:
            name = row['group_name'] or f"群{row['group_id']}"
            ranking_data.append((name, row['count']))
        
        # 生成图片
        image_data = await self._create_ranking_image(
            title=f"天榜 · {period}",
            data=ranking_data,
            subtitle=f"统计时间: {self._format_time(start_time)} 起"
        )
        
        if image_data:
            await self._send_image(group_id, image_data)
        else:
            # 文字版
            msg = f"【天榜 · {period}】\n统计时间: {self._format_time(start_time)} 起\n\n"
            for i, (name, count) in enumerate(ranking_data, 1):
                msg += f"{i}. {name}: {count}条\n"
            await self.send_group_message(group_id, msg)
            
    async def _cmd_group_ranking(self, event, args: str):
        """地榜：本群发言榜"""
        group_id = event.group_id
        
        if not self._is_enabled_for_group(group_id):
            return
            
        period = args.strip() or "总榜"
        start_time, end_time = self._get_time_range(period)
        
        # 构建排除条件
        exclude_condition = self._build_excluded_users_condition()
        params = [group_id, start_time, end_time] + self._excluded_users
        
        # 统计本群用户发言数
        rows = await self.bot.db.fetch_all(
            f"""SELECT sender_id, user_nickname, user_cardname, COUNT(*) as count 
               FROM messages 
               WHERE group_id = ? AND timestamp >= ? AND timestamp <= ?{exclude_condition}
               GROUP BY sender_id 
               ORDER BY count DESC 
               LIMIT 10""",
            params
        )
        
        if not rows:
            await self.send_group_message(group_id, f"暂无{period}数据")
            return
            
        # 本群总消息数（排除用户后）
        total_row = await self.bot.db.fetch_one(
            f"SELECT COUNT(*) as count FROM messages WHERE group_id = ? AND timestamp >= ? AND timestamp <= ?{exclude_condition}",
            params
        )
        total_count = total_row['count'] if total_row else 0
        
        # 生成图片
        image_data = await self._create_ranking_image(
            title=f"地榜 · {period}",
            data=[(row['user_cardname'] or row['user_nickname'] or f"用户{row['sender_id']}", row['count']) for row in rows],
            subtitle=f"本群共 {total_count} 条消息"
        )
        
        if image_data:
            await self._send_image(group_id, image_data)
        else:
            msg = f"【地榜 · {period}】\n本群共 {total_count} 条消息\n\n"
            for i, row in enumerate(rows, 1):
                name = row['user_cardname'] or row['user_nickname'] or f"用户{row['sender_id']}"
                msg += f"{i}. {name}: {row['count']}条\n"
            await self.send_group_message(group_id, msg)
            
    async def _cmd_personal_ranking(self, event, args: str):
        """人榜：个人发言统计"""
        group_id = event.group_id
        user_id = event.sender_id
        
        if not self._is_enabled_for_group(group_id):
            return
            
        period = args.strip() or "总榜"
        start_time, end_time = self._get_time_range(period)
        
        # 构建排除条件
        exclude_condition = self._build_excluded_users_condition()
        params_base = [group_id, start_time, end_time] + self._excluded_users
        
        # 用户发言数（不排除自己，即使自己在排除列表中）
        user_row = await self.bot.db.fetch_one(
            """SELECT COUNT(*) as count FROM messages 
               WHERE group_id = ? AND sender_id = ? AND timestamp >= ? AND timestamp <= ?""",
            (group_id, user_id, start_time, end_time)
        )
        user_count = user_row['count'] if user_row else 0
        
        # 本群总消息数（排除指定用户）
        total_row = await self.bot.db.fetch_one(
            f"SELECT COUNT(*) as count FROM messages WHERE group_id = ? AND timestamp >= ? AND timestamp <= ?{exclude_condition}",
            params_base
        )
        total_count = total_row['count'] if total_row else 1
        
        # 计算占比
        percentage = (user_count / total_count * 100) if total_count > 0 else 0
        
        # 获取排名（排除指定用户后）
        rank_row = await self.bot.db.fetch_one(
            f"""SELECT COUNT(*) + 1 as rank FROM (
                SELECT sender_id, COUNT(*) as cnt FROM messages 
                WHERE group_id = ? AND timestamp >= ? AND timestamp <= ?{exclude_condition}
                GROUP BY sender_id 
                HAVING cnt > ?
               )""",
            params_base + [user_count]
        )
        rank = rank_row['rank'] if rank_row else 0
        
        start_date = self._format_time(start_time) if start_time > 0 else "有记录以来"
        
        msg = (
            f"【人榜 · {period}】\n\n"
            f"从 {start_date} 开始\n"
            f"你在本群发言 {user_count} 条\n"
            f"占据同时期群聊消息的 {percentage:.1f}%\n"
            f"当前排名: 第 {rank} 名"
        )
        await self.send_group_message(group_id, msg)
        
    async def _cmd_cross_group_ranking(self, event, args: str):
        """江湖榜：跨群个人发言榜"""
        group_id = event.group_id
        user_id = event.sender_id
        
        if not self._is_enabled_for_group(group_id):
            return
            
        period = args.strip() or "总榜"
        start_time, end_time = self._get_time_range(period)
        
        # 构建排除条件
        exclude_condition = self._build_excluded_users_condition()
        params = [start_time, end_time] + self._excluded_users
        
        # 用户在所有群的总发言数（不排除自己）
        user_row = await self.bot.db.fetch_one(
            """SELECT COUNT(*) as count FROM messages 
               WHERE sender_id = ? AND timestamp >= ? AND timestamp <= ?""",
            (user_id, start_time, end_time)
        )
        user_count = user_row['count'] if user_row else 0
        
        # 跨群前十（排除指定用户）
        top_rows = await self.bot.db.fetch_all(
            f"""SELECT sender_id, user_nickname, COUNT(*) as count 
               FROM messages 
               WHERE timestamp >= ? AND timestamp <= ?{exclude_condition}
               GROUP BY sender_id 
               ORDER BY count DESC 
               LIMIT 10""",
            params
        )
        
        # 检查是否上榜
        rank = 0
        for i, row in enumerate(top_rows, 1):
            if row['sender_id'] == user_id:
                rank = i
                break
                
        if rank > 0:
            msg = f"【江湖榜 · {period}】\n\n你这个大水笔现在是榜 {rank} 呢！\n总发言: {user_count} 条\n\n"
        else:
            msg = f"【江湖榜 · {period}】\n\n你未上榜~\n你的总发言: {user_count} 条\n\n"
            
        # 列出前十
        msg += "🏆 跨群发言榜:\n"
        for i, row in enumerate(top_rows, 1):
            name = row['user_nickname'] or f"用户{row['sender_id']}"
            msg += f"{i}. {name}: {row['count']}条\n"
            
        await self.send_group_message(group_id, msg)
        
    # ==================== 图片生成 ====================
    
    async def _create_ranking_image(
        self,
        title: str,
        data: List[Tuple[str, int]],
        subtitle: str = ""
    ) -> Optional[bytes]:
        """创建排行榜图片"""
        try:
            # 创建图片
            width, height = 600, 100 + len(data) * 40
            img = Image.new('RGB', (width, height), 'white')
            draw = ImageDraw.Draw(img)
            
            # 获取字体
            try:
                font_large = ImageFont.truetype(self._get_font_path() or None, 24)
                font_medium = ImageFont.truetype(self._get_font_path() or None, 18)
            except:
                font_large = ImageFont.load_default()
                font_medium = font_large
                
            # 绘制标题
            draw.text((width // 2, 20), title, fill='black', font=font_large, anchor='mt')
            
            if subtitle:
                draw.text((width // 2, 55), subtitle, fill='gray', font=font_medium, anchor='mt')
                
            # 绘制排行
            y = 100
            for i, (name, count) in enumerate(data, 1):
                # 排名
                medal = ['🥇', '🥈', '🥉'][i-1] if i <= 3 else f"{i}."
                text = f"{medal} {name}: {count}条"
                draw.text((30, y), text, fill='black', font=font_medium)
                y += 40
                
            # 转为 bytes
            buffer = io.BytesIO()
            img.save(buffer, format='PNG')
            return buffer.getvalue()
            
        except Exception as e:
            logger.error(f"📊 创建排行榜图片失败: {e}")
            return None
            
    def _get_font_path(self) -> Optional[str]:
        """获取字体路径"""
        import os
        font_paths = [
            '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
            '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
            '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        ]
        for path in font_paths:
            if os.path.exists(path):
                return path
        return None
        
    async def _send_image(self, group_id: int, image_data: bytes):
        """发送图片"""
        import base64
        img_base64 = base64.b64encode(image_data).decode()
        message = f"[CQ:image,file=base64://{img_base64}]"
        await self.send_group_message(group_id, message)
        
    def _format_time(self, timestamp: float) -> str:
        """格式化时间"""
        if timestamp == 0:
            return "有记录以来"
        return datetime.fromtimestamp(timestamp).strftime("%Y年%m月%d日")
