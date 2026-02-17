"""
维护工具模块

职责：
- 操作日志定时清理
- 过期数据归档
- 数据库健康检查

调用方式：
- 在 main.py 中启动定时任务
"""
import asyncio
import os
from datetime import datetime, timedelta

from loguru import logger


class MaintenanceManager:
    """维护任务管理器"""
    
    def __init__(self, db, retention_days: int = 7, log_dir: str = "logs"):
        """
        Args:
            db: 数据库实例
            retention_days: 日志保留天数
            log_dir: 日志文件目录
        """
        self.db = db
        self.retention_days = retention_days
        self.log_dir = log_dir
        self._task: asyncio.Task = None
        self._running = False
        
    async def start(self):
        """启动定时清理任务"""
        self._running = True
        self._task = asyncio.create_task(self._cleanup_loop())
        logger.info(f"🔧 维护任务已启动（日志保留 {self.retention_days} 天）")
        
    async def stop(self):
        """停止定时任务"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("🔧 维护任务已停止")
        
    async def _cleanup_loop(self):
        """定时清理循环 - 每天凌晨执行"""
        # 启动后先等待一段时间
        await asyncio.sleep(60)
        
        while self._running:
            try:
                # 执行清理
                db_count = await self.cleanup_operation_logs()
                file_count = await self.cleanup_log_files()
                
                if db_count > 0 or file_count > 0:
                    logger.info(f"🔧 维护清理完成: 数据库日志 {db_count} 条, 日志文件 {file_count} 个")
                
                # 计算下次执行时间（次日4点）
                now = datetime.now()
                next_run = now.replace(hour=4, minute=0, second=0, microsecond=0)
                if next_run <= now:
                    next_run += timedelta(days=1)
                wait_seconds = (next_run - now).total_seconds()
                
                logger.debug(f"🔧 下次清理时间: {next_run}")
                await asyncio.sleep(wait_seconds)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"🔧 清理任务错误: {e}")
                await asyncio.sleep(3600)  # 出错后1小时重试
                
    async def cleanup_operation_logs(self) -> int:
        """
        清理过期的操作日志
        
        Returns:
            删除的记录数
        """
        cutoff_time = datetime.now() - timedelta(days=self.retention_days)
        cutoff_timestamp = cutoff_time.timestamp()
        
        # 先统计要删除的数量
        count_result = await self.db.fetch_one(
            "SELECT COUNT(*) as count FROM operation_logs WHERE timestamp < ?",
            (cutoff_timestamp,)
        )
        delete_count = count_result['count'] if count_result else 0
        
        if delete_count == 0:
            logger.debug("🔧 无需清理操作日志")
            return 0
            
        # 执行删除
        await self.db.execute(
            "DELETE FROM operation_logs WHERE timestamp < ?",
            (cutoff_timestamp,)
        )
        await self.db.commit()
        
        logger.info(f"🔧 已清理 {delete_count} 条过期操作日志（{self.retention_days}天前）")
        return delete_count
        
    async def cleanup_log_files(self) -> int:
        """
        清理过期的日志文件
        
        Returns:
            删除的文件数
        """
        if not os.path.exists(self.log_dir):
            return 0
            
        cutoff_date = datetime.now() - timedelta(days=self.retention_days)
        delete_count = 0
        
        try:
            for filename in os.listdir(self.log_dir):
                filepath = os.path.join(self.log_dir, filename)
                
                # 只处理文件，跳过目录
                if not os.path.isfile(filepath):
                    continue
                    
                # 获取文件修改时间
                file_mtime = datetime.fromtimestamp(os.path.getmtime(filepath))
                
                if file_mtime < cutoff_date:
                    os.remove(filepath)
                    delete_count += 1
                    logger.debug(f"🔧 删除过期日志文件: {filename}")
                    
            if delete_count > 0:
                logger.info(f"🔧 已清理 {delete_count} 个过期日志文件（{self.retention_days}天前）")
                
        except Exception as e:
            logger.error(f"🔧 清理日志文件失败: {e}")
            
        return delete_count
        
    async def get_db_stats(self) -> dict:
        """
        获取数据库统计信息
        
        Returns:
            {
                'messages_count': int,
                'books_count': int,
                'logs_count': int,
                'oldest_log': float,
                'db_size_mb': float
            }
        """
        stats = {}
        
        # 消息数
        result = await self.db.fetch_one("SELECT COUNT(*) as count FROM messages")
        stats['messages_count'] = result['count'] if result else 0
        
        # 书籍数
        result = await self.db.fetch_one("SELECT COUNT(*) as count FROM qidian_books WHERE enabled = 1")
        stats['books_count'] = result['count'] if result else 0
        
        # 日志数
        result = await self.db.fetch_one("SELECT COUNT(*) as count FROM operation_logs")
        stats['logs_count'] = result['count'] if result else 0
        
        # 最早日志时间
        result = await self.db.fetch_one(
            "SELECT MIN(timestamp) as oldest FROM operation_logs"
        )
        stats['oldest_log'] = result['oldest'] if result and result['oldest'] else 0
        
        # 数据库文件大小
        db_path = self.db.db_path
        if os.path.exists(db_path):
            stats['db_size_mb'] = os.path.getsize(db_path) / (1024 * 1024)
        else:
            stats['db_size_mb'] = 0
            
        return stats
