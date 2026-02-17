"""
事件分发器
"""
import asyncio
from typing import Callable, Dict, List, Any
from dataclasses import dataclass

from loguru import logger


@dataclass
class Listener:
    """事件监听器"""
    callback: Callable
    priority: int = 100
    plugin_name: str = ""


class EventDispatcher:
    """事件分发器"""
    
    def __init__(self):
        self._listeners: Dict[str, List[Listener]] = {}
        self._wildcard_listeners: List[Listener] = []
        
    def on(self, event_type: str = "*", priority: int = 100):
        """
        注册事件监听器装饰器
        
        Args:
            event_type: 事件类型，"*"表示监听所有事件
            priority: 优先级，数字越小越先执行
        """
        def decorator(func: Callable):
            self.register(event_type, func, priority)
            return func
        return decorator
        
    def register(
        self,
        event_type: str,
        callback: Callable,
        priority: int = 100,
        plugin_name: str = ""
    ):
        """
        注册事件监听器
        
        Args:
            event_type: 事件类型
            callback: 回调函数
            priority: 优先级
            plugin_name: 插件名称（用于调试）
        """
        listener = Listener(callback, priority, plugin_name)
        
        if event_type == "*":
            self._wildcard_listeners.append(listener)
            self._wildcard_listeners.sort(key=lambda x: x.priority)
        else:
            if event_type not in self._listeners:
                self._listeners[event_type] = []
            self._listeners[event_type].append(listener)
            self._listeners[event_type].sort(key=lambda x: x.priority)
            
        logger.debug(f"注册事件监听器: {event_type} -> {callback.__name__} (优先级: {priority})")
        
    def unregister(self, event_type: str, callback: Callable):
        """注销事件监听器"""
        if event_type == "*":
            self._wildcard_listeners = [
                l for l in self._wildcard_listeners 
                if l.callback != callback
            ]
        elif event_type in self._listeners:
            self._listeners[event_type] = [
                l for l in self._listeners[event_type]
                if l.callback != callback
            ]
        
    async def dispatch(self, event_type: str, event: Any):
        """
        分发事件
        
        Args:
            event_type: 事件类型
            event: 事件数据
        """
        # 先执行特定事件类型的监听器
        listeners = self._listeners.get(event_type, [])
        
        # 合并通配符监听器
        all_listeners = sorted(
            listeners + self._wildcard_listeners,
            key=lambda x: x.priority
        )
        
        for listener in all_listeners:
            try:
                result = listener.callback(event_type, event)
                if asyncio.iscoroutine(result):
                    await result
                    
            except Exception as e:
                plugin_info = f"[{listener.plugin_name}]" if listener.plugin_name else ""
                logger.error(
                    f"事件处理错误 {plugin_info} "
                    f"[{event_type}] {listener.callback.__name__}: {e}",
                    exc_info=True
                )
                # 继续执行其他监听器
                
    def get_listeners(self, event_type: str = None) -> List[Listener]:
        """获取监听器列表"""
        if event_type:
            return self._listeners.get(event_type, [])
        return [
            listener
            for listeners in self._listeners.values()
            for listener in listeners
        ]
