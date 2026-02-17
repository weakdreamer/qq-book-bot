"""
消息处理器
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from loguru import logger

from adapter.event_dispatcher import EventDispatcher


@dataclass
class Event:
    """事件基类
    
    字段说明（参考MaiBot设计）：
    - user_nickname: QQ昵称
    - user_cardname: 群名片（可能为空或与nickname相同）
    """
    event_type: str
    timestamp: datetime
    raw_data: dict
    
    # 群消息相关
    group_id: int = 0
    group_name: str = ""
    sender_id: int = 0
    user_nickname: str = ""  # QQ昵称
    user_cardname: str = ""  # 群名片
    message: str = ""
    message_id: int = 0
    message_type: str = "text"
    
    # 额外数据
    extra: dict = field(default_factory=dict)
    
    # 兼容旧代码的属性别名
    @property
    def sender_name(self) -> str:
        """兼容旧代码：返回QQ昵称"""
        return self.user_nickname
    
    @property
    def sender_card(self) -> str:
        """兼容旧代码：返回群名片"""
        return self.user_cardname


class MessageHandler:
    """消息处理器"""
    
    def __init__(self, event_dispatcher: EventDispatcher):
        self.event_dispatcher = event_dispatcher
        
    async def __call__(self, raw_data: dict):
        """处理原始消息"""
        post_type = raw_data.get("post_type")
        
        if post_type == "message":
            await self._handle_message(raw_data)
        elif post_type == "notice":
            await self._handle_notice(raw_data)
        elif post_type == "request":
            await self._handle_request(raw_data)
            
    async def _handle_message(self, raw_data: dict):
        """处理消息事件"""
        message_type = raw_data.get("message_type")
        
        if message_type == "group":
            event = self._parse_group_message(raw_data)
            await self.event_dispatcher.dispatch("group_message", event)
        elif message_type == "private":
            event = self._parse_private_message(raw_data)
            await self.event_dispatcher.dispatch("private_message", event)
        else:
            logger.debug(f"未知消息类型: {message_type}")
            
    async def _handle_notice(self, raw_data: dict):
        """处理通知事件"""
        notice_type = raw_data.get("notice_type")
        
        if notice_type == "group_increase":
            # 入群通知
            event = Event(
                event_type="group_increase",
                timestamp=datetime.now(),
                raw_data=raw_data,
                group_id=raw_data.get("group_id", 0),
                sender_id=raw_data.get("user_id", 0),
                extra={
                    "operator_id": raw_data.get("operator_id", 0),
                    "sub_type": raw_data.get("sub_type", "")
                }
            )
            await self.event_dispatcher.dispatch("group_increase", event)
            
        elif notice_type == "group_decrease":
            # 退群通知
            event = Event(
                event_type="group_decrease",
                timestamp=datetime.now(),
                raw_data=raw_data,
                group_id=raw_data.get("group_id", 0),
                sender_id=raw_data.get("user_id", 0),
                extra={
                    "operator_id": raw_data.get("operator_id", 0),
                    "sub_type": raw_data.get("sub_type", "")
                }
            )
            await self.event_dispatcher.dispatch("group_decrease", event)
            
        elif notice_type == "group_admin":
            # 管理员变动
            event = Event(
                event_type="group_admin",
                timestamp=datetime.now(),
                raw_data=raw_data,
                group_id=raw_data.get("group_id", 0),
                sender_id=raw_data.get("user_id", 0),
                extra={
                    "sub_type": raw_data.get("sub_type", "")
                }
            )
            await self.event_dispatcher.dispatch("group_admin", event)
            
        else:
            logger.debug(f"未知通知类型: {notice_type}")
            
    async def _handle_request(self, raw_data: dict):
        """处理请求事件"""
        request_type = raw_data.get("request_type")
        
        if request_type == "friend":
            event = Event(
                event_type="friend_request",
                timestamp=datetime.now(),
                raw_data=raw_data,
                sender_id=raw_data.get("user_id", 0),
                extra={
                    "comment": raw_data.get("comment", ""),
                    "flag": raw_data.get("flag", "")
                }
            )
            await self.event_dispatcher.dispatch("friend_request", event)
            
        elif request_type == "group":
            event = Event(
                event_type="group_request",
                timestamp=datetime.now(),
                raw_data=raw_data,
                group_id=raw_data.get("group_id", 0),
                sender_id=raw_data.get("user_id", 0),
                extra={
                    "sub_type": raw_data.get("sub_type", ""),
                    "comment": raw_data.get("comment", ""),
                    "flag": raw_data.get("flag", "")
                }
            )
            await self.event_dispatcher.dispatch("group_request", event)
            
    def _parse_group_message(self, raw_data: dict) -> Event:
        """解析群消息"""
        sender = raw_data.get("sender", {})
        
        return Event(
            event_type="group_message",
            timestamp=datetime.now(),
            raw_data=raw_data,
            group_id=raw_data.get("group_id", 0),
            group_name=raw_data.get("group_name", ""),
            sender_id=raw_data.get("user_id", 0),
            user_nickname=sender.get("nickname", ""),
            user_cardname=sender.get("card", "") or sender.get("nickname", ""),
            message=self._extract_text(raw_data.get("message", [])),
            message_id=raw_data.get("message_id", 0),
            message_type=raw_data.get("sub_type", "text"),
            extra={
                "anonymous": raw_data.get("anonymous"),
                "font": raw_data.get("font"),
                "raw_message": raw_data.get("raw_message", "")
            }
        )
        
    def _parse_private_message(self, raw_data: dict) -> Event:
        """解析私聊消息"""
        sender = raw_data.get("sender", {})
        
        return Event(
            event_type="private_message",
            timestamp=datetime.now(),
            raw_data=raw_data,
            sender_id=raw_data.get("user_id", 0),
            user_nickname=sender.get("nickname", ""),
            user_cardname=sender.get("nickname", ""),  # 私聊无群名片
            message=self._extract_text(raw_data.get("message", [])),
            message_id=raw_data.get("message_id", 0),
            message_type=raw_data.get("sub_type", "friend"),
            extra={
                "raw_message": raw_data.get("raw_message", "")
            }
        )
        
    def _extract_text(self, message: Any) -> str:
        """提取文本内容"""
        if isinstance(message, str):
            return message
            
        if not isinstance(message, list):
            return str(message)
            
        texts = []
        for seg in message:
            seg_type = seg.get("type", "")
            if seg_type == "text":
                texts.append(seg.get("data", {}).get("text", ""))
            elif seg_type == "at":
                qq = seg.get("data", {}).get("qq", "")
                texts.append(f"@{qq}")
            elif seg_type == "image":
                texts.append("[图片]")
            elif seg_type == "face":
                texts.append("[表情]")
            elif seg_type == "record":
                texts.append("[语音]")
            elif seg_type == "video":
                texts.append("[视频]")
            elif seg_type == "file":
                texts.append("[文件]")
                
        return "".join(texts)
