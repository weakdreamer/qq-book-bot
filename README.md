# QQ Book Bot - QQ书友群机器人

> 💀 **项目遗言**：花了2天搓了1个可以自动爬起点并推送更新消息到Q群的bot，第三天败于起点反爬虫，且发现自己bot没napcat自带的插件商店好用，遂卒。

> 版本：v0.3.0
> 日期：2026-02-16
> 定位：轻量级QQ群消息机器人，实现起点小说更新推送、聊天记录存储、群管理等基础功能

## 核心功能

| 优先级 | 功能 | 描述 | 状态 |
|--------|------|------|------|
| P0 | 起点更新推送 | 定时检测起点小说更新，推送到QQ群并@全体，支持多群推送 | ✅ 已完成 |
| P1 | 聊天记录存储 | 存储群聊消息，支持按群/时间/用户查询 | ✅ 已完成 |
| P1 | 迎新通知 | 新成员入群自动发送欢迎消息 | ✅ 已完成 |
| P2 | 词云生成 | 定时/手动生成群聊词云图片，支持年/月/周榜 | ✅ 已完成 |
| P2 | 发言榜 | 天榜/地榜/人榜/江湖榜，统计群聊发言数据 | ✅ 已完成 |
| P2 | 漂流瓶 | 跨群聊天功能，扔瓶子/捞瓶子/查看状态 | ✅ 已完成 |
| P2 | 报丧鸟 | 群死亡检测，群被封/解散时发送告警 | ✅ 已完成 |

## 技术选型

| 组件 | 技术 | 理由 |
|------|------|------|
| 主语言 | Python 3.11+ | 生态成熟，参考项目MaiBot使用Python |
| QQ协议 | Napcat + WebSocket | 成熟方案，MaiBot-Napcat-Adapter可参考 |
| 数据库 | SQLite (WAL模式) | 轻量、单文件、适合低配VPS |
| 页面抓取 | Playwright | 无头浏览器，绕过WAF验证 |
| 日志 | Loguru | 简洁易用的日志库 |
| 部署 | Docker Compose | 容器化部署，方便管理 |

## 架构概览

```
┌─────────────────────────────────────────────────────────────┐
│                    QQ Book Bot 架构                          │
├─────────────────────────────────────────────────────────────┤
│  ┌─────────────┐    WebSocket    ┌──────────────────────┐   │
│  │   Napcat    │ ◄──────────────►│  adapter (本机器人)  │   │
│  │  (QQ协议)   │                 │  - 消息处理          │   │
│  └─────────────┘                 │  - 事件分发          │   │
│                                  └──────────┬───────────┘   │
│                                             │               │
│                    ┌────────────────────────┼───────────────┤
│                    │                        │               │
│                    ▼                        ▼               ▼
│           ┌──────────────┐        ┌──────────────┐  ┌─────────────┐
│           │ 起点更新检测 │        │  聊天记录    │  │  其他插件   │
│           │ (Playwright) │        │  (SQLite)    │  │ (迎新/词云) │
│           └──────────────┘        └──────────────┘  └─────────────┘
└─────────────────────────────────────────────────────────────┘
```

## 目录结构

```
qq-book-bot/
├── adapter/                 # 核心适配器
│   ├── main.py              # 主入口
│   ├── config.py            # 配置管理（dataclass）
│   ├── ws_client.py         # WebSocket客户端（重连/广播）
│   ├── message_handler.py   # 消息解析与Event封装
│   └── event_dispatcher.py  # 事件分发器（优先级排序）
├── plugins/                 # 插件目录
│   ├── base.py              # 插件基类
│   ├── loader.py            # 插件加载器
│   ├── qidian_watcher/      # 起点更新检测插件（Playwright）
│   ├── chat_recorder/       # 聊天记录存储插件
│   └── welcome/             # 迎新插件
├── storage/                 # 数据存储
│   └── database.py          # SQLite封装（WAL模式）
├── utils/                   # 工具函数
│   ├── logger.py            # 日志配置
│   ├── helpers.py           # 辅助函数（时间戳转换等）
│   └── maintenance.py       # 维护任务（日志清理）
├── scripts/                 # 脚本
│   ├── archive_db.py        # 数据库归档脚本
│   └── deploy.sh            # 部署脚本
├── config/                  # 配置文件
│   ├── config.toml          # 主配置
│   └── config.example.toml  # 配置示例
├── docker/                  # Docker相关
│   └── Dockerfile
├── docs/                    # 文档
└── tests/                   # 测试
```

## 数据库设计

参考 MaiBot 设计，使用 Unix 时间戳（浮点数）：

| 表名 | 用途 | 关键字段 |
|------|------|----------|
| `messages` | 聊天记录 | `user_nickname`(QQ昵称), `user_cardname`(群名片), `timestamp` |
| `qidian_books` | 起点书籍监控 | `notify_group`(支持多群), `author`, `created_at` |
| `group_configs` | 群配置 | `welcome_message`, `enable_chat_record` |
| `operation_logs` | 操作日志 | 自动清理（保留7天） |

> 注：心跳表已移除，心跳状态在内存中维护

## 快速开始

### 1. 本地开发

```bash
# 克隆项目
cd /workspace/SCN/qq-book-bot

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Linux

# 安装依赖
pip install -r requirements.txt
playwright install chromium  # 安装浏览器

# 复制配置文件
cp config/config.example.toml config/config.toml

# 运行
python -m adapter.main
```

### 2. Docker部署

```bash
# 使用部署脚本
./scripts/deploy.sh

# 或手动启动
docker-compose up -d
docker-compose logs -f bot
```

## 配置说明

```toml
[napcat]
host = "127.0.0.1"
port = 3001
token = ""           # WebSocket 连接 Token

[bot]
admin_qq = [123456789]
enabled_groups = [123456789, 987654321]      # 消息处理群（为空处理所有）
qidian_notify_groups = [123456789, 987654321] # 起点推送群白名单（为空允许所有）

# 起点监控书籍（启动时自动同步到数据库）
[[bot.qidian_books]]
book_id = "1034937257"           # 书籍ID（起点URL中的数字）
notify_groups = [123456789]      # 推送群列表

[storage]
db_path = "./data/bot.db"

[alert]
enabled = true                    # 是否开启告警邮件
resend_api_key = "re_xxxxxxxx"    # Resend API Key
from_email = "noreply@example.com"
to_email = "admin@example.com"
cooldown_hours = 24               # 冷却时间（小时）

[plugins]
enabled = ["chat_recorder", "qidian_watcher", "welcome"]
```

### Napcat Token 配置

Napcat 有两个独立的 Token：

| Token 类型 | 配置文件 | 用途 |
|-----------|---------|------|
| WebSocket Token | `data/napcat/onebot11_<QQ号>.json` | Bot 连接 Napcat 的认证 |
| WebUI Token | `data/napcat/webui.json` | 访问 Web 管理界面的密码 |

**统一设置 Token（推荐）**：

```bash
# 设置 WebSocket Token（Bot 连接用）
jq '.network.websocketServers[0].token = "your_token_here"' \
  data/napcat/onebot11_<QQ号>.json > /tmp/tmp.json && \
  mv /tmp/tmp.json data/napcat/onebot11_<QQ号>.json

# 设置 WebUI Token（管理界面密码）
jq '.token = "your_webui_password_here"' data/napcat/webui.json > /tmp/tmp.json && \
  mv /tmp/tmp.json data/napcat/webui.json

# 重启 Napcat 生效
docker restart napcat
```

> 注意：WebSocket Token 需要同时修改 `config/config.toml` 中的 `[napcat].token` 保持一致

## 插件开发

### 插件系统特性（借鉴MaiBot设计）

| 特性 | 说明 |
|------|------|
| **命令注册** | 装饰器方式注册命令，支持别名、权限检查 |
| **配置注入** | 插件专属配置从主配置文件自动注入 |
| **依赖声明** | 支持声明插件间依赖关系，自动排序加载 |
| **Hook机制** | 支持特定事件类型的钩子注册 |
| **生命周期** | on_load/on_unload 回调管理资源 |

### 插件结构

```
plugins/my_plugin/
├── __init__.py      # 导出插件类
└── plugin.py        # 插件实现
```

### 插件示例

```python
from plugins.base import BasePlugin

class MyPlugin(BasePlugin):
    name = "my_plugin"
    version = "1.0.0"
    priority = 100  # 数字越小越先执行
    description = "我的插件"
    dependencies = ["chat_recorder"]  # 可选：声明依赖
    
    async def on_load(self, bot):
        await super().on_load(bot)
        # 初始化代码
        config = self.get_config("my_setting", "default")
    
    async def on_unload(self):
        # 清理代码
        await super().on_unload()
    
    async def handle_event(self, event_type: str, event):
        if event_type == "group_message":
            # 处理群消息
            pass
```

### 命令注册示例

```python
from plugins.base import BasePlugin, CommandInfo

class AdminPlugin(BasePlugin):
    name = "admin"
    
    def _register_commands(self):
        self._commands = {
            "help": CommandInfo(
                name="help",
                handler=self._cmd_help,
                description="查看帮助",
                usage="!help [命令]",
                aliases=["帮助", "?"],
                admin_only=False
            ),
        }
    
    async def _cmd_help(self, event, args: str):
        await self.send_group_message(event.group_id, "帮助信息...")
```

### 可用属性

- `self.bot` - 机器人实例
- `self.bot.db` - 数据库操作
- `self.bot.ws_client` - WebSocket客户端
- `self.bot.config` - 配置对象

## 插件命令

### 管理命令 (admin)

| 命令 | 说明 |
|------|------|
| `!help [命令]` | 查看帮助信息 |
| `!status` | 查看机器人状态 |
| `!plugins` | 查看已加载插件 |
| `!addbook <book_id> <book_name> <group_id>` | 添加监控书籍 |
| `!listbook` | 列出监控书籍 |
| `!delbook <book_id>` | 删除监控书籍 |
| `!推送消息 <消息>` | 广播消息到配置群（`@全体成员`艾特全体） |

⚠️ **所有管理命令仅限 admin_qq 配置的用户使用**

### 词云 (wordcloud)

**A类 - 定时任务（机器人自动发送）**

| 时间 | 内容 |
|------|------|
| 每周一 8:00 | 周词云（自动发送到配置群） |
| 每月1日 8:10 | 月词云（自动发送到配置群） |
| 每年1月1日 8:20 | 年词云（自动发送到配置群） |

**B类 - 触发式命令（用户查询）**

| 命令 | 说明 | 冷却 |
|------|------|------|
| `我的日词云` | 个人今日词云 | 每天一次 |
| `我的周词云` | 个人本周词云 | 每天一次 |
| `我的月词云` | 个人本月词云 | 每天一次 |
| `我的年词云` | 个人年度词云 | 每天一次 |
| `今日群词云` | 本群今日词云（前推24小时） | 每天一次 |

### 发言榜 (ranking)

| 命令 | 说明 |
|------|------|
| `查询天榜 [总榜/年榜/月榜/日榜]` | 全局发言统计（所有群） |
| `查询地榜 [总榜/年榜/月榜/日榜]` | 本群发言榜（前十） |
| `查询人榜 [年/月/日]` | 个人发言统计（条数、占比、排名） |
| `查询江湖榜 [总榜/年榜/月榜/日榜]` | 跨群发言榜（前十） |

### 漂流瓶 (drift_bottle)

| 命令 | 说明 |
|------|------|
| `扔瓶子 <内容>` | 扔出一个漂流瓶（最多500字，内容不能为空） |
| `捞瓶子` | 随机捞一个漂流瓶（显示来源群和用户） |
| `我的瓶子` | 查看自己扔出的瓶子状态 |

漂流瓶保留30天，跨群随机匹配。

### 报丧鸟 (death_watch)

**自动检测群死亡事件**：

| 事件 | 说明 |
|------|------|
| 机器人被踢出群 | 立即发送告警 |
| 群消失（被封/解散） | 每小时检查，发现后发送告警 |

**告警消息格式**：
```
@全体成员 本机检测到「群名称」号太空港，遭遇了不可抗的外力轰击，已于X年X月X日XX时XX分XX秒陷入静默。死不可怕，死亡是凉爽的夏夜，可供「群名称」无忧的安眠。
```

## 部署迁移

详见 [MIGRATION.md](./MIGRATION.md)

## 运行环境

| 环境 | 最低配置 | 推荐配置 |
|------|---------|---------|
| CPU | 1核 | 2核 |
| 内存 | 512MB | 1GB |
| 存储 | 5GB | 20GB |

## 更新日志

### v0.3.0 (2026-02-16)
- 新增词云插件：今日/本周/本月/年度词云，每天限制一次
- 新增发言榜插件：天榜/地榜/人榜/江湖榜
- 新增漂流瓶插件：跨群聊天功能
- 新增报丧鸟插件：群死亡检测与告警
- 新增日志文件自动清理功能

### v0.2.3 (2026-02-16)
- 书籍监控配置移至 config.toml，启动时自动同步到数据库
- 支持配置文件管理多本书籍及其推送群

### v0.2.2 (2026-02-16)
- 新增 `qidian_notify_groups` 配置，限制起点推送目标群
- 改进所有插件的日志输出（INFO级别，便于监控）
- 起点插件启动时显示检测任务状态

### v0.2.1 (2026-02-16)
- 新增邮件告警功能（QQ号下线时发送邮件通知）
- 支持 Resend API 发送告警邮件
- 可配置冷却时间，防止重复发送（默认24小时）
- 完善 Napcat Token 配置文档

### v0.2.0 (2026-02-16)
- 重构数据库表结构（参考MaiBot设计）
- 分离QQ昵称和群名片字段
- 时间戳统一为Unix浮点数
- 移除心跳表（改为内存维护）
- 新增维护任务模块（日志自动清理）
- 起点插件支持多群推送
- **插件系统增强**（借鉴MaiBot）：
  - 命令注册装饰器
  - 配置注入机制
  - 插件依赖声明
  - Hook钩子机制
  - 新增管理命令插件（admin）
- 完善文档和代码审查

### v0.1.0 (2026-02-15)
- 初始版本
- 起点更新检测（Playwright）
- 聊天记录存储
- 迎新通知

## 参考

- [Napcat](https://github.com/NapNeko/NapCatQQ) - QQ协议实现
- [MaiBot](https://github.com/MaiM-with-u/MaiBot) - AI聊天机器人参考
- [MaiBot-Napcat-Adapter](https://github.com/MaiM-with-u/MaiBot-Napcat-Adapter) - Adapter参考实现
