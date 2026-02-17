"""
数据库操作

设计参考：
- MaiBot 的扁平化字段设计（user_nickname/user_cardname 分离）
- 使用浮点时间戳（便于计算）
- 预留扩展字段

表结构：
- messages: 聊天记录（支持QQ昵称和群名片分离）
- qidian_books: 起点书籍监控（支持多群推送）
- group_configs: 群配置
- operation_logs: 操作日志（定时清理）
"""
import asyncio
import aiosqlite
import time
from pathlib import Path
from typing import Optional, List, Any
from contextlib import asynccontextmanager

from loguru import logger


class Database:
    """SQLite数据库封装"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._db: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()
        
    async def initialize(self):
        """初始化数据库"""
        # 确保目录存在
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        # 连接数据库
        self._db = await aiosqlite.connect(self.db_path)
        
        # 启用WAL模式（并发读写优化）
        await self._db.execute("PRAGMA journal_mode=WAL")
        await self._db.execute("PRAGMA synchronous=NORMAL")
        
        # 创建表
        await self._create_tables()
        
        logger.info(f"数据库初始化完成: {self.db_path}")
        
    async def _create_tables(self):
        """创建数据表"""
        # 消息表 - 借鉴MaiBot设计，分离QQ昵称和群名片
        await self.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id TEXT UNIQUE,
                group_id INTEGER NOT NULL,
                group_name TEXT,
                sender_id INTEGER NOT NULL,
                user_nickname TEXT,
                user_cardname TEXT,
                content TEXT NOT NULL,
                message_type TEXT DEFAULT 'text',
                raw_data TEXT,
                timestamp REAL DEFAULT (strftime('%s', 'now')),
                created_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """)
        
        # 起点书籍监控表 - notify_group改为TEXT支持多群
        await self.execute("""
            CREATE TABLE IF NOT EXISTS qidian_books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id TEXT UNIQUE NOT NULL,
                book_name TEXT NOT NULL,
                author TEXT,
                last_chapter TEXT,
                last_chapter_url TEXT,
                last_check REAL,
                last_update REAL,
                notify_group TEXT NOT NULL,
                enabled BOOLEAN DEFAULT TRUE,
                created_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """)
        
        # 群配置表
        await self.execute("""
            CREATE TABLE IF NOT EXISTS group_configs (
                group_id INTEGER PRIMARY KEY,
                group_name TEXT,
                welcome_message TEXT,
                enable_chat_record BOOLEAN DEFAULT TRUE,
                enable_wordcloud BOOLEAN DEFAULT TRUE,
                created_at REAL DEFAULT (strftime('%s', 'now')),
                updated_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """)
        
        # 操作日志表 - 用于问题排查，定期清理
        await self.execute("""
            CREATE TABLE IF NOT EXISTS operation_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operation TEXT NOT NULL,
                status TEXT NOT NULL,
                message TEXT,
                timestamp REAL DEFAULT (strftime('%s', 'now'))
            )
        """)
        
        # 创建索引
        await self.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_group_time 
            ON messages(group_id, timestamp)
        """)
        
        await self.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_sender_time 
            ON messages(sender_id, timestamp)
        """)
        
        await self.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_message_id 
            ON messages(message_id)
        """)
        
        await self.execute("""
            CREATE INDEX IF NOT EXISTS idx_operation_logs_timestamp 
            ON operation_logs(timestamp)
        """)
        
        await self.commit()
        
    async def close(self):
        """关闭数据库连接"""
        if self._db:
            await self._db.close()
            self._db = None
            logger.info("数据库连接已关闭")
            
    @asynccontextmanager
    async def transaction(self):
        """事务上下文"""
        async with self._lock:
            try:
                yield self._db
                await self._db.commit()
            except Exception:
                await self._db.rollback()
                raise
                
    async def execute(
        self,
        sql: str,
        params: tuple = None
    ) -> aiosqlite.Cursor:
        """执行SQL"""
        async with self._lock:
            if params:
                return await self._db.execute(sql, params)
            return await self._db.execute(sql)
            
    async def executemany(
        self,
        sql: str,
        params_list: List[tuple]
    ) -> aiosqlite.Cursor:
        """批量执行"""
        async with self._lock:
            return await self._db.executemany(sql, params_list)
            
    async def fetch_one(
        self,
        sql: str,
        params: tuple = None
    ) -> Optional[dict]:
        """查询单条"""
        async with self._lock:
            if params:
                cursor = await self._db.execute(sql, params)
            else:
                cursor = await self._db.execute(sql)
            row = await cursor.fetchone()
            if row:
                columns = [desc[0] for desc in cursor.description]
                return dict(zip(columns, row))
            return None
            
    async def fetch_all(
        self,
        sql: str,
        params: tuple = None
    ) -> List[dict]:
        """查询多条"""
        async with self._lock:
            if params:
                cursor = await self._db.execute(sql, params)
            else:
                cursor = await self._db.execute(sql)
            rows = await cursor.fetchall()
            if rows:
                columns = [desc[0] for desc in cursor.description]
                return [dict(zip(columns, row)) for row in rows]
            return []
            
    async def commit(self):
        """提交事务"""
        async with self._lock:
            await self._db.commit()
            
    async def table_exists(self, table_name: str) -> bool:
        """检查表是否存在"""
        result = await self.fetch_one(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,)
        )
        return result is not None
