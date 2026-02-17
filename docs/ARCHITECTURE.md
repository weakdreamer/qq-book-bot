# QQ Book Bot 架构设计文档

> 版本：v0.2.0
> 日期：2026-02-16

## 1. 设计目标

### 1.1 核心原则

| 原则 | 说明 |
|------|------|
| **轻量优先** | 适合2C2G低配VPS，内存占用<300MB |
| **稳定可靠** | 长期运行不崩溃，异常自动恢复 |
| **插件化** | 功能模块可插拔，核心与业务解耦 |
| **可观测** | 完善的日志和状态监控 |

### 1.2 功能边界

| In Scope | Out of Scope |
|----------|--------------|
| 起点小说更新检测与推送 | LLM对话能力 |
| 群聊消息存储与查询 | RAG/知识库 |
| 迎新/退群通知 | 复杂推理 |
| 发言榜/词云生成 | 个人助手功能 |

---

## 2. 系统架构

### 2.1 整体架构图

```
┌─────────────────────────────────────────────────────────────────────┐
│                        QQ Book Bot 系统                              │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                      外部依赖层                                │   │
│  │  ┌────────────┐    ┌────────────┐    ┌────────────┐          │   │
│  │  │  Napcat    │    │  起点网站  │    │  AI生图API │          │   │
│  │  │ (QQ协议)   │    │  (爬取)    │    │  (可选)    │          │   │
│  │  └─────┬──────┘    └─────┬──────┘    └─────┬──────┘          │   │
│  └────────┼─────────────────┼─────────────────┼──────────────────┘   │
│           │ WebSocket       │ HTTP            │ HTTP                 │
│           ▼                 ▼                 ▼                      │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                      核心适配层 (adapter)                      │   │
│  │                                                               │   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐   │   │
│  │  │ ws_client   │  │ msg_handler │  │ event_dispatcher    │   │   │
│  │  │ WebSocket   │  │ 消息解析    │  │ 事件分发            │   │   │
│  │  │ 连接管理    │  │ 路由分发    │  │ 插件调度            │   │   │
│  │  └─────────────┘  └─────────────┘  └─────────────────────┘   │   │
│  └──────────────────────────────────────────────────────────────┘   │
│           │                                                         │
│           ▼                                                         │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                      插件层 (plugins)                          │   │
│  │                                                               │   │
│  │  ┌───────────────┐ ┌───────────────┐ ┌───────────────┐       │   │
│  │  │ qidian_watcher│ │ chat_recorder │ │   welcome     │       │   │
│  │  │ 起点更新检测   │ │ 聊天记录存储  │ │ 迎新通知      │       │   │
│  │  └───────────────┘ └───────────────┘ └───────────────┘       │   │
│  │                                                               │   │
│  │  ┌───────────────┐ ┌───────────────┐ ┌───────────────┐       │   │
│  │  │   wordcloud   │ │   scheduler   │ │    alert      │       │   │
│  │  │ 词云生成      │ │ 定时任务管理  │ │ 告警通知      │       │   │
│  │  └───────────────┘ └───────────────┘ └───────────────┘       │   │
│  └──────────────────────────────────────────────────────────────┘   │
│           │                                                         │
│           ▼                                                         │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                      存储层 (storage)                          │   │
│  │                                                               │   │
│  │  ┌─────────────────┐  ┌─────────────────┐  ┌──────────────┐  │   │
│  │  │   SQLite DB     │  │   File Storage  │  │    Cache     │  │   │
│  │  │ 消息/配置/状态  │  │ 图片/归档文件   │  │ 内存缓存     │  │   │
│  │  └─────────────────┘  └─────────────────┘  └──────────────┘  │   │
│  └──────────────────────────────────────────────────────────────┘   │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

### 2.2 核心模块说明

#### 2.2.1 Adapter层（核心适配器）

```python
# adapter/main.py - 主入口
class QQBookBot:
    """
    主控制器，负责：
    1. 初始化所有模块
    2. 管理生命周期
    3. 协调各组件协作
    """
    pass

# adapter/ws_client.py - WebSocket客户端
class NapcatWSClient:
    """
    与Napcat的WebSocket连接管理：
    1. 连接建立与断线重连
    2. 心跳维护
    3. 消息收发
    """
    pass

# adapter/message_handler.py - 消息处理器
class MessageHandler:
    """
    消息处理与路由：
    1. 解析Napcat消息格式
    2. 按消息类型分发到对应处理器
    3. 统一错误处理
    """
    pass

# adapter/event_dispatcher.py - 事件分发器
class EventDispatcher:
    """
    事件分发系统：
    1. 管理事件监听器
    2. 按优先级分发事件
    3. 支持异步处理
    """
    pass
```

#### 2.2.2 Plugin层（插件系统）

```python
# plugins/base.py - 插件基类
class BasePlugin:
    """
    插件基类，所有插件必须继承：
    
    属性：
    - name: 插件名称
    - version: 版本号
    - priority: 优先级（数字越小越先执行）
    
    方法：
    - on_load(): 加载时调用
    - on_unload(): 卸载时调用
    - handle_event(event): 处理事件
    """
    
    name: str
    version: str
    priority: int = 100
    
    async def on_load(self, bot: "QQBookBot"): ...
    async def on_unload(self): ...
    async def handle_event(self, event: Event): ...
```

#### 2.2.3 Storage层（存储层）

```python
# storage/database.py - 数据库操作
class Database:
    """
    SQLite数据库封装：
    1. 连接池管理
    2. WAL模式
    3. 自动迁移
    """
    pass

# storage/models.py - 数据模型
class Message(BaseModel):
    """聊天消息模型"""
    id: int
    message_id: str
    group_id: int
    group_name: str
    sender_id: int
    user_nickname: str  # QQ昵称
    user_cardname: str  # 群名片
    content: str
    timestamp: float  # Unix时间戳
    
class QidianBook(BaseModel):
    """起点书籍监控模型"""
    id: int
    book_id: str
    book_name: str
    author: str
    last_chapter: str
    last_check: float  # Unix时间戳
    notify_group: str  # 支持多群："群号1,群号2"
```

---

## 3. 数据流设计

### 3.1 消息处理流程

```
QQ群消息
    │
    ▼
┌─────────────┐
│   Napcat    │ 接收QQ消息，转换为JSON
└─────┬───────┘
      │ WebSocket JSON
      ▼
┌─────────────┐
│ ws_client   │ 接收WebSocket消息
└─────┬───────┘
      │
      ▼
┌─────────────┐
│msg_handler  │ 解析消息类型
└─────┬───────┘
      │
      ▼
┌─────────────┐
│event_dispatch│ 分发到对应插件
└─────┬───────┘
      │
      ├──────────────────┬──────────────────┐
      ▼                  ▼                  ▼
┌───────────┐     ┌───────────┐      ┌───────────┐
│chat_record│     │  welcome  │      │  其他插件 │
│   存储消息 │     │ 迎新处理  │      │           │
└───────────┘     └───────────┘      └───────────┘
```

### 3.2 起点更新检测流程

```
定时器触发 (每5分钟)
    │
    ▼
┌─────────────────┐
│ qidian_watcher  │
│   插件启动      │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  HTTP请求起点   │
│  目录页         │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  解析章节列表   │
│  对比本地缓存   │
└────────┬────────┘
         │
         ├────── 无更新 ──────► 结束
         │
         ▼ 有更新
┌─────────────────┐
│  构造推送消息   │
│  调用Napcat API │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  发送到QQ群     │
│  @全体成员      │
└─────────────────┘
```

---

## 4. 插件系统设计

> 借鉴MaiBot成熟设计，支持命令注册、配置注入、依赖声明

### 4.1 插件生命周期

```
┌──────────┐     ┌──────────┐     ┌──────────┐
│  发现    │────►│  加载    │────►│  运行    │
└──────────┘     └──────────┘     └────┬─────┘
                                       │
                      ┌────────────────┤
                      │                │
                      ▼                ▼
                ┌──────────┐     ┌──────────┐
                │  禁用    │     │  卸载    │
                └──────────┘     └──────────┘
```

### 4.2 插件基类设计

```python
# plugins/base.py - 插件基类
class BasePlugin:
    """
    插件基类属性：
    - name: 插件名称（唯一标识）
    - version: 版本号
    - priority: 优先级（数字越小越先执行）
    - description: 插件描述
    - dependencies: 依赖的其他插件列表
    
    插件基类方法：
    - on_load(bot): 加载时调用
    - on_unload(): 卸载时调用
    - handle_event(event_type, event): 处理事件
    - command(): 命令注册装饰器
    - hook(): Hook注册装饰器
    - get_config(key, default): 获取插件配置
    - send_group_message(group_id, message): 发送群消息
    """
    
    # 命令注册示例
    @dataclass
    class CommandInfo:
        name: str           # 命令名
        handler: Callable   # 处理函数
        description: str    # 描述
        usage: str          # 用法
        aliases: List[str]  # 别名
        admin_only: bool    # 管理员专用
```

### 4.3 命令注册机制

```python
# 在插件中注册命令
class AdminPlugin(BasePlugin):
    name = "admin"
    
    def _register_commands(self):
        self._commands = {
            "help": CommandInfo(
                name="help",
                handler=self._cmd_help,
                description="查看帮助",
                aliases=["帮助", "?"],
                admin_only=False
            ),
            "status": CommandInfo(
                name="status",
                handler=self._cmd_status,
                description="查看状态",
                admin_only=False
            ),
        }
    
    async def _cmd_help(self, event, args: str):
        # 命令处理逻辑
        pass
```

### 4.4 配置注入

```python
# config.toml
[plugins.my_plugin]
setting1 = "value1"
setting2 = 123

# 插件中获取配置
class MyPlugin(BasePlugin):
    async def on_load(self, bot):
        await super().on_load(bot)
        setting = self.get_config("setting1", "default")
```

### 4.5 依赖声明与加载顺序

```python
class WordcloudPlugin(BasePlugin):
    name = "wordcloud"
    dependencies = ["chat_recorder"]  # 依赖聊天记录插件
    
# PluginLoader 自动进行拓扑排序，确保依赖先加载
```

### 4.6 插件配置结构

```toml
# config.toml
[plugins]
enabled = ["admin", "chat_recorder", "qidian_watcher", "welcome"]
disabled = []

[plugins.admin]
command_prefix = "!"

[plugins.qidian_watcher]
check_interval = 300

[plugins.chat_recorder]
max_age_days = 365

[plugins.welcome]
default_message = "欢迎 {nickname} 加入本群！"
```

### 4.7 插件优先级

| 优先级 | 插件 | 说明 |
|--------|------|------|
| 10 | admin | 管理命令，优先处理 |
| 10 | chat_recorder | 优先记录所有消息 |
| 20 | welcome | 迎新通知 |
| 30 | qidian_watcher | 起点更新检测 |
| 40 | wordcloud | 词云生成 |
| 100 | 默认 | 普通插件 |

---

## 5. 数据库设计

### 5.1 表结构

```sql
-- 群聊消息表（参考MaiBot设计，分离QQ昵称和群名片）
CREATE TABLE messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT UNIQUE,  -- 消息唯一ID
    group_id INTEGER NOT NULL,
    group_name TEXT,
    sender_id INTEGER NOT NULL,
    user_nickname TEXT,  -- QQ昵称
    user_cardname TEXT,  -- 群名片
    content TEXT NOT NULL,
    message_type TEXT DEFAULT 'text',
    raw_data TEXT,  -- 原始JSON
    timestamp REAL DEFAULT (strftime('%s', 'now')),  -- Unix时间戳
    created_at REAL DEFAULT (strftime('%s', 'now')),
    INDEX idx_group_time (group_id, timestamp),
    INDEX idx_sender_time (sender_id, timestamp),
    INDEX idx_message_id (message_id)
);

-- 起点书籍监控表（notify_group支持多群，逗号分隔）
CREATE TABLE qidian_books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id TEXT UNIQUE NOT NULL,
    book_name TEXT NOT NULL,
    author TEXT,
    last_chapter TEXT,
    last_chapter_url TEXT,
    last_check REAL,  -- Unix时间戳
    last_update REAL,  -- Unix时间戳
    notify_group TEXT NOT NULL,  -- 支持多群："群号1,群号2,群号3"
    enabled BOOLEAN DEFAULT TRUE,
    created_at REAL DEFAULT (strftime('%s', 'now'))
);

-- 群配置表
CREATE TABLE group_configs (
    group_id INTEGER PRIMARY KEY,
    group_name TEXT,
    welcome_message TEXT,
    enable_chat_record BOOLEAN DEFAULT TRUE,
    enable_wordcloud BOOLEAN DEFAULT TRUE,
    created_at REAL DEFAULT (strftime('%s', 'now')),
    updated_at REAL DEFAULT (strftime('%s', 'now'))
);

-- 操作日志表（定时清理，保留7天）
CREATE TABLE operation_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    operation TEXT NOT NULL,
    status TEXT NOT NULL,  -- success/failed/partial
    message TEXT,
    timestamp REAL DEFAULT (strftime('%s', 'now')),
    INDEX idx_timestamp (timestamp)
);

-- 注：心跳表已移除，心跳状态在内存中维护
```

### 5.2 数据量估算

```
假设：10群 × 3000条/天 = 30,000条/天

存储计算：
- 每条消息约200字节（文本+索引）
- 日增量：30,000 × 200B ≈ 6MB/天
- 年增量：6MB × 365 ≈ 2.2GB/年
- 5年总量：≈ 11GB

SQLite完全可承受，建议：
1. 启用WAL模式提升并发
2. 按年归档旧数据
3. 定期VACUUM压缩
```

---

## 6. 容错与监控

### 6.1 容错机制

| 场景 | 处理策略 |
|------|---------|
| WebSocket断连 | 指数退避重连（1s→5s→30s→60s） |
| 起点请求失败 | 重试3次，间隔递增，记录日志 |
| 数据库写入失败 | 写入失败队列，定时重试 |
| 插件异常 | 捕获异常，隔离故障插件，继续运行 |
| 内存不足 | 定期清理缓存，限制消息队列长度 |

### 6.2 监控指标

```python
# 心跳检测
class HealthMonitor:
    metrics = {
        "ws_connected": bool,
        "db_available": bool,
        "last_message_time": datetime,
        "message_queue_length": int,
        "memory_usage_mb": float,
    }
    
    async def check_health(self) -> dict:
        """健康检查"""
        pass
    
    async def report_status(self):
        """每日状态报告，发送到管理群"""
        pass
```

### 6.3 日志规范

```python
# 使用Loguru
from loguru import logger

# 配置
logger.add(
    "logs/bot_{time:YYYY-MM-DD}.log",
    rotation="00:00",  # 每天轮转
    retention="30 days",  # 保留30天
    compression="zip",  # 压缩旧日志
    level="INFO"
)

# 分级日志
logger.debug("调试信息")
logger.info("正常运行信息")
logger.warning("警告，不影响运行")
logger.error("错误，需要关注")
logger.critical("严重错误，可能影响核心功能")
```

---

## 7. 扩展性设计

### 7.1 预留扩展点

1. **消息渠道抽象**：未来可扩展Telegram、微信等渠道
2. **存储抽象**：未来可切换到PostgreSQL/MySQL
3. **插件热加载**：支持运行时加载/卸载插件
4. **Web管理面板**：预留HTTP API接口

### 7.2 与SCN框架的对接

```
qq-book-bot (当前)
    │
    ├── 验证插件系统 ──────────────► SCN L1内核层
    ├── 验证事件驱动 ──────────────► SCN L2平台层
    ├── 验证存储设计 ──────────────► SCN storage-core
    └── channel-napcat ────────────► SCN L4集成层
```

---

## 8. 性能预算

| 指标 | 目标值 | 说明 |
|------|--------|------|
| 内存占用 | < 300MB | 常驻内存 |
| CPU占用 | < 10% | 空闲时 |
| 消息处理延迟 | < 100ms | 从收到到处理完成 |
| 起点检测延迟 | < 5s | 单本书检测时间 |
| 数据库查询 | < 50ms | 常规查询 |

---

## 9. 安全考量

| 风险 | 防护措施 |
|------|---------|
| 配置泄露 | 敏感配置使用环境变量 |
| SQL注入 | 使用参数化查询 |
| XSS | 消息内容过滤 |
| DDoS | 限流、白名单 |
| 起点封禁 | 低频请求、模拟User-Agent |
