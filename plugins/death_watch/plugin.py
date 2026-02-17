"""
报丧鸟插件 - 检测群聊死亡并发送告警

检测方式：
1. 监听 group_decrease 事件（机器人被踢出群）
2. 定期检查群列表变化（检测群消失）
"""
import asyncio
from datetime import datetime
from typing import Dict, Set, Optional

from loguru import logger
from plugins.base import BasePlugin


class DeathWatchPlugin(BasePlugin):
    """报丧鸟插件"""
    
    name = "death_watch"
    description = "检测群聊死亡并发送告警"
    version = "1.0.0"
    
    # 告警消息模板
    ALERT_TEMPLATE = (
        "@全体成员 本机检测到「{group_name}」号太空港，"
        "遭遇了不可抗的外力轰击，"
        "已于{time}陷入静默。"
        "死不可怕，死亡是凉爽的夏夜，可供「{group_name}」无忧的安眠。"
    )
    
    def __init__(self, bot):
        super().__init__(bot)
        
        # 机器人自己的QQ号
        self._self_id: Optional[int] = None
        
        # 已知的群列表 {group_id: group_name}
        self._known_groups: Dict[int, str] = {}
        
        # 已死亡的群（避免重复告警）
        self._dead_groups: Set[int] = set()
        
        # 检查任务
        self._check_task: Optional[asyncio.Task] = None
        
        # 命令（此插件无用户命令）
        self._commands = {}
        
    async def on_load(self):
        """插件加载"""
        logger.info("🐦 报丧鸟插件加载中...")
        
        # 获取机器人自己的QQ号
        await self._fetch_self_id()
        
        # 初始化已知群列表
        await self._init_known_groups()
        
        # 启动定期检查任务
        self._check_task = asyncio.create_task(self._periodic_check())
        
        logger.info(f"🐦 报丧鸟就位，机器人QQ: {self._self_id}，监控 {len(self._known_groups)} 个群")
        
    async def on_unload(self):
        """插件卸载"""
        if self._check_task:
            self._check_task.cancel()
            try:
                await self._check_task
            except asyncio.CancelledError:
                pass
        logger.info("🐦 报丧鸟已离岗")
        
    async def _fetch_self_id(self):
        """获取机器人自己的QQ号"""
        try:
            result = await self.bot.ws_client.get_login_info()
            if result.get("status") == "ok":
                data = result.get("data", {})
                self._self_id = data.get("user_id")
                nickname = data.get("nickname", "")
                logger.info(f"🐦 机器人信息: {self._self_id} ({nickname})")
        except Exception as e:
            logger.warning(f"🐦 获取机器人信息失败: {e}，将使用事件数据判断")
            
    async def _init_known_groups(self):
        """初始化已知群列表"""
        try:
            result = await self.bot.ws_client.get_group_list()
            if result.get("status") == "ok":
                groups = result.get("data", [])
                for group in groups:
                    group_id = group.get("group_id")
                    group_name = group.get("group_name", f"群{group_id}")
                    self._known_groups[group_id] = group_name
                logger.info(f"🐦 已记录 {len(self._known_groups)} 个群")
        except Exception as e:
            logger.error(f"🐦 获取群列表失败: {e}")
            
    async def _periodic_check(self):
        """定期检查群列表变化（每小时检查一次）"""
        while True:
            try:
                await asyncio.sleep(3600)  # 每小时检查一次
                await self._check_groups_alive()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"🐦 定期检查出错: {e}")
                
    async def _check_groups_alive(self):
        """检查群是否还活着"""
        try:
            result = await self.bot.ws_client.get_group_list()
            if result.get("status") != "ok":
                return
                
            current_groups = {g.get("group_id"): g.get("group_name") for g in result.get("data", [])}
            current_ids = set(current_groups.keys())
            
            # 检查消失的群
            dead_groups = set(self._known_groups.keys()) - current_ids
            
            for group_id in dead_groups:
                if group_id in self._dead_groups:
                    continue  # 已告警过
                    
                group_name = self._known_groups.get(group_id, f"群{group_id}")
                await self._send_death_alert(group_id, group_name, "群消失")
                self._dead_groups.add(group_id)
                
            # 更新已知群列表
            self._known_groups = current_groups
            
        except Exception as e:
            logger.error(f"🐦 检查群状态失败: {e}")
            
    async def handle_event(self, event_type: str, event):
        """处理事件"""
        if event_type == "group_decrease":
            await self._handle_group_decrease(event)
            
    async def _handle_group_decrease(self, event):
        """处理群成员减少事件"""
        # 获取子类型
        sub_type = event.extra.get("sub_type", "")
        
        # 检查是否是机器人自己被踢
        # 方法1: 检查 sub_type
        # 方法2: 比较 user_id 和 self_id（从原始数据获取）
        user_id = event.sender_id
        raw_self_id = event.raw_data.get("self_id")
        
        is_kick_me = sub_type == "kick_me"
        is_self_leave = (user_id == self._self_id) or (raw_self_id and user_id == raw_self_id)
        
        if is_kick_me or is_self_leave:
            group_id = event.group_id
            group_name = self._known_groups.get(group_id, f"群{group_id}")
            
            reason = "被踢出" if is_kick_me else "退出群"
            await self._send_death_alert(group_id, group_name, reason)
            
            # 标记为已死亡
            self._dead_groups.add(group_id)
            # 从已知群中移除
            self._known_groups.pop(group_id, None)
        else:
            # 普通成员退出
            logger.debug(f"🐦 群成员退出: {user_id} 退出群 {event.group_id}")
                
    async def _send_death_alert(self, group_id: int, group_name: str, reason: str = ""):
        """发送死亡告警"""
        # 获取告警目标群
        alert_groups = self.get_config("alert_groups", [])
        if not alert_groups:
            logger.warning("🐦 未配置告警目标群，跳过告警")
            return
            
        # 格式化时间（不使用 %-m，改用兼容写法）
        now = datetime.now()
        time_str = f"{now.year}年{now.month}月{now.day}日{now.hour}时{now.minute}分{now.second}秒"
        
        # 生成告警消息
        alert_msg = self.ALERT_TEMPLATE.format(
            group_name=group_name,
            time=time_str
        )
        
        # 记录日志
        logger.warning(f"🐦 检测到群死亡: {group_name} ({group_id}) - {reason}")
        
        # 发送告警
        for target_group_id in alert_groups:
            try:
                # 转换 @全体成员
                msg = alert_msg.replace("@全体成员", "[CQ:at,qq=all]")
                await self.bot.ws_client.send_group_message(target_group_id, msg)
                logger.info(f"🐦 已发送告警到群 {target_group_id}")
            except Exception as e:
                logger.error(f"🐦 发送告警到群 {target_group_id} 失败: {e}")
