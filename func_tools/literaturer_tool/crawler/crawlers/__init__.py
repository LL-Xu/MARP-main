"""Crawlers module - Literature crawlers for different sources"""

from .elsevier import ElsevierCrawler
from .nature import NatureCrawler
from .wiley import WileyCrawler

__all__ = ["ElsevierCrawler", "NatureCrawler", "WileyCrawler"]
