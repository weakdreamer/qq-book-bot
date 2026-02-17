"""
工具函数
"""
import asyncio
from datetime import datetime
from typing import Any, Callable
from functools import wraps


def async_retry(
    max_retries: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    exceptions: tuple = (Exception,)
):
    """
    异步重试装饰器
    
    Args:
        max_retries: 最大重试次数
        delay: 初始延迟（秒）
        backoff: 延迟增长因子
        exceptions: 需要重试的异常类型
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            current_delay = delay
            last_exception = None
            
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries:
                        await asyncio.sleep(current_delay)
                        current_delay *= backoff
                        
            raise last_exception
        return wrapper
    return decorator


def timestamp_to_str(timestamp: float, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """
    Unix时间戳转字符串
    
    Args:
        timestamp: Unix时间戳（秒）
        fmt: 输出格式
    """
    try:
        dt = datetime.fromtimestamp(timestamp)
        return dt.strftime(fmt)
    except (ValueError, TypeError, OSError):
        return ""


def str_to_timestamp(date_str: str, fmt: str = "%Y-%m-%d %H:%M:%S") -> float:
    """
    字符串转Unix时间戳
    
    Args:
        date_str: 时间字符串
        fmt: 输入格式
    """
    try:
        dt = datetime.strptime(date_str, fmt)
        return dt.timestamp()
    except (ValueError, TypeError):
        return 0.0


def format_timestamp(dt: datetime = None, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """格式化时间戳"""
    if dt is None:
        dt = datetime.now()
    return dt.strftime(fmt)


def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """截断文本"""
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix


def safe_int(value: Any, default: int = 0) -> int:
    """安全转换为整数"""
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    """安全转换为浮点数"""
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


__all__ = [
    "async_retry",
    "timestamp_to_str",
    "str_to_timestamp",
    "format_timestamp",
    "truncate_text",
    "safe_int",
    "safe_float"
]
