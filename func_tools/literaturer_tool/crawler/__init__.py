"""
Crawler Package - Academic Literature Crawler and Structured Data Mining System

A production-grade system for:
1. Crawling academic literature from multiple sources (Elsevier, Nature, Wiley)
2. Extracting structured data using Mistral AI

Example usage:
    # Crawl literature
    crawler --kp_filepath keywords_prompts.yaml --processes crawling --crawler elsevier
    
    # Extract structured data
    crawler --kp_filepath keywords_prompts.yaml --processes sd_mining
    
    # Both crawling and mining
    crawler --kp_filepath keywords_prompts.yaml --processes crawling sd_mining --crawler elsevier
"""

__version__ = "2.0.0"
__author__ = "RobChem Team"

from .utils.config import CrawlerConfig, load_config
from .utils.kp_loader import KeywordPromptsLoader

__all__ = [
    "CrawlerConfig",
    "load_config",
    "KeywordPromptsLoader",
]
