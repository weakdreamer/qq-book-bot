"""
词云插件 - 生成群聊高频词汇云图

A类 - 定时任务（机器人自动发送）：
- 周词云：每周一早上8:00，自动为配置群发送过去一周词云
- 月词云：每月1日早上8:10，自动为配置群发送过去一月词云
- 年词云：每年1月1日早上8:20，自动为配置群发送过去一年词云

B类 - 触发式任务（用户主动查询）：
- 我的日词云/周词云/月词云/年词云：个人在当前群的高频词云
- 今日群词云：当前群今日（前推24小时）的词云
- 冷却：每个用户每天只能生成一次
"""
import asyncio
import io
import time
from datetime import datetime, timedelta
from collections import Counter
from typing import Optional, Dict, List, Tuple

import jieba
from loguru import logger
from PIL import Image, ImageDraw, ImageFont
from wordcloud import WordCloud

from plugins.base import BasePlugin, CommandInfo


class WordCloudPlugin(BasePlugin):
    """词云插件"""
    
    name = "wordcloud"
    version = "2.0.0"
    priority = 25
    description = "群聊词云生成插件"
    
    # 停用词（过滤无意义词汇）
    STOPWORDS = {
        '的', '了', '是', '在', '我', '有', '和', '就', '不', '人', '都', '一',
        '一个', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有',
        '看', '好', '自己', '这', '那', '什么', '他', '她', '它', '吧', '啊', '呢',
        '吗', '呀', '哦', '嗯', '哈', '啦', '哎', '唉', '噢', '嘛', '么', '呵',
        '这个', '那个', '就是', '可以', '知道', '还是', '这样', '那样', '怎么',
        '现在', '今天', '明天', '昨天', '刚才', '以后', '之前', '但是', '因为',
        '所以', '如果', '虽然', '或者', '而且', '然后', '不过', '其实', '真的',
        '回复', '消息', '表情', '图片', '语音', '视频', '链接', '分享', '转发',
        '群', '群聊', '机器人', 'bot', 'Bot', 'BOT', 'qq', 'QQ', 'http', 'https',
        'www', 'com', 'cn', 'org', 'net', 'app', '来自', '发送', '接收',
    }
    
    def __init__(self):
        super().__init__()
        self._task: Optional[asyncio.Task] = None
        # 冷却记录：key = (group_id, user_id), value = 日期字符串
        self._cooldown: Dict[Tuple[int, int], str] = {}
        
    async def on_load(self, bot):
        await super().on_load(bot)
        self._register_commands()
        # 启动定时任务
        self._task = asyncio.create_task(self._scheduled_task())
        logger.info("☁️ 词云插件已加载")
        
    async def on_unload(self):
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await super().on_unload()
        logger.info("☁️ 词云插件已卸载")
        
    def _register_commands(self):
        """注册命令 - B类触发式"""
        self._commands = {
            "我的日词云": CommandInfo(
                name="我的日词云",
                handler=self._cmd_my_daily,
                description="生成个人今日词云",
                usage="我的日词云",
                aliases=["我的今日词云", "个人日词云"],
                admin_only=False
            ),
            "我的周词云": CommandInfo(
                name="我的周词云",
                handler=self._cmd_my_week,
                description="生成个人本周词云",
                usage="我的周词云",
                aliases=["我的本周词云", "个人周词云"],
                admin_only=False
            ),
            "我的月词云": CommandInfo(
                name="我的月词云",
                handler=self._cmd_my_month,
                description="生成个人本月词云",
                usage="我的月词云",
                aliases=["我的本月词云", "个人月词云"],
                admin_only=False
            ),
            "我的年词云": CommandInfo(
                name="我的年词云",
                handler=self._cmd_my_year,
                description="生成个人本年词云",
                usage="我的年词云",
                aliases=["我的年度词云", "个人年词云"],
                admin_only=False
            ),
            "今日群词云": CommandInfo(
                name="今日群词云",
                handler=self._cmd_group_today,
                description="生成本群今日词云（前推24小时）",
                usage="今日群词云",
                aliases=["本群今日词云", "群日词云"],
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
                try:
                    await cmd_info.handler(event)
                except Exception as e:
                    logger.error(f"☁️ 命令执行错误 {cmd_name}: {e}")
                return
    
    # ==================== 冷却检查 ====================
    
    def _check_cooldown(self, group_id: int, user_id: int) -> bool:
        """检查冷却（每天一次）"""
        today = datetime.now().strftime("%Y-%m-%d")
        key = (group_id, user_id)
        last_date = self._cooldown.get(key, "")
        return last_date != today
        
    def _set_cooldown(self, group_id: int, user_id: int):
        """设置冷却"""
        today = datetime.now().strftime("%Y-%m-%d")
        self._cooldown[(group_id, user_id)] = today
    
    # ==================== B类：触发式命令 ====================
    
    async def _cmd_my_daily(self, event):
        """我的日词云"""
        group_id = event.group_id
        user_id = event.sender_id
        
        if not self._check_cooldown(group_id, user_id):
            await self.send_group_message(group_id, "你今天已经生成过词云了，明天再来吧~")
            return
        
        # 立即设置冷却，防止API超时后可重复调用
        self._set_cooldown(group_id, user_id)
        
        # 今日开始时间
        today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        start_time = today_start.timestamp()
        end_time = time.time()
        
        await self._generate_user_wordcloud(group_id, user_id, start_time, end_time, "我的今日词云")
        
    async def _cmd_my_week(self, event):
        """我的周词云"""
        group_id = event.group_id
        user_id = event.sender_id
        
        if not self._check_cooldown(group_id, user_id):
            await self.send_group_message(group_id, "你今天已经生成过词云了，明天再来吧~")
            return
        
        self._set_cooldown(group_id, user_id)
        
        # 本周开始时间（周一）
        now = datetime.now()
        week_start = now - timedelta(days=now.weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
        start_time = week_start.timestamp()
        end_time = time.time()
        
        await self._generate_user_wordcloud(group_id, user_id, start_time, end_time, "我的本周词云")
        
    async def _cmd_my_month(self, event):
        """我的月词云"""
        group_id = event.group_id
        user_id = event.sender_id
        
        if not self._check_cooldown(group_id, user_id):
            await self.send_group_message(group_id, "你今天已经生成过词云了，明天再来吧~")
            return
        
        self._set_cooldown(group_id, user_id)
        
        # 本月开始时间
        month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        start_time = month_start.timestamp()
        end_time = time.time()
        
        await self._generate_user_wordcloud(group_id, user_id, start_time, end_time, "我的本月词云")
        
    async def _cmd_my_year(self, event):
        """我的年词云"""
        group_id = event.group_id
        user_id = event.sender_id
        
        if not self._check_cooldown(group_id, user_id):
            await self.send_group_message(group_id, "你今天已经生成过词云了，明天再来吧~")
            return
        
        self._set_cooldown(group_id, user_id)
        
        # 本年开始时间
        year_start = datetime.now().replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        start_time = year_start.timestamp()
        end_time = time.time()
        
        await self._generate_user_wordcloud(group_id, user_id, start_time, end_time, "我的年度词云")
        
    async def _cmd_group_today(self, event):
        """今日群词云（前推24小时）"""
        group_id = event.group_id
        user_id = event.sender_id
        
        if not self._check_cooldown(group_id, user_id):
            await self.send_group_message(group_id, "你今天已经生成过词云了，明天再来吧~")
            return
        
        self._set_cooldown(group_id, user_id)
        
        # 前推24小时
        end_time = time.time()
        start_time = end_time - 24 * 3600
        
        await self._generate_group_wordcloud(group_id, start_time, end_time, "本群今日词云")
    
    # ==================== A类：定时任务 ====================
    
    async def _scheduled_task(self):
        """定时任务主循环"""
        await asyncio.sleep(60)  # 启动后等待
        
        while self._enabled:
            try:
                await self._check_and_send_scheduled()
            except Exception as e:
                logger.error(f"☁️ 定时词云任务错误: {e}")
                
            # 每10分钟检查一次
            await asyncio.sleep(600)
            
    async def _check_and_send_scheduled(self):
        """检查是否需要发送定时词云"""
        now = datetime.now()
        
        # 获取配置的定时词云群列表
        scheduled_groups = self.get_config("scheduled_groups", [])
        if not scheduled_groups:
            return
            
        # 判断时间点
        hour, minute = now.hour, now.minute
        
        # 周一早上8:00 - 周词云
        if now.weekday() == 0 and hour == 8 and minute < 10:
            await self._send_scheduled_wordcloud(scheduled_groups, "week", "周")
            
        # 每月1日早上8:10 - 月词云
        if now.day == 1 and hour == 8 and 10 <= minute < 20:
            await self._send_scheduled_wordcloud(scheduled_groups, "month", "月")
            
        # 每年1月1日早上8:20 - 年词云
        if now.month == 1 and now.day == 1 and hour == 8 and 20 <= minute < 30:
            await self._send_scheduled_wordcloud(scheduled_groups, "year", "年")
            
    async def _send_scheduled_wordcloud(self, group_ids: List[int], period: str, period_name: str):
        """发送定时词云到配置的群"""
        logger.info(f"☁️ 开始发送{period_name}词云到 {len(group_ids)} 个群...")
        
        # 计算时间范围
        now = time.time()
        if period == "week":
            start_time = now - 7 * 86400
        elif period == "month":
            start_time = now - 30 * 86400
        else:  # year
            start_time = now - 365 * 86400
            
        for group_id in group_ids:
            try:
                # 先发送提示
                await self.send_group_message(
                    group_id, 
                    f"📅 本群过去一{period_name}的高频词云来了！"
                )
                
                # 生成并发送词云
                await self._generate_group_wordcloud(
                    group_id, start_time, now, 
                    f"本群{period_name}词云"
                )
                
                # 群间隔1分钟
                await asyncio.sleep(60)
                
            except Exception as e:
                logger.error(f"☁️ 群 {group_id} 词云发送失败: {e}")
                
        logger.info(f"☁️ {period_name}词云发送完成")
    
    # ==================== 核心生成逻辑 ====================
    
    async def _generate_user_wordcloud(
        self, 
        group_id: int, 
        user_id: int,
        start_time: float, 
        end_time: float,
        title: str
    ):
        """生成用户词云"""
        messages = await self._fetch_user_messages(group_id, user_id, start_time, end_time)
        
        if len(messages) < 10:
            await self.send_group_message(group_id, "你的发言太少了，无法生成词云~")
            return
            
        image_data = await self._create_wordcloud_image(messages, title)
        
        if image_data:
            start_date = datetime.fromtimestamp(start_time).strftime("%m-%d")
            end_date = datetime.fromtimestamp(end_time).strftime("%m-%d")
            await self._send_wordcloud_image(group_id, image_data, title, f"{start_date} ~ {end_date}")
        else:
            await self.send_group_message(group_id, "生成词云失败，词汇数据不足~")
            
    async def _generate_group_wordcloud(
        self, 
        group_id: int,
        start_time: float, 
        end_time: float,
        title: str
    ):
        """生成群词云"""
        messages = await self._fetch_group_messages(group_id, start_time, end_time)
        
        if len(messages) < 20:
            await self.send_group_message(group_id, "本群消息太少了，无法生成词云~")
            return
            
        image_data = await self._create_wordcloud_image(messages, title)
        
        if image_data:
            start_date = datetime.fromtimestamp(start_time).strftime("%m-%d")
            end_date = datetime.fromtimestamp(end_time).strftime("%m-%d")
            await self._send_wordcloud_image(group_id, image_data, title, f"{start_date} ~ {end_date}")
        else:
            await self.send_group_message(group_id, "生成词云失败，词汇数据不足~")
    
    # ==================== 数据获取 ====================
    
    async def _fetch_user_messages(
        self,
        group_id: int,
        user_id: int,
        start_time: float,
        end_time: float
    ) -> List[str]:
        """获取用户消息"""
        rows = await self.bot.db.fetch_all(
            """SELECT content FROM messages 
               WHERE group_id = ? AND sender_id = ? 
               AND timestamp >= ? AND timestamp <= ?
               AND content IS NOT NULL""",
            (group_id, user_id, start_time, end_time)
        )
        return [row['content'] for row in rows if row['content']]
        
    async def _fetch_group_messages(
        self,
        group_id: int,
        start_time: float,
        end_time: float
    ) -> List[str]:
        """获取群消息"""
        rows = await self.bot.db.fetch_all(
            """SELECT content FROM messages 
               WHERE group_id = ?
               AND timestamp >= ? AND timestamp <= ?
               AND content IS NOT NULL""",
            (group_id, start_time, end_time)
        )
        return [row['content'] for row in rows if row['content']]
    
    # ==================== 图片生成 ====================
    
    async def _create_wordcloud_image(
        self, 
        messages: List[str],
        title: str
    ) -> Optional[bytes]:
        """创建词云图片"""
        # 分词
        words = []
        for msg in messages:
            # 过滤特殊消息
            if msg.startswith(('[图片]', '[语音]', '[视频]', '[链接]', '[分享]', '回复', '[CQ:')):
                continue
            words.extend(jieba.lcut(msg))
            
        # 过滤停用词和短词
        words = [w for w in words if len(w) >= 2 and w not in self.STOPWORDS]
        
        if len(words) < 20:
            return None
            
        # 统计词频
        word_freq = Counter(words)
        top_words = dict(word_freq.most_common(50))
        
        if not top_words:
            return None
            
        try:
            font_path = self._get_font_path()
            
            wc = WordCloud(
                font_path=font_path,
                width=800,
                height=600,
                background_color='white',
                max_words=50,
                max_font_size=120,
                min_font_size=16,
                random_state=42,
                colormap='viridis',
            )
            wc.generate_from_frequencies(top_words)
            
            img = wc.to_image()
            img = self._add_title(img, title)
            
            buffer = io.BytesIO()
            img.save(buffer, format='PNG')
            return buffer.getvalue()
            
        except Exception as e:
            logger.error(f"☁️ 创建词云图片失败: {e}")
            return None
            
    def _get_font_path(self) -> Optional[str]:
        """获取中文字体路径"""
        import os
        font_paths = [
            '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
            '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
            '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
        ]
        for path in font_paths:
            if os.path.exists(path):
                return path
        return None
        
    def _add_title(self, img: Image.Image, title: str) -> Image.Image:
        """添加标题"""
        new_height = img.height + 60
        new_img = Image.new('RGB', (img.width, new_height), 'white')
        new_img.paste(img, (0, 60))
        
        draw = ImageDraw.Draw(new_img)
        font_path = self._get_font_path()
        try:
            font = ImageFont.truetype(font_path, 28) if font_path else ImageFont.load_default()
        except:
            font = ImageFont.load_default()
            
        bbox = draw.textbbox((0, 0), title, font=font)
        text_width = bbox[2] - bbox[0]
        x = (img.width - text_width) // 2
        draw.text((x, 15), title, fill='#333333', font=font)
        
        return new_img
        
    async def _send_wordcloud_image(
        self, 
        group_id: int, 
        image_data: bytes,
        title: str,
        subtitle: str = ""
    ):
        """发送词云图片"""
        import base64
        img_base64 = base64.b64encode(image_data).decode()
        message = f"[CQ:image,file=base64://{img_base64}]"
        if subtitle:
            message += f"\n{title}\n📅 {subtitle}"
        await self.send_group_message(group_id, message)
