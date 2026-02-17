"""
QQ Book Bot 主入口
"""
import asyncio
import signal
import sys
from pathlib import Path

from loguru import logger

from adapter.config import Config, load_config
from adapter.ws_client import NapcatWSClient
from adapter.message_handler import MessageHandler
from adapter.event_dispatcher import EventDispatcher
from storage.database import Database
from plugins.loader import PluginLoader
from utils.maintenance import MaintenanceManager
from utils.logger import setup_logger
from utils.alert import init_alert_manager


class QQBookBot:
    """主控制器"""
    
    def __init__(self, config_path: str = "config/config.toml"):
        self.config = load_config(config_path)
        self.db: Database | None = None
        self.ws_client: NapcatWSClient | None = None
        self.message_handler: MessageHandler | None = None
        self.event_dispatcher: EventDispatcher | None = None
        self.plugin_loader: PluginLoader | None = None
        self.maintenance: MaintenanceManager | None = None
        self._running = False
        self._shutdown_event = asyncio.Event()  # 关闭事件
        
    async def initialize(self):
        """初始化所有组件"""
        logger.info("正在初始化 QQ Book Bot...")
        
        # 1. 初始化数据库
        self.db = Database(self.config.storage.db_path)
        await self.db.initialize()
        logger.info("数据库初始化完成")
        
        # 2. 初始化事件分发器
        self.event_dispatcher = EventDispatcher()
        
        # 3. 初始化消息处理器
        self.message_handler = MessageHandler(
            event_dispatcher=self.event_dispatcher
        )
        
        # 4. 加载插件
        self.plugin_loader = PluginLoader(
            plugin_dir=Path("plugins"),
            event_dispatcher=self.event_dispatcher,
            bot=self,
            command_prefix=""  # 无命令前缀，由插件自行处理
        )
        
        # 注入插件配置
        self._inject_plugin_configs()
        
        await self.plugin_loader.load_all(self.config.plugins.enabled)
        logger.info(f"已加载 {len(self.plugin_loader.plugins)} 个插件")
        
        # 5. 初始化WebSocket客户端
        self.ws_client = NapcatWSClient(
            host=self.config.napcat.host,
            port=self.config.napcat.port,
            token=self.config.napcat.token,
            message_handler=self.message_handler
        )
        
        # 6. 初始化维护任务管理器
        self.maintenance = MaintenanceManager(
            db=self.db,
            retention_days=7  # 日志保留7天
        )
        
        # 7. 初始化告警管理器
        if self.config.alert.enabled:
            init_alert_manager(
                resend_api_key=self.config.alert.resend_api_key,
                from_email=self.config.alert.from_email,
                to_email=self.config.alert.to_email,
                cooldown_hours=self.config.alert.cooldown_hours
            )
            logger.info(f"告警管理器已初始化 (冷却: {self.config.alert.cooldown_hours}小时)")
        
        logger.info("初始化完成")
        
    def _inject_plugin_configs(self):
        """注入插件配置（从主配置文件）"""
        # 从配置中提取各插件的专属配置
        plugin_config = getattr(self.config, 'plugin_config', {})
        for plugin_name, config in plugin_config.items():
            self.plugin_loader.set_plugin_config(plugin_name, config)
        
    async def run(self):
        """运行主循环"""
        self._running = True
        logger.info("QQ Book Bot 启动")
        
        # 启动维护任务
        if self.maintenance:
            await self.maintenance.start()
        
        # 启动WebSocket连接（会在 disconnect 后返回）
        await self.ws_client.connect()
        
        # 等待关闭事件
        await self._shutdown_event.wait()
        
    async def shutdown(self):
        """优雅关闭"""
        if not self._running:
            return  # 防止重复关闭
            
        logger.info("正在关闭...")
        self._running = False
        
        # 停止维护任务
        if self.maintenance:
            await self.maintenance.stop()
        
        # 关闭WebSocket（会跳出 connect 循环）
        if self.ws_client:
            await self.ws_client.disconnect()
            
        # 卸载插件
        if self.plugin_loader:
            await self.plugin_loader.unload_all()
            
        # 关闭数据库
        if self.db:
            await self.db.close()
            
        # 设置关闭事件，让主循环退出
        self._shutdown_event.set()
        logger.info("关闭完成")


async def main():
    """主函数"""
    # 配置日志（使用统一的日志配置）
    setup_logger(log_dir="logs", level="INFO")
    
    bot = QQBookBot()
    
    # 信号处理
    loop = asyncio.get_event_loop()
    
    def signal_handler():
        logger.info("收到关闭信号")
        asyncio.create_task(bot.shutdown())
        
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, signal_handler)
    
    try:
        await bot.initialize()
        await bot.run()
    except Exception as e:
        logger.exception(f"运行错误: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
