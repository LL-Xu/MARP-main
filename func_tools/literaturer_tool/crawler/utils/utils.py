"""
重试和速率限制工具模块
"""
import time
import functools
from typing import Callable, Any, Optional, Type
from collections import deque
from threading import Lock


class RateLimiter:
    """速率限制器"""
    
    def __init__(self, calls: int, period: int):
        """
        初始化速率限制器
        
        参数:
            calls: 时间窗口内允许的最大调用次数
            period: 时间窗口（秒）
        """
        self.calls = calls
        self.period = period
        self.timestamps = deque()
        self.lock = Lock()
    
    def __call__(self, func: Callable) -> Callable:
        """装饰器实现"""
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            with self.lock:
                now = time.time()
                
                # 移除过期的时间戳
                while self.timestamps and self.timestamps[0] < now - self.period:
                    self.timestamps.popleft()
                
                # 如果达到速率限制，等待
                if len(self.timestamps) >= self.calls:
                    sleep_time = self.period - (now - self.timestamps[0])
                    if sleep_time > 0:
                        time.sleep(sleep_time)
                        now = time.time()
                        # 再次清理过期时间戳
                        while self.timestamps and self.timestamps[0] < now - self.period:
                            self.timestamps.popleft()
                
                # 记录当前调用时间
                self.timestamps.append(now)
            
            return func(*args, **kwargs)
        return wrapper
    
    def wait_if_needed(self):
        """手动调用以等待速率限制"""
        with self.lock:
            now = time.time()
            
            # 移除过期的时间戳
            while self.timestamps and self.timestamps[0] < now - self.period:
                self.timestamps.popleft()
            
            # 如果达到速率限制，等待
            if len(self.timestamps) >= self.calls:
                sleep_time = self.period - (now - self.timestamps[0])
                if sleep_time > 0:
                    time.sleep(sleep_time)
                    now = time.time()
                    while self.timestamps and self.timestamps[0] < now - self.period:
                        self.timestamps.popleft()
            
            # 记录当前调用时间
            self.timestamps.append(now)


def retry(
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    exceptions: tuple = (Exception,),
    logger: Optional[Any] = None
):
    """
    重试装饰器
    
    参数:
        max_attempts: 最大重试次数
        delay: 初始延迟时间（秒）
        backoff: 退避系数（每次重试延迟乘以此系数）
        exceptions: 需要重试的异常类型
        logger: 日志记录器
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            current_delay = delay
            last_exception = None
            
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_attempts - 1:
                        if logger:
                            logger.warning(
                                f"{func.__name__} 失败 (尝试 {attempt + 1}/{max_attempts}): {str(e)}. "
                                f"等待 {current_delay:.1f}秒后重试..."
                            )
                        time.sleep(current_delay)
                        current_delay *= backoff
                    else:
                        if logger:
                            logger.error(
                                f"{func.__name__} 在 {max_attempts} 次尝试后失败: {str(e)}"
                            )
            
            # 如果所有重试都失败，抛出最后一个异常
            raise last_exception
        
        return wrapper
    return decorator


class CircuitBreaker:
    """断路器模式实现"""
    
    def __init__(self, failure_threshold: int = 5, timeout: int = 60):
        """
        初始化断路器
        
        参数:
            failure_threshold: 失败次数阈值
            timeout: 断路器打开后的超时时间（秒）
        """
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "closed"  # closed, open, half-open
        self.lock = Lock()
    
    def __call__(self, func: Callable) -> Callable:
        """装饰器实现"""
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            with self.lock:
                if self.state == "open":
                    if time.time() - self.last_failure_time > self.timeout:
                        self.state = "half-open"
                    else:
                        raise Exception("Circuit breaker is OPEN")
            
            try:
                result = func(*args, **kwargs)
                with self.lock:
                    if self.state == "half-open":
                        self.state = "closed"
                    self.failure_count = 0
                return result
            except Exception as e:
                with self.lock:
                    self.failure_count += 1
                    self.last_failure_time = time.time()
                    if self.failure_count >= self.failure_threshold:
                        self.state = "open"
                raise e
        
        return wrapper
    
    def reset(self):
        """重置断路器"""
        with self.lock:
            self.failure_count = 0
            self.last_failure_time = None
            self.state = "closed"
