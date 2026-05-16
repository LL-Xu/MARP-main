#!/usr/bin/env python3
"""
Nature 和 Wiley 爬虫使用示例
展示如何使用 Cookie 和 EZProxy 访问付费文章
"""
import json
from pathlib import Path
from crawler.utils.config import CrawlerConfig
from crawler.crawlers import NatureCrawler, WileyCrawler


def example_nature_crawler():
    """Nature 爬虫示例"""
    print("=" * 60)
    print("Nature 爬虫示例")
    print("=" * 60)
    
    # 创建配置
    config = CrawlerConfig(
        work_dir=Path("./results/nature_example"),
        max_results=5,
        log_level="INFO"
    )
    
    # 初始化 Nature 爬虫
    # 方法1: 使用配置文件中的设置
    # config = CrawlerConfig.from_json("config.json")
    # crawler = NatureCrawler(config)
    
    # 方法2: 直接指定 cookie 和 ezproxy
    crawler = NatureCrawler(
        config=config,
        cookie_file="nature_cookies.json",  # 可选
        ezproxy_prefix="http://eproxy.lib.hku.hk"  # 可选
    )
    
    # 检查登录状态
    if crawler.check_login_status():
        print("✓ 已登录，可以访问付费内容")
    else:
        print("✗ 未登录，仅能访问公开内容")
    
    # 搜索文章
    keyword = "machine learning"
    print(f"\n搜索关键词: {keyword}")
    
    article_urls = crawler.search_articles(keyword, max_results=5)
    print(f"找到 {len(article_urls)} 篇文章")
    
    # 获取第一篇文章的元数据
    if article_urls:
        print(f"\n获取第一篇文章详情...")
        article = crawler.get_article_metadata(article_urls[0])
        
        print(f"\n标题: {article.title}")
        print(f"DOI: {article.doi}")
        print(f"作者: {', '.join(article.authors[:3])}...")
        print(f"访问状态: {article.access_status}")
        print(f"使用代理: {article.used_proxy}")
        
        if article.full_text:
            print(f"全文长度: {len(article.full_text)} 字符")
            print(f"\n全文前200字:\n{article.full_text[:200]}...")
        else:
            print("无法获取全文")
    
    # 批量爬取
    print(f"\n批量爬取所有文章...")
    articles = crawler.scrape_articles(article_urls)
    
    # 保存结果
    output_file = config.work_dir / "nature_results.json"
    crawler._save_results(articles, str(output_file))
    print(f"\n结果已保存到: {output_file}")
    
    # 统计
    full_access = sum(1 for a in articles if a.access_status in ['full_access', 'open_access'])
    print(f"\n统计: {full_access}/{len(articles)} 篇文章可全文访问")


def example_wiley_crawler():
    """Wiley 爬虫示例"""
    print("\n" + "=" * 60)
    print("Wiley 爬虫示例")
    print("=" * 60)
    
    # 创建配置
    config = CrawlerConfig(
        work_dir=Path("./results/wiley_example"),
        max_results=5,
        log_level="INFO"
    )
    
    # 初始化 Wiley 爬虫
    crawler = WileyCrawler(
        config=config,
        cookie_file="wiley_cookies.json",  # 可选
        ezproxy_prefix="http://eproxy.lib.hku.hk"  # 可选
    )
    
    # 检查登录状态
    if crawler.check_login_status():
        print("✓ 已登录，可以访问付费内容")
    else:
        print("✗ 未登录，仅能访问公开内容")
    
    # 搜索文章（使用出版物类型过滤）
    keyword = "water splitting"
    print(f"\n搜索关键词: {keyword} (仅期刊文章)")
    
    article_urls = crawler.search_articles(
        keyword, 
        max_results=5,
        pub_type='journal'  # 仅搜索期刊文章
    )
    print(f"找到 {len(article_urls)} 篇期刊文章")
    
    # 获取第一篇文章的元数据
    if article_urls:
        print(f"\n获取第一篇文章详情...")
        article = crawler.get_article_metadata(article_urls[0])
        
        print(f"\n标题: {article.title}")
        print(f"DOI: {article.doi}")
        print(f"作者: {', '.join(article.authors[:3])}...")
        print(f"期刊: {article.journal}")
        print(f"访问状态: {article.access_status}")
        print(f"使用代理: {article.used_proxy}")
        
        if article.full_text:
            print(f"全文长度: {len(article.full_text)} 字符")
            print(f"\n全文前200字:\n{article.full_text[:200]}...")
        else:
            print("无法获取全文")
    
    # 批量爬取
    print(f"\n批量爬取所有文章...")
    articles = crawler.scrape_articles(article_urls)
    
    # 保存结果
    output_file = config.work_dir / "wiley_results.json"
    crawler._save_results(articles, str(output_file))
    print(f"\n结果已保存到: {output_file}")
    
    # 统计
    full_access = sum(1 for a in articles if a.access_status in ['full_access', 'open_access'])
    print(f"\n统计: {full_access}/{len(articles)} 篇文章可全文访问")


def example_with_config_file():
    """使用配置文件的示例"""
    print("\n" + "=" * 60)
    print("使用配置文件示例")
    print("=" * 60)
    
    # 从配置文件加载
    config = CrawlerConfig.from_json("config.json")
    
    # Nature 爬虫（使用配置文件中的设置）
    nature_crawler = NatureCrawler(config)
    
    # Wiley 爬虫（使用配置文件中的设置）
    wiley_crawler = WileyCrawler(config)
    
    # 使用 crawl() 方法一次性完成搜索和爬取
    print("\n使用 Nature 爬虫搜索 'artificial intelligence'...")
    nature_articles = nature_crawler.crawl("artificial intelligence", max_results=3)
    print(f"Nature: 获取 {len(nature_articles)} 篇文章")
    
    print("\n使用 Wiley 爬虫搜索 'water splitting' (仅期刊)...")
    wiley_articles = wiley_crawler.crawl("water splitting", max_results=3, pub_type='journal')
    print(f"Wiley: 获取 {len(wiley_articles)} 篇文章")


def example_save_and_load_cookies():
    """Cookie 保存和加载示例"""
    print("\n" + "=" * 60)
    print("Cookie 保存和加载示例")
    print("=" * 60)
    
    config = CrawlerConfig()
    
    # 创建爬虫
    crawler = NatureCrawler(config)
    
    # 假设你已经通过浏览器登录并导出了 Cookie
    # 可以使用 EditThisCookie 等浏览器扩展导出 JSON 格式的 Cookie
    
    # 加载 Cookie
    crawler.load_cookies("nature_cookies.json")
    
    # 检查登录状态
    if crawler.check_login_status():
        print("✓ Cookie 有效，已登录")
        
        # 保存当前 Cookie（用于后续使用）
        crawler.save_cookies("nature_cookies_backup.json")
        print("✓ Cookie 已备份")
    else:
        print("✗ Cookie 无效或已过期")


if __name__ == "__main__":
    print("Nature 和 Wiley 爬虫使用示例\n")
    print("注意:")
    print("1. 运行前需要配置 Cookie 文件（可选）")
    print("2. Cookie 可通过浏览器扩展如 EditThisCookie 导出")
    print("3. EZProxy 需要有效的机构登录凭证")
    print("4. 不配置 Cookie 和 EZProxy 只能访问开放获取文章\n")
    
    # 运行示例
    try:
        example_nature_crawler()
    except Exception as e:
        print(f"Nature 爬虫示例出错: {e}")
    
    try:
        example_wiley_crawler()
    except Exception as e:
        print(f"Wiley 爬虫示例出错: {e}")
    
    # 如果有配置文件，可以取消注释下面的代码
    # try:
    #     example_with_config_file()
    # except Exception as e:
    #     print(f"配置文件示例出错: {e}")
    
    print("\n" + "=" * 60)
    print("示例完成")
    print("=" * 60)
