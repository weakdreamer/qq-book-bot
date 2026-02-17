"""
测试邮件告警功能
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from loguru import logger
from utils.logger import setup_logger


async def test_alert():
    """测试邮件告警"""
    setup_logger(log_dir="logs", level="DEBUG")
    
    from adapter.config import load_config
    from utils.alert import init_alert_manager, get_alert_manager
    
    config = load_config("config/config.toml")
    
    if not config.alert.enabled:
        logger.error("告警功能未启用，请在 config.toml 中设置 alert.enabled = true")
        return
    
    logger.info(f"告警配置: enabled={config.alert.enabled}")
    logger.info(f"发件人: {config.alert.from_email}")
    logger.info(f"收件人: {config.alert.to_email}")
    logger.info(f"冷却时间: {config.alert.cooldown_hours} 小时")
    
    # 初始化告警管理器
    init_alert_manager(
        resend_api_key=config.alert.resend_api_key,
        from_email=config.alert.from_email,
        to_email=config.alert.to_email,
        cooldown_hours=config.alert.cooldown_hours
    )
    
    alert_manager = get_alert_manager()
    
    logger.info("正在发送测试邮件...")
    
    # 发送下线告警测试
    success = await alert_manager.send_offline_alert("测试邮件 - 手动触发")
    
    if success:
        logger.success("✅ 测试邮件发送成功！请检查收件箱")
    else:
        logger.error("❌ 测试邮件发送失败")
    
    # 关闭
    await alert_manager.close()


if __name__ == "__main__":
    asyncio.run(test_alert())
