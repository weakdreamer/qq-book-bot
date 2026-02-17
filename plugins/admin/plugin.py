"""
管理命令插件

所有命令仅限管理员使用（admin_qq 配置的用户）

命令列表：
- !help - 查看帮助
- !status - 查看机器人状态
- !plugins - 查看已加载插件
- !addbook <book_id> <book_name> <group_id> - 添加监控书籍
- !listbook - 列出监控书籍
- !delbook <book_id> - 删除监控书籍
- !broadcast <消息> - 广播消息到配置的群（支持 [atall] 艾特全体）
"""
import time
from typing import List

from loguru import logger

from plugins.base import BasePlugin, CommandInfo


class AdminPlugin(BasePlugin):
    """管理命令插件 - 所有命令仅限管理员"""
    
    name = "admin"
    version = "1.0.0"
    priority = 5  # 最高优先级
    description = "管理命令插件（仅管理员）"
    
    def __init__(self):
        super().__init__()
        self._start_time: float = 0
    
    async def on_load(self, bot):
        """加载时注册命令"""
        await super().on_load(bot)
        self._start_time = time.time()
        self._register_commands()
        logger.info("🔧 管理命令插件已加载")
        
    def _register_commands(self):
        """注册命令"""
        commands = {
            "help": CommandInfo(
                name="help",
                handler=self._cmd_help,
                description="查看帮助信息",
                usage="!help [命令名]",
                aliases=["帮助", "?"]
            ),
            "status": CommandInfo(
                name="status",
                handler=self._cmd_status,
                description="查看机器人状态",
                usage="!status",
                aliases=["状态"]
            ),
            "plugins": CommandInfo(
                name="plugins",
                handler=self._cmd_plugins,
                description="查看已加载插件",
                usage="!plugins",
                aliases=["插件"]
            ),
            "addbook": CommandInfo(
                name="addbook",
                handler=self._cmd_addbook,
                description="添加监控书籍",
                usage="!addbook <book_id> <book_name> <group_id>"
            ),
            "listbook": CommandInfo(
                name="listbook",
                handler=self._cmd_listbook,
                description="列出监控书籍",
                usage="!listbook",
                aliases=["书籍", "books"]
            ),
            "delbook": CommandInfo(
                name="delbook",
                handler=self._cmd_delbook,
                description="删除监控书籍",
                usage="!delbook <book_id>"
            ),
            "推送消息": CommandInfo(
                name="推送消息",
                handler=self._cmd_broadcast,
                description="广播消息到配置群（@全体成员 艾特全体）",
                usage="!推送消息 <消息内容>",
                aliases=["broadcast", "广播", "推送"]
            ),
        }
        
        self._commands = commands
        
    async def handle_event(self, event_type: str, event):
        """处理事件 - 匹配并执行命令"""
        if event_type != "group_message":
            return
            
        message = event.message.strip()
        
        # 命令前缀（支持英文!和中文！）
        if not message.startswith("!") and not message.startswith("！"):
            return
            
        # 移除前缀
        message = message[1:].strip()
        
        # 匹配命令
        for cmd_name, cmd_info in self._commands.items():
            if message.startswith(cmd_name):
                args = message[len(cmd_name):].strip()
                
                # 权限检查 - 所有命令都需要管理员权限
                if not self._is_admin(event.sender_id):
                    logger.warning(f"🔧 非管理员尝试使用命令: {event.sender_id}")
                    return
                
                # 执行命令
                try:
                    await cmd_info.handler(event, args)
                except Exception as e:
                    logger.error(f"🔧 命令执行错误 {cmd_name}: {e}")
                    await self.send_group_message(
                        event.group_id,
                        f"❌ 命令执行失败: {e}"
                    )
                return
                
    def _is_admin(self, user_id: int) -> bool:
        """检查是否是管理员"""
        admin_list = self.bot.config.bot.admin_qq
        return user_id in admin_list if admin_list else False
    
    # ==================== 命令处理函数 ====================
    
    async def _cmd_help(self, event, args: str):
        """帮助命令"""
        if args:
            cmd_info = self._commands.get(args)
            if cmd_info:
                help_text = f"📖 {cmd_info.name}\n"
                help_text += f"描述: {cmd_info.description}\n"
                help_text += f"用法: {cmd_info.usage}"
                if cmd_info.aliases:
                    help_text += f"\n别名: {', '.join(cmd_info.aliases)}"
                await self.send_group_message(event.group_id, help_text)
            else:
                await self.send_group_message(event.group_id, f"❌ 未找到命令: {args}")
        else:
            help_text = "📖 管理命令列表:\n"
            for cmd_name, cmd_info in self._commands.items():
                help_text += f"  !{cmd_name} - {cmd_info.description}\n"
            help_text += "\n💡 输入 !help <命令名> 查看详细用法"
            help_text += "\n⚠️ 所有命令仅限管理员使用"
            await self.send_group_message(event.group_id, help_text)
            
    async def _cmd_status(self, event, args: str):
        """状态命令"""
        ws_connected = self.bot.ws_client and self.bot.ws_client.is_connected
        db_available = self.bot.db is not None
        
        status_text = "📊 机器人状态:\n"
        status_text += f"  WebSocket: {'✅ 已连接' if ws_connected else '❌ 未连接'}\n"
        status_text += f"  数据库: {'✅ 可用' if db_available else '❌ 不可用'}\n"
        status_text += f"  已加载插件: {len(self.bot.plugin_loader.plugins)} 个\n"
        status_text += f"  运行时间: {self._get_uptime()}"
        
        await self.send_group_message(event.group_id, status_text)
        
    async def _cmd_plugins(self, event, args: str):
        """插件列表命令"""
        plugins = self.bot.plugin_loader.list_plugins()
        
        text = "📦 已加载插件:\n"
        for name in plugins:
            plugin = self.bot.plugin_loader.get_plugin(name)
            if plugin:
                text += f"  ✅ {name} v{plugin.version}\n"
        
        await self.send_group_message(event.group_id, text)
        
    async def _cmd_addbook(self, event, args: str):
        """添加书籍命令"""
        parts = args.split(maxsplit=2)
        if len(parts) < 3:
            await self.send_group_message(
                event.group_id,
                "❌ 用法: !addbook <book_id> <book_name> <group_id>"
            )
            return
            
        book_id, book_name, group_id_str = parts
        
        try:
            group_id = int(group_id_str)
        except ValueError:
            await self.send_group_message(event.group_id, "❌ 群号格式错误")
            return
            
        qidian = self.bot.plugin_loader.get_plugin("qidian_watcher")
        if not qidian:
            await self.send_group_message(event.group_id, "❌ 起点插件未加载")
            return
            
        success = await qidian.add_book(book_id, book_name, group_id)
        
        if success:
            await self.send_group_message(
                event.group_id,
                f"✅ 已添加监控: {book_name} (ID: {book_id})"
            )
        else:
            await self.send_group_message(
                event.group_id,
                "❌ 添加失败，请检查书籍ID是否正确"
            )
            
    async def _cmd_listbook(self, event, args: str):
        """列出书籍命令"""
        qidian = self.bot.plugin_loader.get_plugin("qidian_watcher")
        if not qidian:
            await self.send_group_message(event.group_id, "❌ 起点插件未加载")
            return
            
        books = await qidian.list_books()
        
        if not books:
            await self.send_group_message(event.group_id, "📚 暂无监控书籍")
            return
            
        text = "📚 监控书籍列表:\n"
        for book in books[:10]:
            status = "✅" if book.get("enabled") else "⏸️"
            text += f"  {status} {book['book_name']} (ID: {book['book_id']})\n"
            text += f"      最新: {book.get('last_chapter', '未知')}\n"
            
        if len(books) > 10:
            text += f"\n... 共 {len(books)} 本书籍"
            
        await self.send_group_message(event.group_id, text)
        
    async def _cmd_delbook(self, event, args: str):
        """删除书籍命令"""
        book_id = args.strip()
        
        if not book_id:
            await self.send_group_message(
                event.group_id,
                "❌ 用法: !delbook <book_id>"
            )
            return
            
        qidian = self.bot.plugin_loader.get_plugin("qidian_watcher")
        if not qidian:
            await self.send_group_message(event.group_id, "❌ 起点插件未加载")
            return
            
        success = await qidian.remove_book(book_id)
        
        if success:
            await self.send_group_message(
                event.group_id,
                f"✅ 已移除监控: {book_id}"
            )
        else:
            await self.send_group_message(
                event.group_id,
                "❌ 移除失败，书籍不存在"
            )
    
    async def _cmd_broadcast(self, event, args: str):
        """广播消息命令"""
        if not args:
            await self.send_group_message(
                event.group_id,
                "❌ 用法: !推送消息 <消息内容>\n💡 使用 @全体成员 艾特全体"
            )
            return
        
        # 获取广播目标群
        broadcast_groups = self.get_config("broadcast_groups", [])
        if not broadcast_groups:
            await self.send_group_message(event.group_id, "❌ 未配置广播目标群")
            return
        
        # 处理消息（替换 @全体成员 为艾特全体）
        message = args.replace("@全体成员", "[CQ:at,qq=all]")
        
        # 广播到所有目标群
        success_count = 0
        for group_id in broadcast_groups:
            try:
                await self.send_group_message(group_id, message)
                success_count += 1
                logger.info(f"🔧 推送消息到群 {group_id}")
            except Exception as e:
                logger.error(f"🔧 推送到群 {group_id} 失败: {e}")
        
        await self.send_group_message(
            event.group_id,
            f"✅ 推送完成: {success_count}/{len(broadcast_groups)} 个群"
        )
            
    # ==================== 辅助方法 ====================
    
    def _get_uptime(self) -> str:
        """获取运行时间"""
        if not self._start_time:
            return "未知"
        
        elapsed = time.time() - self._start_time
        
        if elapsed < 60:
            return f"{int(elapsed)}秒"
        elif elapsed < 3600:
            return f"{int(elapsed / 60)}分钟"
        elif elapsed < 86400:
            hours = int(elapsed / 3600)
            minutes = int((elapsed % 3600) / 60)
            return f"{hours}小时{minutes}分钟"
        else:
            days = int(elapsed / 86400)
            hours = int((elapsed % 86400) / 3600)
            return f"{days}天{hours}小时"
