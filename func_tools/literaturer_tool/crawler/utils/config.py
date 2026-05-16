"""
配置管理模块
支持环境变量、配置文件和命令行参数的统一管理
"""
import os
import json
from pathlib import Path
from typing import Optional, Dict, Any
from dataclasses import dataclass, field, fields


@dataclass
class CrawlerConfig:
    """爬虫配置类"""
    # API配置
    elsevier_api_key: str = field(default_factory=lambda: os.getenv("ELSEVIER_API_KEY", ""))
    wiley_api_key: str = field(default_factory=lambda: os.getenv("WILEY_API_KEY", ""))
    nature_api_key: str = field(default_factory=lambda: os.getenv("NATURE_API_KEY", ""))
    
    # Nature 爬虫配置
    nature_cookie_file: Optional[str] = None
    nature_ezproxy_prefix: Optional[str] = None  # 例如: "http://eproxy.lib.hku.hk"
    
    # Wiley 爬虫配置
    wiley_cookie_file: Optional[str] = None
    wiley_ezproxy_prefix: Optional[str] = None  # 例如: "http://eproxy.lib.hku.hk"
    
    # Mistral API配置
    mistral_model_name: str = "mistral-large-latest"
    mistral_api_timeout: int = 120
    mistral_max_workers: int = 5
    mistral_env_api_key_prefix: str = "MISTRAL_API_KEY_"
    mistral_api_keys: list = field(default_factory=list)
    
    # 爬取配置
    max_results: int = 50
    page_size: int = 25
    request_timeout: int = 30
    max_retries: int = 3
    retry_delay: int = 2
    rate_limit_calls: int = 10
    rate_limit_period: int = 60
    
    # Mistral重试配置
    mistral_max_retries: int = 3
    mistral_initial_retry_delay: int = 60
    mistral_max_retry_delay: int = 300
    mistral_exponential_base: int = 2
    
    # Mistral速率限制
    mistral_request_delay: int = 10
    mistral_thread_startup_delay: int = 10
    mistral_rate_limit_sleep: int = 60
    
    # 路径配置
    work_dir: Path = field(default_factory=lambda: Path("./"))
    database_dir: str = "database/1_original_literature_database"
    processed_db_subdir: str = "2_mistral_readed_struc_database"
    log_dir: str = "logs"
    checkpoint_dir: str = "checkpoints"
    
    # Mistral处理配置
    mistral_batch_size: int = 10
    mistral_checkpoint_interval: int = 50
    
    # 文本处理配置
    enable_text_cleaning: bool = True
    max_abstract_length: int = 1000
    
    # 日志配置
    log_level: str = "INFO"
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    # 其他配置
    default_keyword: Optional[str] = None
    
    def __post_init__(self):
        """初始化后处理"""
        # 确保路径是Path对象
        if not isinstance(self.work_dir, Path):
            self.work_dir = Path(self.work_dir)
        
        # 创建必要的目录
        self.ensure_directories()
    
    def ensure_directories(self):
        """确保所有必要的目录存在"""
        directories = [
            self.work_dir / self.database_dir,
            self.work_dir / self.log_dir,
            self.work_dir / self.checkpoint_dir,
        ]
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)
    
    @classmethod
    def from_json(cls, filepath: str) -> 'CrawlerConfig':
        """从JSON文件加载配置"""
        with open(filepath, 'r', encoding='utf-8') as f:
            config_dict = json.load(f)
        valid_fields = {f.name for f in fields(cls)}
        filtered_config = {k: v for k, v in config_dict.items() if k in valid_fields}
        
        # 提取Mistral API密钥（支持MISTRAL_API_KEY_1, MISTRAL_API_KEY_2等格式）
        mistral_keys = []
        i = 1
        while True:
            key_name = f"MISTRAL_API_KEY_{i}"
            if key_name in config_dict and config_dict[key_name]:
                mistral_keys.append(config_dict[key_name])
                i += 1
            else:
                break
        if mistral_keys:
            filtered_config["mistral_api_keys"] = mistral_keys
        
        # 兼容旧配置字段
        if "elsevier_api_key" not in filtered_config:
            legacy_key = config_dict.get("api_key")
            if legacy_key:
                filtered_config["elsevier_api_key"] = legacy_key
        if "default_keyword" not in filtered_config:
            legacy_keyword = config_dict.get("keyword")
            if legacy_keyword:
                filtered_config["default_keyword"] = legacy_keyword
        return cls(**filtered_config)
    
    def to_json(self, filepath: str):
        """保存配置到JSON文件"""
        config_dict = self.__dict__.copy()
        # 转换Path对象为字符串
        config_dict['work_dir'] = str(config_dict['work_dir'])
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(config_dict, f, indent=2, ensure_ascii=False)
    
    def validate(self) -> tuple[bool, list[str]]:
        """
        验证配置的有效性
        
        返回:
            (是否有效, 错误消息列表)
        """
        errors = []
        
        # Elsevier配置验证（可选）
        # if not self.elsevier_api_key:
        #     errors.append("Elsevier API密钥未设置")
        
        if self.max_results < 1:
            errors.append("max_results必须大于0")
        
        if self.page_size < 1 or self.page_size > 100:
            errors.append("page_size必须在1-100之间")
        
        if self.request_timeout < 1:
            errors.append("request_timeout必须大于0")
        
        if self.max_retries < 0:
            errors.append("max_retries必须大于等于0")
        
        # Mistral配置验证
        if self.mistral_max_workers < 1:
            errors.append("mistral_max_workers必须大于0")
        
        if self.mistral_api_timeout < 1:
            errors.append("mistral_api_timeout必须大于0")
        
        return len(errors) == 0, errors


def load_config(config_file: Optional[str] = None, **kwargs) -> CrawlerConfig:
    """
    加载配置，优先级：命令行参数 > 配置文件 > 环境变量 > 默认值
    
    参数:
        config_file: 配置文件路径（可选）
        **kwargs: 命令行参数覆盖
    
    返回:
        CrawlerConfig对象
    """
    # 从配置文件加载
    if config_file and os.path.exists(config_file):
        config = CrawlerConfig.from_json(config_file)
    else:
        config = CrawlerConfig()
    
    # 用命令行参数覆盖
    for key, value in kwargs.items():
        if value is None or not hasattr(config, key):
            continue

        if key == "work_dir":
            value = Path(value)

        setattr(config, key, value)

    # 确保工作目录为Path并且相关目录存在
    if not isinstance(config.work_dir, Path):
        config.work_dir = Path(config.work_dir)

    config.ensure_directories()

    return config
