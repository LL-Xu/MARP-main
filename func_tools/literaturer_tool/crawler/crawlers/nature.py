"""
Nature Literature Crawler
Supports Cookie import and EZProxy proxy access.
"""
import json
import re
import time
import pickle
import os
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict
from urllib.parse import urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry
from bs4 import BeautifulSoup

from ..utils.config import CrawlerConfig
from ..utils.logger import CrawlerLogger
from ..utils.utils import RateLimiter


@dataclass
class NatureArticle:
    """Nature article data class"""
    doi: str
    title: str
    authors: List[str]
    year: Optional[str]
    journal: Optional[str]
    link: str
    abstract: Optional[str] = None
    full_text: Optional[str] = None
    publication_info: Optional[Dict] = None
    access_status: str = "unknown"
    used_proxy: bool = False
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'NatureArticle':
        """Create from dictionary"""
        return cls(**data)
    
    def is_complete(self) -> bool:
        """Check if article data is complete"""
        return self.full_text is not None and len(self.full_text) > 500


class NatureCrawler:
    """Nature literature crawler class (supports Cookie login and EZProxy)"""
    
    BASE_URL = "https://www.nature.com"
    
    def __init__(self, config: CrawlerConfig, 
                 cookie_file: Optional[str] = None,
                 ezproxy_prefix: Optional[str] = None):
        """
        Initialize the crawler.
        
        Args:
            config: Crawler configuration object.
            cookie_file: Cookie file path (optional).
            ezproxy_prefix: EZProxy prefix URL (optional),
                          e.g.: "http://eproxy.lib.hku.hk"
        """
        self.config = config
        self.ezproxy_prefix = ezproxy_prefix or config.nature_ezproxy_prefix
        self.cookie_file = cookie_file or config.nature_cookie_file
        
        self.logger = CrawlerLogger.get_logger(
            "nature_crawler",
            config.work_dir / config.log_dir,
            config.log_level
        )
        
        # Create session
        self.session = self._create_session()
        
        # Rate limiter
        self.rate_limiter = RateLimiter(
            calls=config.rate_limit_calls,
            period=config.rate_limit_period
        )
        
        # SSL verification settings
        self.verify_ssl_for_proxy = False
        
        # Checkpoint management
        self.checkpoint_file = None
        
        # Load cookies
        if self.cookie_file and os.path.exists(self.cookie_file):
            self.load_cookies(self.cookie_file)
        
        self.logger.info("Nature crawler initialization complete")
        if self.ezproxy_prefix:
            self.logger.info(f"EZProxy configured: {self.ezproxy_prefix}")
    
    def _create_session(self) -> requests.Session:
        """Create an HTTP session with retry mechanism."""
        session = requests.Session()
        
        # Configure retry strategy
        retry_strategy = Retry(
            total=self.config.max_retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"]
        )
        
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        
        # Set request headers
        session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
        })
        
        return session
    
    def _get_proxied_url(self, url: str) -> str:
        """Convert a regular URL to an EZProxy proxy URL."""
        if not self.ezproxy_prefix:
            return url
        return f"{self.ezproxy_prefix}/login?url={url}"
    
    def _get_proxied_domain_url(self, url: str) -> str:
        """Convert a URL to EZProxy domain-rewrite format."""
        if not self.ezproxy_prefix:
            return url
        
        parsed = urlparse(url)
        # Replace dots in domain with hyphens and add proxy suffix
        proxy_domain = parsed.netloc.replace('.', '-') + '.eproxy.lib.hku.hk'
        proxied_url = f"https://{proxy_domain}{parsed.path}"
        if parsed.query:
            proxied_url += f"?{parsed.query}"
        
        return proxied_url
    
    def load_cookies(self, cookie_file: str):
        """Load cookies from a file."""
        if not os.path.exists(cookie_file):
            self.logger.error(f"Cookie file does not exist: {cookie_file}")
            return
        
        try:
            if cookie_file.endswith('.json'):
                with open(cookie_file, 'r', encoding='utf-8') as f:
                    cookies = json.load(f)
                
                if isinstance(cookies, list):
                    for cookie in cookies:
                        if isinstance(cookie, dict):
                            domain = cookie.get('domain', '')
                            self.session.cookies.set(
                                cookie.get('name'),
                                cookie.get('value'),
                                domain=domain,
                                path=cookie.get('path', '/')
                            )
                elif isinstance(cookies, dict):
                    for name, value in cookies.items():
                        self.session.cookies.set(name, value, domain='.nature.com')
                        self.session.cookies.set(name, value, domain='.hku.hk')
                        
            elif cookie_file.endswith('.pkl'):
                with open(cookie_file, 'rb') as f:
                    cookies = pickle.load(f)
                    self.session.cookies.update(cookies)
            
            self.logger.info(f"Successfully loaded {len(self.session.cookies)} cookies")
            
        except Exception as e:
            self.logger.error(f"Failed to load cookies: {e}")
    
    def save_cookies(self, cookie_file: str):
        """Save current session cookies to a file."""
        try:
            if cookie_file.endswith('.json'):
                cookies_dict = dict(self.session.cookies)
                with open(cookie_file, 'w', encoding='utf-8') as f:
                    json.dump(cookies_dict, f, indent=2)
            elif cookie_file.endswith('.pkl'):
                with open(cookie_file, 'wb') as f:
                    pickle.dump(self.session.cookies, f)
            
            self.logger.info(f"Cookies saved to: {cookie_file}")
        except Exception as e:
            self.logger.error(f"Failed to save cookies: {e}")
    
    def check_login_status(self) -> bool:
        """Check if logged in."""
        try:
            response = self.session.get(f"{self.BASE_URL}/", timeout=10)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            account_widget = soup.find('a', id='identity-account-widget')
            if account_widget:
                text = account_widget.get_text(strip=True)
                if text and text.lower() != 'log in':
                    self.logger.info(f"Logged in as: {text}")
                    return True
            
            self.logger.info("Currently in guest mode")
            return False
            
        except Exception as e:
            self.logger.error(f"Failed to check login status: {e}")
            return False
    
    def search_articles(self, keyword: str, year: Optional[str] = None, 
                       max_results: int = None) -> List[str]:
        """
        Search articles and return a list of article URLs.
        
        Args:
            keyword: Search keyword (supports OR-separated queries; underscores replaced with spaces).
            year: Year filter (optional).
            max_results: Maximum number of results (defaults to config value).
            
        Returns:
            List of article URLs.
        """
        max_results = max_results or self.config.max_results
        
        # Replace underscores with spaces
        search_keyword = keyword.replace('_', ' ')
        
        # If keyword contains OR, split into multiple sub-queries
        if ' OR ' in search_keyword:
            sub_queries = [q.strip() for q in search_keyword.split(' OR ')]
            self.logger.info(f"Detected OR query, splitting into {len(sub_queries)} sub-queries")
            
            all_urls = []
            seen_urls = set()
            results_per_query = max(max_results // len(sub_queries), 5)
            
            for sub_query in sub_queries:
                self.logger.info(f"Sub-query: {sub_query}")
                sub_urls = self._search_single_query(sub_query, year, results_per_query)
                
                # Deduplicate
                for url in sub_urls:
                    if url not in seen_urls:
                        all_urls.append(url)
                        seen_urls.add(url)
            
            all_urls = all_urls[:max_results]
            self.logger.info(f"Total {len(all_urls)} unique articles after merging")
            return all_urls
        else:
            return self._search_single_query(search_keyword, year, max_results)
    
    def _search_single_query(self, keyword: str, year: Optional[str] = None,
                            max_results: int = None) -> List[str]:
        """
        Search article URLs for a single query.
        
        Args:
            keyword: Search keyword (already processed).
            year: Year filter (optional).
            max_results: Maximum number of results.
            
        Returns:
            List of article URLs.
        """
        self.logger.info(f"Search keyword: {keyword}, year: {year}, max results: {max_results}")
        
        search_url = f"{self.BASE_URL}/search"
        params = {'q': keyword, 'order': 'relevance'}
        if year:
            params['date_range'] = year
            
        article_urls = []
        page = 1
        
        while len(article_urls) < max_results:
            params['page'] = page
            self.rate_limiter.wait_if_needed()
            
            try:
                response = self.session.get(
                    search_url, params=params, timeout=self.config.request_timeout
                )
                response.raise_for_status()
                
                soup = BeautifulSoup(response.text, 'html.parser')
                articles = soup.find_all('article')
                
                if not articles:
                    self.logger.warning(f"No articles found on page {page}")
                    break
                
                for article in articles:
                    link = article.find('a', href=re.compile(r'/articles/'))
                    if link and link.get('href'):
                        article_url = urljoin(self.BASE_URL, link['href'])
                        if article_url not in article_urls:
                            article_urls.append(article_url)
                            self.logger.debug(f"Found article: {article_url}")
                        if len(article_urls) >= max_results:
                            break
                
                page += 1
                time.sleep(self.config.retry_delay)
                
            except Exception as e:
                self.logger.error(f"Search error: {e}")
                break
        
        self.logger.info(f"Found {len(article_urls)} articles total")
        return article_urls[:max_results]
    
    def get_article_metadata(self, article_url: str) -> NatureArticle:
        """Get metadata for a single article."""
        soup = None
        used_proxy = False
        
        # Try proxy access first
        if self.ezproxy_prefix:
            proxy_url = self._get_proxied_url(article_url)
            self.logger.info(f"Accessing via proxy: {proxy_url}")
            
            try:
                response = self.session.get(
                    proxy_url, timeout=self.config.request_timeout,
                    verify=self.verify_ssl_for_proxy
                )
                response.raise_for_status()
                soup = BeautifulSoup(response.text, 'html.parser')
                
                if self._is_ezproxy_login_page(soup):
                    self.logger.warning("Proxy returned login page, trying direct access...")
                    soup = None
                elif self._is_paywall_page(soup):
                    self.logger.warning("Proxy access hit paywall, trying direct access...")
                    soup = None
                else:
                    used_proxy = True
                    self.logger.info("Proxy access successful")
            except Exception as e:
                self.logger.warning(f"Proxy access failed: {e}")
                soup = None
        
        # Direct access
        if soup is None:
            self.logger.info(f"Direct access: {article_url}")
            try:
                response = self.session.get(article_url, timeout=self.config.request_timeout)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, 'html.parser')
            except Exception as e:
                self.logger.error(f"Access failed: {e}")
                return NatureArticle(
                    doi="error", title="Fetch failed", authors=[], year=None,
                    journal=None, link=article_url, access_status="error"
                )
        
        try:
            title = self._extract_title(soup)
            doi = self._extract_doi(article_url, soup)
            authors = self._extract_authors(soup)
            abstract = self._extract_abstract(soup)
            publication_info = self._extract_publication_info(soup)
            full_text = self._extract_full_text(soup)
            access_status = self._detect_access_status(soup, full_text)
            
            article = NatureArticle(
                doi=doi, title=title, authors=authors,
                year=publication_info.get('publication_date', '').split('/')[0] if publication_info.get('publication_date') else None,
                journal=publication_info.get('journal'), link=article_url,
                abstract=abstract, full_text=full_text,
                publication_info=publication_info,
                access_status=access_status, used_proxy=used_proxy
            )
            
            self.logger.info(f"Successfully scraped: {title[:50]}... (status: {access_status})")
            return article
            
        except Exception as e:
            self.logger.error(f"Failed to parse article {article_url}: {e}")
            return NatureArticle(
                doi="error", title="Parse failed", authors=[], year=None,
                journal=None, link=article_url, access_status="error"
            )
    
    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract article title."""
        title_tag = soup.find('h1', class_=re.compile(r'title|article-title'))
        if not title_tag:
            title_tag = soup.find('h1')
        return title_tag.get_text(strip=True) if title_tag else "Unknown Title"
    
    def _extract_doi(self, url: str, soup: BeautifulSoup) -> str:
        """Extract DOI."""
        match = re.search(r'/articles/([^/]+)$', url)
        if match:
            return f"10.1038/{match.group(1)}"
        doi_tag = soup.find('meta', {'name': 'citation_doi'})
        if doi_tag:
            return doi_tag.get('content', '')
        return "DOI not found"
    
    def _extract_authors(self, soup: BeautifulSoup) -> List[str]:
        """Extract author list."""
        author_tags = soup.find_all('meta', {'name': 'citation_author'})
        if author_tags:
            return [tag.get('content', '') for tag in author_tags]
        author_list = soup.find('ul', class_=re.compile(r'author'))
        if author_list:
            return [item.get_text(strip=True) for item in author_list.find_all('li')]
        return []
    
    def _extract_abstract(self, soup: BeautifulSoup) -> str:
        """Extract abstract."""
        abstract_section = soup.find('section', {'data-title': 'Abstract'})
        if not abstract_section:
            abstract_section = soup.find('div', id=re.compile(r'abstract', re.I))
        if not abstract_section:
            abstract_section = soup.find('div', class_=re.compile(r'abstract', re.I))
        if abstract_section:
            for heading in abstract_section.find_all(['h2', 'h3']):
                heading.decompose()
            return abstract_section.get_text(strip=True)
        return "Abstract not available"
    
    def _extract_publication_info(self, soup: BeautifulSoup) -> Dict:
        """Extract publication information."""
        info = {}
        journal_tag = soup.find('meta', {'name': 'citation_journal_title'})
        if journal_tag:
            info['journal'] = journal_tag.get('content', '')
        date_tag = soup.find('meta', {'name': 'citation_publication_date'})
        if date_tag:
            info['publication_date'] = date_tag.get('content', '')
        volume_tag = soup.find('meta', {'name': 'citation_volume'})
        if volume_tag:
            info['volume'] = volume_tag.get('content', '')
        return info
    
    def _is_ezproxy_login_page(self, soup: BeautifulSoup) -> bool:
        """Detect if this is an EZProxy login page."""
        title = soup.find('title')
        if title:
            title_text = title.get_text().lower()
            if 'ezproxy' in title_text or 'login' in title_text:
                return True
        page_text = soup.get_text().lower()
        indicators = ['ezproxy @ hku', 'library login', 'institutional login']
        return any(ind in page_text for ind in indicators)
    
    def _is_paywall_page(self, soup: BeautifulSoup) -> bool:
        """Detect if this is a paywall page."""
        indicators = [
            'subscription content', 'access via your institution',
            'buy article', 'subscribe to this journal', 'get nature+'
        ]
        page_text = soup.get_text().lower()
        return any(ind in page_text for ind in indicators)
    
    def _extract_full_text(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract full text content."""
        if self._is_paywall_page(soup):
            return None
        article_body = soup.find('div', class_=re.compile(r'article-body|main-content|body-content'))
        if not article_body:
            article_body = soup.find('article')
        if article_body:
            for script in article_body(['script', 'style', 'nav', 'header', 'footer']):
                script.decompose()
            for paywall_div in article_body.find_all(['div', 'section', 'aside'], 
                class_=re.compile(r'subscription|paywall|access|buy|subscribe', re.I)):
                paywall_div.decompose()
            paragraphs = article_body.find_all('p')
            valid_paragraphs = [p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)]
            if len(valid_paragraphs) > 5:
                full_text = '\n\n'.join(valid_paragraphs)
                if len(full_text) > 500:
                    return full_text
        return None
    
    def _detect_access_status(self, soup: BeautifulSoup, full_text: Optional[str]) -> str:
        """Detect article access status."""
        is_paywall = self._is_paywall_page(soup)
        open_access_badge = soup.find('span', class_=re.compile(r'open-access', re.I))
        is_open_access = open_access_badge is not None
        if is_paywall:
            return 'paywall_blocked'
        if full_text and len(full_text) > 2000:
            return 'open_access' if is_open_access else 'full_access'
        elif full_text and len(full_text) > 500:
            return 'partial_access'
        return 'abstract_only'
    
    def scrape_articles(self, article_urls: List[str], 
                       output_file: Optional[str] = None,
                       completed_articles: List[NatureArticle] = None,
                       processed_urls: set = None,
                       use_checkpoint: bool = True) -> List[NatureArticle]:
        """
        Batch scrape articles with checkpoint support.
        
        Args:
            article_urls: List of article URLs.
            output_file: Output file path (optional).
            completed_articles: Already completed articles (for resumption).
            processed_urls: Already processed URLs (for resumption).
            use_checkpoint: Whether to use checkpointing.
            
        Returns:
            List of NatureArticle objects.
        """
        results = completed_articles if completed_articles is not None else []
        processed = processed_urls if processed_urls is not None else set()
        
        # Filter already processed URLs
        urls_to_process = [url for url in article_urls if url not in processed]
        self.logger.info(f"{len(urls_to_process)} new articles to process (already processed: {len(processed)})")
        
        for i, url in enumerate(urls_to_process, 1):
            self.logger.info(f"Progress: {i}/{len(urls_to_process)}")
            article = self.get_article_metadata(url)
            results.append(article)
            processed.add(url)
            
            if output_file:
                self._save_results(results, output_file)
            if use_checkpoint and i % 10 == 0:
                self._save_checkpoint(results, processed)
            time.sleep(self.config.retry_delay)
        
        if use_checkpoint and urls_to_process:
            self._save_checkpoint(results, processed)
        
        self.logger.info(f"Scraping complete! {len(results)} articles total")
        return results
    
    def _save_results(self, articles: List[NatureArticle], output_file: str):
        """Save results to file."""
        data = [article.to_dict() for article in articles]
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def _load_checkpoint(self, keyword: str) -> tuple:
        """
        Load checkpoint.
        
        Args:
            keyword: Search keyword.
        Returns:
            (List of completed articles, set of processed URLs).
        """
        safe_keyword = re.sub(r'[^\w\s-]', '', keyword).strip().lower()
        safe_keyword = re.sub(r'[-\s]+', '_', safe_keyword)
        self.checkpoint_file = self.config.work_dir / self.config.checkpoint_dir / f"{safe_keyword}_nature_checkpoint.json"
        self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
        
        if self.checkpoint_file.exists():
            try:
                with open(self.checkpoint_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    articles = [NatureArticle.from_dict(item) for item in data.get("articles", [])]
                    processed_urls = set(data.get("processed_urls", []))
                    self.logger.info(f"Loaded {len(articles)} articles from checkpoint")
                    return articles, processed_urls
            except Exception as e:
                self.logger.error(f"Failed to load checkpoint: {e}")
        return [], set()
    
    def _save_checkpoint(self, articles: List[NatureArticle], processed_urls: set):
        """
        Save checkpoint.
        
        Args:
            articles: List of articles.
            processed_urls: Set of processed URLs.
        """
        if self.checkpoint_file is None:
            return
        try:
            data = {
                "articles": [article.to_dict() for article in articles],
                "processed_urls": list(processed_urls),
                "timestamp": time.time()
            }
            with open(self.checkpoint_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self.logger.debug(f"Checkpoint saved: {len(articles)} articles")
        except Exception as e:
            self.logger.error(f"Failed to save checkpoint: {e}")

    def crawl(self, keyword: str, year: Optional[str] = None,
             max_results: int = None) -> List[NatureArticle]:
        """
        Full crawl workflow: search + fetch metadata.
        
        Args:
            keyword: Search keyword.
            year: Year filter.
            max_results: Maximum number of results.
        Returns:
            List of NatureArticle objects.
        """
        article_urls = self.search_articles(keyword, year, max_results)
        if not article_urls:
            self.logger.warning("No articles found")
            return []
        return self.scrape_articles(article_urls)
    
    def build_database(self, keyword: str, max_results: int = None,
                      use_checkpoint: bool = True) -> List[Dict]:
        """
        Build a literature database (unified interface with Elsevier).
        
        Args:
            keyword: Search keyword.
            max_results: Maximum number of results.
            use_checkpoint: Whether to use checkpointing.
        Returns:
            List of standardized literature records.
        """
        self.logger.info(f"Starting database construction, keyword: {keyword}")
        completed_articles, processed_urls = [], set()
        if use_checkpoint:
            completed_articles, processed_urls = self._load_checkpoint(keyword)
        
        article_urls = self.search_articles(keyword, max_results=max_results)
        if not article_urls:
            self.logger.warning("No articles found")
            if completed_articles:
                return self._articles_to_database(completed_articles)
            return []
        
        articles = self.scrape_articles(
            article_urls, completed_articles=completed_articles,
            processed_urls=processed_urls, use_checkpoint=use_checkpoint
        )
        database = self._articles_to_database(articles)
        self.logger.info(f"Database construction complete, {len(database)} articles total")
        return database
    
    def _articles_to_database(self, articles: List[NatureArticle]) -> List[Dict]:
        """Convert article list to standardized database format."""
        database = []
        for article in articles:
            record = article.to_dict()
            database.append({
                'doi': record.get('doi', ''),
                'title': record.get('title', ''),
                'authors': ', '.join(record.get('authors', [])) if isinstance(record.get('authors'), list) else record.get('authors', ''),
                'year': record.get('year', ''),
                'journal': record.get('journal', ''),
                'link': record.get('link', ''),
                'abstract': record.get('abstract', ''),
                'full_text': record.get('full_text', ''),
                'access_status': record.get('access_status', 'unknown'),
                'source': 'nature'
            })
        return database
    
    def save_database(self, database: List[Dict], keyword: str) -> Optional[Path]:
        """
        Save database to file with DOI deduplication merging.
        
        Args:
            database: Database list.
            keyword: Search keyword.
        Returns:
            Saved file path or None.
        """
        safe_keyword = re.sub(r'[^\w\s-]', '', keyword).strip().lower()
        safe_keyword = re.sub(r'[-\s]+', '_', safe_keyword)
        source = 'nature'
        filename = f"{safe_keyword}_{source}_literature_db.json"
        directory = self.config.work_dir / self.config.database_dir
        directory.mkdir(parents=True, exist_ok=True)
        filepath = directory / filename
        
        try:
            existing_data = []
            if filepath.exists():
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        existing_data = json.load(f)
                    self.logger.info(f"Loaded {len(existing_data)} existing records from {filepath}")
                except Exception as e:
                    self.logger.warning(f"Unable to load existing data: {e}")
            
            existing_dois = {item.get('doi'): item for item in existing_data if item.get('doi')}
            new_dois = {item.get('doi'): item for item in database if item.get('doi')}
            existing_dois.update(new_dois)
            merged_database = list(existing_dois.values())
            
            self.logger.info(f"Merged: {len(existing_data)} existing + {len(database)} new = {len(merged_database)} total (deduplicated by DOI)")
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(merged_database, f, indent=2, ensure_ascii=False)
            self.logger.info(f"Database saved to {filepath}")
            return filepath
        except Exception as e:
            self.logger.error(f"Failed to save file: {e}")
            return None
