"""
插件基类

借鉴MaiBot设计，支持：
- 命令注册装饰器
- 配置注入
- 依赖声明
- Hook机制
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional

if TYPE_CHECKING:
    from adapter.main import QQBookBot


@dataclass
class CommandInfo:
    """命令信息"""
    name: str  # 命令名
    handler: Callable  # 处理函数
    description: str = ""  # 命令描述
    usage: str = ""  # 使用说明
    aliases: List[str] = field(default_factory=list)  # 别名
    admin_only: bool = False  # 是否仅管理员可用


@dataclass
class HookInfo:
    """钩子信息"""
    event_type: str  # 事件类型
    handler: Callable  # 处理函数
    priority: int = 100  # 优先级


class BasePlugin(ABC):
    """
    插件基类
    
    所有插件必须继承此类并实现 handle_event 方法
    
    属性:
        name: 插件名称（唯一标识）
        version: 版本号
        priority: 优先级（数字越小越先执行）
        description: 插件描述
        dependencies: 依赖的其他插件列表
        config: 插件配置（从主配置注入）
    """
    
    name: str = "base"
    version: str = "0.0.1"
    priority: int = 100
    description: str = ""
    dependencies: List[str] = []  # 依赖的其他插件
    
    def __init__(self):
        self.bot: "QQBookBot" = None
        self._enabled = True
        self._commands: Dict[str, CommandInfo] = {}
        self._hooks: Dict[str, List[HookInfo]] = {}
        self.config: Dict[str, Any] = {}  # 插件配置
        
    async def on_load(self, bot: "QQBookBot"):
        """
        加载时调用
        
        Args:
            bot: 机器人实例
        """
        self.bot = bot
        self._enabled = True
        # 自动注册命令和钩子
        self._auto_register()
        
    async def on_unload(self):
        """卸载时调用"""
        self._enabled = False
        self._commands.clear()
        self._hooks.clear()
        
    def enable(self):
        """启用插件"""
        self._enabled = True
        
    def disable(self):
        """禁用插件"""
        self._enabled = False
        
    @property
    def is_enabled(self) -> bool:
        """是否启用"""
        return self._enabled
    
    # ==================== 命令注册 ====================
    
    def command(
        self,
        name: str,
        description: str = "",
        usage: str = "",
        aliases: List[str] = None,
        admin_only: bool = False
    ):
        """
        命令注册装饰器
        
        用法:
            @plugin.command("hello", description="打招呼", aliases=["hi"])
            async def handle_hello(self, event, args):
                await self.send_message(event.group_id, "Hello!")
        """
        def decorator(func: Callable):
            cmd_info = CommandInfo(
                name=name,
                handler=func,
                description=description,
                usage=usage,
                aliases=aliases or [],
                admin_only=admin_only
            )
            self._commands[name] = cmd_info
            for alias in (aliases or []):
                self._commands[alias] = cmd_info
            return func
        return decorator
    
    def get_commands(self) -> Dict[str, CommandInfo]:
        """获取所有命令"""
        return self._commands.copy()
    
    # ==================== Hook注册 ====================
    
    def hook(self, event_type: str, priority: int = 100):
        """
        Hook注册装饰器，用于特定事件类型
        
        用法:
            @plugin.hook("group_message", priority=50)
            async def on_group_message(self, event_type, event):
                pass
        """
        def decorator(func: Callable):
            hook_info = HookInfo(event_type=event_type, handler=func, priority=priority)
            if event_type not in self._hooks:
                self._hooks[event_type] = []
            self._hooks[event_type].append(hook_info)
            return func
        return decorator
    
    def get_hooks(self) -> Dict[str, List[HookInfo]]:
        """获取所有钩子"""
        return {k: v.copy() for k, v in self._hooks.items()}
    
    # ==================== 自动注册 ====================
    
    def _auto_register(self):
        """自动扫描并注册命令和钩子"""
        for attr_name in dir(self):
            attr = getattr(self, attr_name)
            # 扫描已标记的命令（通过装饰器）
            if hasattr(attr, '_is_command'):
                cmd_name = getattr(attr, '_cmd_name')
                self._commands[cmd_name] = CommandInfo(
                    name=cmd_name,
                    handler=attr,
                    description=getattr(attr, '_cmd_desc', ''),
                    usage=getattr(attr, '_cmd_usage', ''),
                    aliases=getattr(attr, '_cmd_aliases', []),
                    admin_only=getattr(attr, '_cmd_admin', False)
                )
    
    # ==================== 辅助方法 ====================
    
    async def send_group_message(self, group_id: int, message: str):
        """发送群消息"""
        if self.bot and self.bot.ws_client:
            await self.bot.ws_client.send_group_message(group_id, message)
            
    async def send_private_message(self, user_id: int, message: str):
        """发送私聊消息"""
        if self.bot and self.bot.ws_client:
            await self.bot.ws_client.send_private_message(user_id, message)
    
    def get_config(self, key: str, default: Any = None) -> Any:
        """获取插件配置"""
        return self.config.get(key, default)
        
    @abstractmethod
    async def handle_event(self, event_type: str, event: Any):
        """
        处理事件（默认处理所有事件类型）
        
        子类可以：
        1. 重写此方法处理所有事件
        2. 使用 @hook 装饰器处理特定事件
        
        Args:
            event_type: 事件类型
            event: 事件数据
        """
        pass
        
    def __repr__(self) -> str:
        deps = f" deps={self.dependencies}" if self.dependencies else ""
        return f"<Plugin {self.name} v{self.version} priority={self.priority}{deps}>"
