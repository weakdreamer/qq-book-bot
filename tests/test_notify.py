"""
测试起点更新推送功能

模拟完整的书籍更新推送流程
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from loguru import logger
from utils.logger import setup_logger


async def test_notify():
    """测试推送流程（包含配置过滤）"""
    setup_logger(log_dir="logs", level="DEBUG")
    
    # 导入并初始化组件
    from adapter.config import load_config
    from adapter.ws_client import NapcatWSClient
    from storage.database import Database
    from utils.alert import init_alert_manager
    
    config = load_config("config/config.toml")
    
    # 打印配置
    logger.info(f"配置的起点推送群: {config.bot.qidian_notify_groups}")
    
    # 初始化告警管理器
    if config.alert.enabled:
        init_alert_manager(
            resend_api_key=config.alert.resend_api_key,
            from_email=config.alert.from_email,
            to_email=config.alert.to_email,
            cooldown_hours=config.alert.cooldown_hours
        )
    
    # 初始化数据库
    db = Database(config.storage.db_path)
    await db.initialize()
    
    # 初始化 WebSocket 客户端
    ws_client = NapcatWSClient(
        host=config.napcat.host,
        port=config.napcat.port,
        token=config.napcat.token
    )
    
    # 连接到 Napcat
    logger.info("正在连接 Napcat...")
    connect_task = asyncio.create_task(ws_client.connect())
    
    # 等待连接
    await asyncio.sleep(2)
    
    if not ws_client.is_connected:
        logger.error("连接 Napcat 失败")
        await ws_client.disconnect()
        await db.close()
        return
    
    logger.success("✅ Napcat 连接成功")
    
    # 测试场景
    test_cases = [
        # (群号, 是否应该推送成功)
        (123456789, True, "在允许列表中"),
        (999999999, False, "不在允许列表中"),
    ]
    
    test_book = {
        'book_name': '《测试书籍：修仙从打字开始》',
    }
    test_chapter = {
        'title': '第889章 配置过滤测试',
        'url': 'https://www.qidian.com/book/test_001/'
    }
    
    for group_id, should_succeed, reason in test_cases:
        logger.info(f"\n{'='*50}")
        logger.info(f"测试群 {group_id}: {reason}")
        
        # 模拟配置过滤逻辑
        allowed_groups = config.bot.qidian_notify_groups
        if allowed_groups and group_id not in allowed_groups:
            logger.warning(f"⚠️ 群 {group_id} 不在配置允许列表中，跳过推送")
            continue
        
        # 构建推送消息
        message = (
            f"📚 【{test_book['book_name']}】更新啦！\n"
            f"📖 最新章节：{test_chapter['title']}\n"
            f"🔗 {test_chapter['url']}"
        )
        
        try:
            result = await ws_client.send_group_message(
                group_id=group_id,
                message=message,
                at_all=True
            )
            
            if result.get('status') == 'ok':
                logger.success(f"✅ 推送成功: 群 {group_id}")
            else:
                logger.error(f"推送失败: {result}")
                
        except Exception as e:
            logger.error(f"推送异常: {e}")
    
    # 断开连接
    logger.info("\n测试完成，断开连接...")
    await ws_client.disconnect()
    await db.close()
    
    # 取消连接任务
    connect_task.cancel()
    try:
        await connect_task
    except asyncio.CancelledError:
        pass
    
    logger.info("测试结束")


if __name__ == "__main__":
    asyncio.run(test_notify())
