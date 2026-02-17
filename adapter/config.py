"""
配置管理
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import tomli


@dataclass
class NapcatConfig:
    """Napcat配置"""
    host: str = "127.0.0.1"
    port: int = 3001
    token: str = ""


@dataclass
class QidianBookConfig:
    """单本起点书籍配置"""
    book_id: str
    book_name: str = ""  # 可选，会自动获取
    notify_groups: List[int] = field(default_factory=list)  # 推送群列表


@dataclass
class BotConfig:
    """机器人配置"""
    admin_qq: List[int] = field(default_factory=list)
    enabled_groups: List[int] = field(default_factory=list)
    qidian_notify_groups: List[int] = field(default_factory=list)  # 起点推送群白名单
    qidian_books: List[QidianBookConfig] = field(default_factory=list)  # 监控书籍列表


@dataclass
class StorageConfig:
    """存储配置"""
    db_path: str = "./data/bot.db"


@dataclass
class AlertConfig:
    """告警配置"""
    enabled: bool = False
    resend_api_key: str = ""
    from_email: str = ""
    to_email: str = ""
    cooldown_hours: int = 24  # 冷却时间（小时），默认一天一次


@dataclass
class PluginSettings:
    """单个插件设置"""
    enabled: bool = True
    

@dataclass
class PluginsConfig:
    """插件配置"""
    enabled: List[str] = field(default_factory=list)
    disabled: List[str] = field(default_factory=list)


@dataclass
class Config:
    """主配置"""
    napcat: NapcatConfig = field(default_factory=NapcatConfig)
    bot: BotConfig = field(default_factory=BotConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    alert: AlertConfig = field(default_factory=AlertConfig)
    plugins: PluginsConfig = field(default_factory=PluginsConfig)
    plugin_config: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # 插件专属配置


def load_config(config_path: str) -> Config:
    """加载配置文件"""
    path = Path(config_path)
    
    if not path.exists():
        logger.warning(f"配置文件不存在: {config_path}，使用默认配置")
        return Config()
    
    with open(path, "rb") as f:
        data = tomli.load(f)
    
    return parse_config(data)


def parse_config(data: dict) -> Config:
    """解析配置"""
    config = Config()
    
    # Napcat配置
    if "napcat" in data:
        napcat = data["napcat"]
        config.napcat = NapcatConfig(
            host=napcat.get("host", "127.0.0.1"),
            port=napcat.get("port", 3001),
            token=napcat.get("token", "")
        )
    
    # Bot配置
    if "bot" in data:
        bot = data["bot"]
        
        # 解析书籍监控配置
        qidian_books = []
        for book in bot.get("qidian_books", []):
            if isinstance(book, dict):
                qidian_books.append(QidianBookConfig(
                    book_id=str(book.get("book_id", "")),
                    book_name=book.get("book_name", ""),
                    notify_groups=book.get("notify_groups", [])
                ))
            elif isinstance(book, list) and len(book) >= 1:
                # 简化格式: ["book_id", [group1, group2]]
                qidian_books.append(QidianBookConfig(
                    book_id=str(book[0]),
                    notify_groups=book[1] if len(book) > 1 else []
                ))
        
        config.bot = BotConfig(
            admin_qq=bot.get("admin_qq", []),
            enabled_groups=bot.get("enabled_groups", []),
            qidian_notify_groups=bot.get("qidian_notify_groups", []),
            qidian_books=qidian_books
        )
    
    # Storage配置
    if "storage" in data:
        storage = data["storage"]
        config.storage = StorageConfig(
            db_path=storage.get("db_path", "./data/bot.db")
        )
    
    # Alert配置
    if "alert" in data:
        alert = data["alert"]
        config.alert = AlertConfig(
            enabled=alert.get("enabled", False),
            resend_api_key=alert.get("resend_api_key", ""),
            from_email=alert.get("from_email", ""),
            to_email=alert.get("to_email", ""),
            cooldown_hours=alert.get("cooldown_hours", 24)
        )

    # Plugins配置
    if "plugins" in data:
        plugins = data["plugins"]
        config.plugins = PluginsConfig(
            enabled=plugins.get("enabled", []),
            disabled=plugins.get("disabled", [])
        )
        
        # 提取插件专属配置（plugins.xxx 形式）
        for key, value in plugins.items():
            if isinstance(value, dict) and key not in ("enabled", "disabled"):
                config.plugin_config[key] = value
    
    return config


from loguru import logger
