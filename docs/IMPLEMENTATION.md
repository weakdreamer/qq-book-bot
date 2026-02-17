# QQ Book Bot 实现方案

> 版本：v0.1.0
> 日期：2026-02-15

## 1. 实现优先级

### Phase 1: 核心框架 (Week 1)

| 任务 | 预计工时 | 产出 |
|------|---------|------|
| 项目初始化 | 2h | 项目结构、依赖配置 |
| 配置系统 | 2h | config.py, config.toml |
| 日志系统 | 1h | logger.py |
| WebSocket客户端 | 4h | ws_client.py |
| 消息处理器 | 3h | message_handler.py |
| 插件框架 | 4h | plugin base, loader |
| 数据库层 | 3h | database.py, models.py |

**总计：19h**

### Phase 2: 核心插件 (Week 2)

| 任务 | 预计工时 | 产出 |
|------|---------|------|
| 聊天记录插件 | 4h | chat_recorder plugin |
| 起点更新插件 | 6h | qidian_watcher plugin |
| 迎新插件 | 2h | welcome plugin |
| Docker化 | 3h | Dockerfile, docker-compose |

**总计：15h**

### Phase 3: 增强功能 (Week 3+)

| 任务 | 预计工时 | 产出 |
|------|---------|------|
| 词云插件 | 4h | wordcloud plugin |
| 状态监控 | 3h | health monitor |
| 归档脚本 | 2h | archive_db.py |
| 告警通知 | 2h | alert module |

**总计：11h**

---

## 2. 核心代码实现

### 2.1 项目配置 (pyproject.toml)

```toml
[project]
name = "qq-book-bot"
version = "0.1.0"
description = "QQ书友群机器人"
requires-python = ">=3.11"
dependencies = [
    "websockets>=12.0",
    "aiohttp>=3.9.0",
    "aiosqlite>=0.19.0",
    "apscheduler>=3.10.0",
    "tomli>=2.0.0",
    "loguru>=0.7.0",
    "pydantic>=2.5.0",
    "beautifulsoup4>=4.12.0",
    "jieba>=0.42.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.4.0",
    "pytest-asyncio>=0.21.0",
    "ruff>=0.1.0",
]
```

### 2.2 主入口 (adapter/main.py)

```python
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


class QQBookBot:
    """主控制器"""
    
    def __init__(self, config_path: str = "config/config.toml"):
        self.config = load_config(config_path)
        self.db: Database | None = None
        self.ws_client: NapcatWSClient | None = None
        self.message_handler: MessageHandler | None = None
        self.event_dispatcher: EventDispatcher | None = None
        self.plugin_loader: PluginLoader | None = None
        self._running = False
        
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
            bot=self
        )
        await self.plugin_loader.load_all(self.config.plugins.enabled)
        logger.info(f"已加载 {len(self.plugin_loader.plugins)} 个插件")
        
        # 5. 初始化WebSocket客户端
        self.ws_client = NapcatWSClient(
            host=self.config.napcat.host,
            port=self.config.napcat.port,
            token=self.config.napcat.token,
            message_handler=self.message_handler
        )
        
        logger.info("初始化完成")
        
    async def run(self):
        """运行主循环"""
        self._running = True
        logger.info("QQ Book Bot 启动")
        
        # 启动WebSocket连接
        await self.ws_client.connect()
        
        # 主循环
        while self._running:
            await asyncio.sleep(1)
            
    async def shutdown(self):
        """优雅关闭"""
        logger.info("正在关闭...")
        self._running = False
        
        # 关闭WebSocket
        if self.ws_client:
            await self.ws_client.disconnect()
            
        # 卸载插件
        if self.plugin_loader:
            await self.plugin_loader.unload_all()
            
        # 关闭数据库
        if self.db:
            await self.db.close()
            
        logger.info("关闭完成")


async def main():
    """主函数"""
    # 配置日志
    logger.add(
        "logs/bot_{time:YYYY-MM-DD}.log",
        rotation="00:00",
        retention="30 days",
        level="INFO"
    )
    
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
```

### 2.3 WebSocket客户端 (adapter/ws_client.py)

```python
"""
Napcat WebSocket 客户端
"""
import asyncio
import json
from typing import Callable, Any

import websockets
from loguru import logger


class NapcatWSClient:
    """Napcat WebSocket客户端"""
    
    def __init__(
        self,
        host: str,
        port: int,
        token: str = "",
        message_handler: Callable = None
    ):
        self.host = host
        self.port = port
        self.token = token
        self.message_handler = message_handler
        self.ws = None
        self._connected = False
        self._reconnect_delay = 1
        self._max_reconnect_delay = 60
        
    @property
    def url(self) -> str:
        return f"ws://{self.host}:{self.port}"
        
    async def connect(self):
        """连接到Napcat"""
        while True:
            try:
                headers = {}
                if self.token:
                    headers["Authorization"] = f"Bearer {self.token}"
                    
                logger.info(f"正在连接 Napcat: {self.url}")
                self.ws = await websockets.connect(
                    self.url,
                    additional_headers=headers,
                    max_size=2**26  # 64MB
                )
                self._connected = True
                self._reconnect_delay = 1  # 重置重连延迟
                logger.success("Napcat 连接成功")
                
                # 开始接收消息
                await self._receive_loop()
                
            except Exception as e:
                logger.error(f"连接失败: {e}")
                self._connected = False
                
                # 指数退避重连
                logger.info(f"{self._reconnect_delay}秒后重连...")
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(
                    self._reconnect_delay * 2,
                    self._max_reconnect_delay
                )
                
    async def disconnect(self):
        """断开连接"""
        if self.ws:
            await self.ws.close()
            self._connected = False
            logger.info("已断开 Napcat 连接")
            
    async def _receive_loop(self):
        """接收消息循环"""
        try:
            async for raw_message in self.ws:
                try:
                    data = json.loads(raw_message)
                    await self._handle_message(data)
                except json.JSONDecodeError:
                    logger.warning(f"无效JSON: {raw_message[:100]}")
                except Exception as e:
                    logger.error(f"消息处理错误: {e}")
        except websockets.ConnectionClosed:
            logger.warning("Napcat 连接已关闭")
            self._connected = False
            
    async def _handle_message(self, data: dict):
        """处理收到的消息"""
        post_type = data.get("post_type")
        
        if post_type == "meta_event":
            # 心跳等元事件
            await self._handle_meta_event(data)
        elif post_type == "message":
            # 消息事件
            if self.message_handler:
                await self.message_handler(data)
        elif post_type == "notice":
            # 通知事件（入群、退群等）
            if self.message_handler:
                await self.message_handler(data)
                
    async def _handle_meta_event(self, data: dict):
        """处理元事件"""
        meta_event_type = data.get("meta_event_type")
        if meta_event_type == "heartbeat":
            logger.debug("收到心跳")
            
    async def send(self, action: str, params: dict = None) -> dict:
        """发送API请求"""
        if not self._connected or not self.ws:
            raise RuntimeError("未连接到 Napcat")
            
        payload = {"action": action}
        if params:
            payload["params"] = params
            
        await self.ws.send(json.dumps(payload))
        
        # 等待响应（简化版，实际需要匹配echo）
        response = await self.ws.recv()
        return json.loads(response)
        
    async def send_group_message(
        self,
        group_id: int,
        message: str,
        at_all: bool = False
    ) -> dict:
        """发送群消息"""
        if at_all:
            message = f"[CQ:at,qq=all] {message}"
            
        return await self.send("send_group_msg", {
            "group_id": group_id,
            "message": message
        })
```

### 2.4 消息处理器 (adapter/message_handler.py)

```python
"""
消息处理器
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from loguru import logger

from adapter.event_dispatcher import EventDispatcher


@dataclass
class Event:
    """事件基类
    
    字段说明（参考MaiBot设计）：
    - user_nickname: QQ昵称
    - user_cardname: 群名片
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
    message_type: str = "text"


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
            
    async def _handle_message(self, raw_data: dict):
        """处理消息事件"""
        message_type = raw_data.get("message_type")
        
        if message_type == "group":
            event = self._parse_group_message(raw_data)
            await self.event_dispatcher.dispatch("group_message", event)
        elif message_type == "private":
            event = self._parse_private_message(raw_data)
            await self.event_dispatcher.dispatch("private_message", event)
            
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
                sender_id=raw_data.get("user_id", 0)
            )
            await self.event_dispatcher.dispatch("group_increase", event)
        elif notice_type == "group_decrease":
            # 退群通知
            event = Event(
                event_type="group_decrease",
                timestamp=datetime.now(),
                raw_data=raw_data,
                group_id=raw_data.get("group_id", 0),
                sender_id=raw_data.get("user_id", 0)
            )
            await self.event_dispatcher.dispatch("group_decrease", event)
            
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
            message_type=raw_data.get("sub_type", "text")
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
            message=self._extract_text(raw_data.get("message", []))
        )
        
    def _extract_text(self, message: list) -> str:
        """提取文本内容"""
        if isinstance(message, str):
            return message
        texts = []
        for seg in message:
            if seg.get("type") == "text":
                texts.append(seg.get("data", {}).get("text", ""))
        return "".join(texts)
```

### 2.5 事件分发器 (adapter/event_dispatcher.py)

```python
"""
事件分发器
"""
import asyncio
from typing import Callable, Dict, List, Any
from dataclasses import dataclass, field

from loguru import logger


@dataclass
class Listener:
    """事件监听器"""
    callback: Callable
    priority: int = 100
    

class EventDispatcher:
    """事件分发器"""
    
    def __init__(self):
        self._listeners: Dict[str, List[Listener]] = {}
        
    def on(self, event_type: str, priority: int = 100):
        """注册事件监听器装饰器"""
        def decorator(func: Callable):
            self.register(event_type, func, priority)
            return func
        return decorator
        
    def register(self, event_type: str, callback: Callable, priority: int = 100):
        """注册事件监听器"""
        if event_type not in self._listeners:
            self._listeners[event_type] = []
        self._listeners[event_type].append(Listener(callback, priority))
        # 按优先级排序
        self._listeners[event_type].sort(key=lambda x: x.priority)
        logger.debug(f"注册事件监听器: {event_type} -> {callback.__name__}")
        
    async def dispatch(self, event_type: str, event: Any):
        """分发事件"""
        listeners = self._listeners.get(event_type, [])
        
        for listener in listeners:
            try:
                result = listener.callback(event)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as e:
                logger.error(
                    f"事件处理错误 [{event_type}] "
                    f"{listener.callback.__name__}: {e}"
                )
                # 继续执行其他监听器
```

### 2.6 插件基类与加载器 (plugins/base.py, plugins/loader.py)

```python
# plugins/base.py
"""
插件基类
"""
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from adapter.main import QQBookBot


class BasePlugin(ABC):
    """插件基类"""
    
    name: str = "base"
    version: str = "0.0.1"
    priority: int = 100  # 数字越小越先执行
    
    def __init__(self):
        self.bot: "QQBookBot" = None
        
    async def on_load(self, bot: "QQBookBot"):
        """加载时调用"""
        self.bot = bot
        
    async def on_unload(self):
        """卸载时调用"""
        pass
        
    @abstractmethod
    async def handle_event(self, event_type: str, event: any):
        """处理事件"""
        pass


# plugins/loader.py
"""
插件加载器
"""
import importlib
from pathlib import Path
from typing import Dict, List, Type

from loguru import logger

from plugins.base import BasePlugin


class PluginLoader:
    """插件加载器"""
    
    def __init__(self, plugin_dir: Path, event_dispatcher, bot):
        self.plugin_dir = plugin_dir
        self.event_dispatcher = event_dispatcher
        self.bot = bot
        self.plugins: Dict[str, BasePlugin] = {}
        
    async def load_all(self, enabled: List[str]):
        """加载所有启用的插件"""
        for plugin_name in enabled:
            await self.load(plugin_name)
            
    async def load(self, plugin_name: str):
        """加载单个插件"""
        try:
            # 动态导入插件模块
            module_path = f"plugins.{plugin_name}"
            module = importlib.import_module(module_path)
            
            # 查找插件类
            plugin_class = None
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if (
                    isinstance(attr, type) 
                    and issubclass(attr, BasePlugin) 
                    and attr is not BasePlugin
                ):
                    plugin_class = attr
                    break
                    
            if not plugin_class:
                logger.error(f"插件 {plugin_name} 未找到插件类")
                return
                
            # 实例化插件
            plugin = plugin_class()
            await plugin.on_load(self.bot)
            
            # 注册事件监听
            self.event_dispatcher.register(
                "*",  # 监听所有事件
                plugin.handle_event,
                plugin.priority
            )
            
            self.plugins[plugin_name] = plugin
            logger.info(f"加载插件: {plugin_name} v{plugin.version}")
            
        except Exception as e:
            logger.error(f"加载插件 {plugin_name} 失败: {e}")
            
    async def unload_all(self):
        """卸载所有插件"""
        for plugin_name in list(self.plugins.keys()):
            await self.unload(plugin_name)
            
    async def unload(self, plugin_name: str):
        """卸载单个插件"""
        if plugin_name in self.plugins:
            plugin = self.plugins[plugin_name]
            await plugin.on_unload()
            del self.plugins[plugin_name]
            logger.info(f"卸载插件: {plugin_name}")
```

---

## 3. 核心插件实现

### 3.1 聊天记录插件 (plugins/chat_recorder/plugin.py)

```python
"""
聊天记录存储插件
"""
from datetime import datetime

from loguru import logger

from plugins.base import BasePlugin


class ChatRecorderPlugin(BasePlugin):
    """聊天记录存储插件"""
    
    name = "chat_recorder"
    version = "0.1.0"
    priority = 10  # 高优先级，优先记录
    
    async def on_load(self, bot):
        await super().on_load(bot)
        logger.info("聊天记录插件已加载")
        
    async def handle_event(self, event_type: str, event):
        """处理消息事件"""
        if event_type == "group_message":
            await self._record_group_message(event)
            
    async def _record_group_message(self, event):
        """记录群消息"""
        import time
        try:
            await self.bot.db.execute("""
                INSERT INTO messages 
                (message_id, group_id, group_name, sender_id, user_nickname, user_cardname, 
                 content, message_type, raw_data, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                getattr(event, 'message_id', None),
                event.group_id,
                event.group_name,
                event.sender_id,
                event.user_nickname,
                event.user_cardname,
                event.message,
                event.message_type,
                json.dumps(event.raw_data, ensure_ascii=False),
                time.time()
            ))
            await self.bot.db.commit()
            logger.debug(f"记录消息: [{event.group_name}] {event.user_cardname or event.user_nickname}: {event.message[:50]}")
        except Exception as e:
            logger.error(f"记录消息失败: {e}")
```

### 3.2 起点更新插件 (plugins/qidian_watcher/plugin.py)

```python
"""
起点小说更新检测插件
"""
import asyncio
import re
from datetime import datetime

import aiohttp
from bs4 import BeautifulSoup
from loguru import logger

from plugins.base import BasePlugin


class QidianWatcherPlugin(BasePlugin):
    """起点小说更新检测插件"""
    
    name = "qidian_watcher"
    version = "0.1.0"
    priority = 30
    
    # 起点目录页URL模板
    CATALOG_URL = "https://www.qidian.com/book/{book_id}"
    
    async def on_load(self, bot):
        await super().on_load(bot)
        # 启动定时任务
        self._task = asyncio.create_task(self._watch_loop())
        logger.info("起点更新检测插件已加载")
        
    async def on_unload(self):
        if hasattr(self, '_task'):
            self._task.cancel()
            
    async def handle_event(self, event_type: str, event):
        """暂不处理消息事件"""
        pass
        
    async def _watch_loop(self):
        """定时检测循环"""
        while True:
            try:
                books = await self._get_watching_books()
                for book in books:
                    await self._check_book(book)
            except Exception as e:
                logger.error(f"起点检测错误: {e}")
                
            # 等待下次检测
            interval = self.bot.config.plugins.qidian_watcher.check_interval
            await asyncio.sleep(interval)
            
    async def _get_watching_books(self) -> list:
        """获取监控的书籍列表"""
        rows = await self.bot.db.fetch_all(
            "SELECT * FROM qidian_books WHERE enabled = 1"
        )
        return rows
        
    async def _check_book(self, book: dict):
        """检测单本书的更新"""
        try:
            html = await self._fetch_catalog(book['book_id'])
            latest = self._parse_latest_chapter(html)
            
            if latest and latest['title'] != book['last_chapter']:
                # 有更新
                logger.info(f"检测到更新: {book['book_name']} - {latest['title']}")
                
                # 推送到群
                await self._notify_update(book, latest)
                
                # 更新数据库
                await self.bot.db.execute("""
                    UPDATE qidian_books 
                    SET last_chapter = ?, last_chapter_url = ?, 
                        last_check = ?, last_update = ?
                    WHERE id = ?
                """, (
                    latest['title'],
                    latest['url'],
                    datetime.now(),
                    datetime.now(),
                    book['id']
                ))
            else:
                # 无更新，更新检测时间
                await self.bot.db.execute("""
                    UPDATE qidian_books SET last_check = ? WHERE id = ?
                """, (datetime.now(), book['id']))
                
        except Exception as e:
            logger.error(f"检测书籍 {book['book_name']} 失败: {e}")
            
    async def _fetch_catalog(self, book_id: str) -> str:
        """获取目录页HTML"""
        url = self.CATALOG_URL.format(book_id=book_id)
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers) as resp:
                return await resp.text()
                
    def _parse_latest_chapter(self, html: str) -> dict | None:
        """解析最新章节"""
        soup = BeautifulSoup(html, 'html.parser')
        
        # 查找最新章节（选择器需要根据实际页面调整）
        latest_elem = soup.select_one('.catalog-list li a')
        if latest_elem:
            return {
                'title': latest_elem.text.strip(),
                'url': latest_elem.get('href', '')
            }
        return None
        
    async def _notify_update(self, book: dict, chapter: dict):
        """通知更新（支持多群推送）"""
        message = (
            f"📚 【{book['book_name']}】更新啦！\n"
            f"📖 最新章节：{chapter['title']}\n"
            f"🔗 {chapter['url']}"
        )
        
        # 解析目标群列表（支持逗号分隔的多群）
        notify_groups = self._parse_notify_groups(book['notify_group'])
        
        # 多群逐一推送
        results = await self.bot.ws_client.broadcast_to_groups(
            group_ids=notify_groups,
            message=message,
            at_all=True
        )
        
        success_count = sum(1 for r in results.values() if r.get("status") == "success")
        logger.info(f"📚 推送完成: {book['book_name']} -> {success_count}/{len(notify_groups)}群")
        
    def _parse_notify_groups(self, notify_group) -> list:
        """解析通知群列表，支持单群或多群"""
        if isinstance(notify_group, int):
            return [notify_group]
        elif isinstance(notify_group, str):
            return [int(g.strip()) for g in notify_group.split(',') if g.strip()]
        else:
            return [int(notify_group)]
```

---

## 4. Docker部署

### 4.1 Dockerfile

```dockerfile
# docker/Dockerfile
FROM python:3.11-slim

WORKDIR /app

# 安装依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制代码
COPY . .

# 创建数据目录
RUN mkdir -p /app/data /app/logs

# 设置时区
ENV TZ=Asia/Shanghai

# 启动命令
CMD ["python", "-m", "adapter.main"]
```

### 4.2 docker-compose.yml

```yaml
# docker/docker-compose.yml
version: '3.8'

services:
  bot:
    build:
      context: ..
      dockerfile: docker/Dockerfile
    container_name: qq-book-bot
    restart: always
    environment:
      - TZ=Asia/Shanghai
    volumes:
      - ../config:/app/config
      - ../data:/app/data
      - ../logs:/app/logs
    networks:
      - qq-bot
    depends_on:
      - napcat
      
  napcat:
    image: mlikiowa/napcat-docker:latest
    container_name: napcat
    restart: always
    environment:
      - TZ=Asia/Shanghai
    ports:
      - "6099:6099"  # WebUI
    volumes:
      - ../data/napcat:/app/napcat/config
      - ../data/qq:/app/.config/QQ
    networks:
      - qq-bot

networks:
  qq-bot:
    driver: bridge
```

---

## 5. 配置文件

### 5.1 config.toml

```toml
# config/config.toml

[napcat]
host = "napcat"  # Docker网络内使用容器名
port = 3001
token = ""

[bot]
admin_qq = [123456789]  # 管理员QQ
enabled_groups = [123456789, 987654321]  # 启用的群

[storage]
db_path = "/app/data/bot.db"

[plugins]
enabled = ["chat_recorder", "qidian_watcher", "welcome"]
disabled = []

[plugins.qidian_watcher]
check_interval = 300  # 5分钟

[plugins.chat_recorder]
max_age_days = 365

[plugins.welcome]
default_message = "欢迎 {nickname} 加入本群！"
```

---

## 6. 测试方案

### 6.1 单元测试

```python
# tests/test_message_handler.py
import pytest
from adapter.message_handler import MessageHandler, Event

@pytest.mark.asyncio
async def test_parse_group_message():
    """测试群消息解析"""
    handler = MessageHandler(None)
    raw = {
        "post_type": "message",
        "message_type": "group",
        "group_id": 123456,
        "user_id": 111111,
        "message": [{"type": "text", "data": {"text": "测试消息"}}]
    }
    event = handler._parse_group_message(raw)
    assert event.group_id == 123456
    assert event.message == "测试消息"
```

### 6.2 集成测试

```bash
# 本地测试流程
1. 启动Napcat（需要扫码登录QQ）
2. 启动机器人
3. 在测试群发送消息，验证日志输出
4. 添加起点书籍监控，验证更新检测
```

---

## 7. 部署检查清单

- [ ] 安装Docker和Docker Compose
- [ ] 配置Napcat（扫码登录QQ）
- [ ] 配置config.toml
- [ ] 启动docker-compose
- [ ] 验证日志正常
- [ ] 测试群消息响应
- [ ] 测试起点更新推送
