"""
Plugins module

借鉴MaiBot设计的插件系统，支持：
- 命令注册装饰器
- 配置注入
- 依赖声明
- Hook钩子机制
"""
from plugins.base import BasePlugin, CommandInfo, HookInfo
from plugins.loader import PluginLoader, CommandRouter

__all__ = ["BasePlugin", "CommandInfo", "HookInfo", "PluginLoader", "CommandRouter"]
