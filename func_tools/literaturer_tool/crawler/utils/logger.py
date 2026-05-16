"""
日志管理模块
提供统一的日志记录功能
"""
import logging
import sys
from pathlib import Path
from typing import Optional
from logging.handlers import RotatingFileHandler


class CrawlerLogger:
    """爬虫日志管理器"""
    
    _instances = {}
    
    def __init__(self, name: str, log_dir: Path, log_level: str = "INFO", 
                 log_format: Optional[str] = None):
        """
        初始化日志记录器
        
        参数:
            name: 日志记录器名称
            log_dir: 日志目录
            log_level: 日志级别
            log_format: 日志格式
        """
        self.name = name
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        if log_format is None:
            log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, log_level.upper()))
        
        # 避免重复添加处理器
        if not self.logger.handlers:
            # 控制台处理器
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(logging.INFO)
            console_formatter = logging.Formatter(log_format)
            console_handler.setFormatter(console_formatter)
            self.logger.addHandler(console_handler)
            
            # 文件处理器（带轮转）
            file_handler = RotatingFileHandler(
                self.log_dir / f"{name}.log",
                maxBytes=10*1024*1024,  # 10MB
                backupCount=5,
                encoding='utf-8'
            )
            file_handler.setLevel(logging.DEBUG)
            file_formatter = logging.Formatter(log_format)
            file_handler.setFormatter(file_formatter)
            self.logger.addHandler(file_handler)
            
            # 错误日志单独记录
            error_handler = RotatingFileHandler(
                self.log_dir / f"{name}_error.log",
                maxBytes=10*1024*1024,
                backupCount=5,
                encoding='utf-8'
            )
            error_handler.setLevel(logging.ERROR)
            error_handler.setFormatter(file_formatter)
            self.logger.addHandler(error_handler)
    
    @classmethod
    def get_logger(cls, name: str, log_dir: Path, log_level: str = "INFO",
                   log_format: Optional[str] = None) -> logging.Logger:
        """
        获取日志记录器实例（单例模式）
        
        参数:
            name: 日志记录器名称
            log_dir: 日志目录
            log_level: 日志级别
            log_format: 日志格式
        
        返回:
            logging.Logger对象
        """
        if name not in cls._instances:
            cls._instances[name] = cls(name, log_dir, log_level, log_format)
        return cls._instances[name].logger
    
    def debug(self, message: str):
        """记录DEBUG级别日志"""
        self.logger.debug(message)
    
    def info(self, message: str):
        """记录INFO级别日志"""
        self.logger.info(message)
    
    def warning(self, message: str):
        """记录WARNING级别日志"""
        self.logger.warning(message)
    
    def error(self, message: str, exc_info: bool = False):
        """记录ERROR级别日志"""
        self.logger.error(message, exc_info=exc_info)
    
    def critical(self, message: str, exc_info: bool = False):
        """记录CRITICAL级别日志"""
        self.logger.critical(message, exc_info=exc_info)
