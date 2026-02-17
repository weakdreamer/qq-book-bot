"""
插件加载器

借鉴MaiBot设计，支持：
- 命令自动注册
- 依赖检查
- 配置注入
- Hook注册
"""
import importlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Type, TYPE_CHECKING

from loguru import logger

from plugins.base import BasePlugin

if TYPE_CHECKING:
    from adapter.main import QQBookBot
    from adapter.event_dispatcher import EventDispatcher


class CommandRouter:
    """命令路由器"""
    
    def __init__(self, command_prefix: str = ""):
        self.command_prefix = command_prefix
        self._commands: Dict[str, tuple] = {}  # {命令名: (插件名, handler)}
        
    def register(self, plugin_name: str, commands: Dict):
        """注册插件命令"""
        for cmd_name, cmd_info in commands.items():
            key = f"{self.command_prefix}{cmd_name}" if self.command_prefix else cmd_name
            self._commands[key] = (plugin_name, cmd_info)
            logger.debug(f"注册命令: {key} -> [{plugin_name}]")
            
    def unregister(self, plugin_name: str):
        """注销插件命令"""
        self._commands = {
            k: v for k, v in self._commands.items() 
            if v[0] != plugin_name
        }
        
    def match(self, message: str) -> Optional[tuple]:
        """
        匹配命令
        
        Returns:
            (cmd_name, plugin_name, cmd_info, args) or None
        """
        message = message.strip()
        for cmd_name, (plugin_name, cmd_info) in self._commands.items():
            if message.startswith(cmd_name):
                args = message[len(cmd_name):].strip()
                return (cmd_name, plugin_name, cmd_info, args)
        return None
    
    def list_commands(self) -> Dict[str, tuple]:
        """列出所有命令"""
        return self._commands.copy()


class PluginLoader:
    """插件加载器"""
    
    def __init__(
        self,
        plugin_dir: Path,
        event_dispatcher: "EventDispatcher",
        bot: "QQBookBot",
        command_prefix: str = ""
    ):
        self.plugin_dir = plugin_dir
        self.event_dispatcher = event_dispatcher
        self.bot = bot
        self.plugins: Dict[str, BasePlugin] = {}
        self.command_router = CommandRouter(command_prefix)
        self._plugin_configs: Dict[str, Dict] = {}  # 插件配置
        
    def set_plugin_config(self, plugin_name: str, config: Dict[str, Any]):
        """设置插件配置"""
        self._plugin_configs[plugin_name] = config
        
    async def load_all(self, enabled: List[str]):
        """
        加载所有启用的插件
        
        Args:
            enabled: 启用的插件名列表
        """
        # 依赖排序
        sorted_plugins = self._resolve_dependencies(enabled)
        
        for plugin_name in sorted_plugins:
            try:
                await self.load(plugin_name)
            except Exception as e:
                logger.error(f"加载插件 {plugin_name} 失败: {e}")
                
        logger.info(f"已加载 {len(self.plugins)} 个插件")
        
    def _resolve_dependencies(self, plugin_names: List[str]) -> List[str]:
        """
        解析依赖关系，返回加载顺序
        
        简单拓扑排序实现
        """
        # 获取所有插件的依赖信息
        deps_map = {}
        for name in plugin_names:
            try:
                module_path = f"plugins.{name}.plugin"
                module = importlib.import_module(module_path)
                for attr_name in dir(module):
                    attr = getattr(module, attr_name)
                    if isinstance(attr, type) and issubclass(attr, BasePlugin) and attr is not BasePlugin:
                        deps_map[name] = getattr(attr, 'dependencies', [])
                        break
            except ImportError:
                deps_map[name] = []
        
        # 拓扑排序
        result = []
        visited = set()
        
        def visit(name: str, path: List[str]):
            if name in path:
                logger.warning(f"检测到循环依赖: {' -> '.join(path + [name])}")
                return
            if name in visited:
                return
                
            for dep in deps_map.get(name, []):
                if dep in plugin_names:
                    visit(dep, path + [name])
                    
            visited.add(name)
            result.append(name)
            
        for name in plugin_names:
            visit(name, [])
            
        return result
            
    async def load(self, plugin_name: str) -> bool:
        """
        加载单个插件
        
        Args:
            plugin_name: 插件名
            
        Returns:
            是否加载成功
        """
        if plugin_name in self.plugins:
            logger.warning(f"插件 {plugin_name} 已加载")
            return False
            
        try:
            # 动态导入插件模块
            module_path = f"plugins.{plugin_name}.plugin"
            module = importlib.import_module(module_path)
            
            # 查找插件类
            plugin_class = self._find_plugin_class(module)
            
            if not plugin_class:
                logger.error(f"插件 {plugin_name} 未找到插件类")
                return False
                
            # 检查依赖
            dependencies = getattr(plugin_class, 'dependencies', [])
            missing_deps = [d for d in dependencies if d not in self.plugins]
            if missing_deps:
                logger.error(f"插件 {plugin_name} 缺少依赖: {missing_deps}")
                return False
                
            # 实例化插件
            plugin = plugin_class()
            
            # 注入配置
            if plugin_name in self._plugin_configs:
                plugin.config = self._plugin_configs[plugin_name]
                
            # 加载插件
            await plugin.on_load(self.bot)
            
            # 注册事件监听（主事件处理器）
            self.event_dispatcher.register(
                "*",  # 监听所有事件
                plugin.handle_event,
                plugin.priority,
                plugin_name
            )
            
            # 注册特定事件的Hook
            for event_type, hooks in plugin.get_hooks().items():
                for hook_info in hooks:
                    self.event_dispatcher.register(
                        event_type,
                        hook_info.handler,
                        hook_info.priority,
                        plugin_name
                    )
            
            # 注册命令
            commands = plugin.get_commands()
            if commands:
                self.command_router.register(plugin_name, commands)
            
            self.plugins[plugin_name] = plugin
            logger.info(f"✅ 加载插件: {plugin_name} v{plugin.version} (命令: {len(commands)})")
            return True
            
        except ImportError as e:
            logger.error(f"导入插件 {plugin_name} 失败: {e}")
            return False
        except Exception as e:
            logger.error(f"加载插件 {plugin_name} 失败: {e}", exc_info=True)
            return False
            
    def _find_plugin_class(self, module) -> Type[BasePlugin] | None:
        """在模块中查找插件类"""
        for attr_name in dir(module):
            attr = getattr(module, attr_name)
            if (
                isinstance(attr, type) 
                and issubclass(attr, BasePlugin) 
                and attr is not BasePlugin
            ):
                return attr
        return None
        
    async def unload_all(self):
        """卸载所有插件"""
        for plugin_name in list(self.plugins.keys()):
            await self.unload(plugin_name)
            
    async def unload(self, plugin_name: str) -> bool:
        """
        卸载单个插件
        
        Args:
            plugin_name: 插件名
            
        Returns:
            是否卸载成功
        """
        if plugin_name not in self.plugins:
            logger.warning(f"插件 {plugin_name} 未加载")
            return False
            
        try:
            plugin = self.plugins[plugin_name]
            
            # 注销事件监听
            self.event_dispatcher.unregister("*", plugin.handle_event)
            
            # 注销命令
            self.command_router.unregister(plugin_name)
            
            # 调用卸载回调
            await plugin.on_unload()
            
            del self.plugins[plugin_name]
            logger.info(f"卸载插件: {plugin_name}")
            return True
            
        except Exception as e:
            logger.error(f"卸载插件 {plugin_name} 失败: {e}")
            return False
            
    def get_plugin(self, plugin_name: str) -> BasePlugin | None:
        """获取插件实例"""
        return self.plugins.get(plugin_name)
        
    def list_plugins(self) -> List[str]:
        """列出已加载的插件"""
        return list(self.plugins.keys())
    
    def get_command_router(self) -> CommandRouter:
        """获取命令路由器"""
        return self.command_router
