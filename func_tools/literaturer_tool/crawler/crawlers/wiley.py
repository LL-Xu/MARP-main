"""
Wiley Online Library Literature Crawler
Supports Cookie import, EZProxy proxy access, and publication type filtering.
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
import urllib3

from ..utils.config import CrawlerConfig
from ..utils.logger import CrawlerLogger
from ..utils.utils import RateLimiter


@dataclass
class WileyArticle:
    """Wiley article data class"""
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
    def from_dict(cls, data: Dict) -> 'WileyArticle':
        """Create from dictionary"""
        return cls(**data)
    
    def is_complete(self) -> bool:
        """Check if article data is complete"""
        return self.full_text is not None and len(self.full_text) > 500


class WileyCrawler:
    """Wiley Online Library literature crawler class (supports Cookie login and EZProxy)"""
    
    BASE_URL = "https://onlinelibrary.wiley.com"
    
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
        self.ezproxy_prefix = ezproxy_prefix or config.wiley_ezproxy_prefix
        self.cookie_file = cookie_file or config.wiley_cookie_file
        
        self.logger = CrawlerLogger.get_logger(
            "wiley_crawler",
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
        
        # Initialize session
        self._init_session()
        
        self.logger.info("Wiley crawler initialization complete")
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
        
        # Set full browser request headers
        session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'same-origin',
            'Sec-Ch-Ua': '"Not_A Brand";v="8", "Chromium";v="120"',
            'Cache-Control': 'max-age=0',
        })
        
        return session
    
    def _init_session(self):
        """Initialize session by visiting the homepage to obtain necessary cookies."""
        try:
            if self.ezproxy_prefix:
                # With proxy, only initialize proxy session; do not access Wiley directly
                self._init_proxy_session()
                self.session.headers.update({'Referer': self._get_proxied_domain_url(self.BASE_URL)})
                self.logger.debug(f"Proxy session initialized, obtained {len(self.session.cookies)} cookies")
            else:
                # Without proxy, access Wiley directly
                response = self.session.get(self.BASE_URL, timeout=30, verify=True)
                response.raise_for_status()
                self.session.headers.update({'Referer': self.BASE_URL + '/'})
                self.logger.debug(f"Session initialized, obtained {len(self.session.cookies)} cookies")
            
        except Exception as e:
            self.logger.warning(f"Session initialization failed: {e}")
    
    def _init_proxy_session(self):
        """Initialize EZProxy proxy session."""
        try:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            
            proxy_home = self._get_proxied_domain_url(self.BASE_URL)
            response = self.session.get(
                proxy_home, timeout=30,
                verify=self.verify_ssl_for_proxy, allow_redirects=True
            )
            
            if 'login' in response.url.lower():
                self.logger.info("EZProxy requires login, please ensure cookie file contains valid session")
            else:
                self.logger.info("EZProxy session established")
                
        except Exception as e:
            self.logger.warning(f"EZProxy session initialization failed: {e}")
    
    def _get_proxied_url(self, url: str) -> str:
        """Convert a regular URL to EZProxy proxy URL (login?url= format)."""
        if not self.ezproxy_prefix:
            return url
        return f"{self.ezproxy_prefix}/login?url={url}"
    
    def _get_proxied_domain_url(self, url: str) -> str:
        """
        Convert a URL to EZProxy domain-rewrite format.
        e.g.: https://onlinelibrary.wiley.com/doi/xxx
        -> https://onlinelibrary-wiley-com.eproxy.lib.hku.hk/doi/xxx
        """
        if not self.ezproxy_prefix:
            return url
        parsed = urlparse(url)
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
                            if 'eproxy' in domain.lower() or 'hku' in domain.lower():
                                if not domain.startswith('.'):
                                    domain = '.' + domain.lstrip('.')
                            self.session.cookies.set(
                                cookie.get('name'), cookie.get('value'),
                                domain=domain, path=cookie.get('path', '/')
                            )
                elif isinstance(cookies, dict):
                    for name, value in cookies.items():
                        self.session.cookies.set(name, value, domain='.wiley.com')
                        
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
            
            logout_link = soup.find('a', href=re.compile(r'logout|sign-out', re.I))
            user_info = soup.find('div', class_=re.compile(r'user-info|account', re.I))
            
            if logout_link or user_info:
                self.logger.info("Logged in")
                return True
            
            session_cookies = ['SESSION', 'JSESSIONID', 'user_session']
            for cookie_name in session_cookies:
                if cookie_name in self.session.cookies:
                    self.logger.info(f"Found session cookie: {cookie_name}")
                    return True
            
            self.logger.info("Currently in guest mode")
            return False
            
        except Exception as e:
            self.logger.error(f"Failed to check login status: {e}")
            return False
    
    def search_articles(self, keyword: str, year: Optional[str] = None,
                       max_results: int = None, journal: Optional[str] = None,
                       pub_type: Optional[str] = None) -> List[str]:
        """
        Search articles and return a list of article DOI URLs.
        
        Args:
            keyword: Search keyword (supports OR-separated queries; underscores replaced with spaces).
            year: Year filter (optional).
            max_results: Maximum number of results (defaults to config value).
            journal: Journal SeriesKey filter (optional).
            pub_type: Publication type filter (optional):
                     - 'journal': Journal articles only
                     - 'book': Book chapters only
                     - 'reference': Reference works
            
        Returns:
            List of article DOI URLs.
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
                sub_urls = self._search_single_query(sub_query, year, results_per_query, journal, pub_type)
                
                # Deduplicate
                for url in sub_urls:
                    if url not in seen_urls:
                        all_urls.append(url)
                        seen_urls.add(url)
            
            all_urls = all_urls[:max_results]
            self.logger.info(f"Total {len(all_urls)} unique articles after merging")
            return all_urls
        else:
            return self._search_single_query(search_keyword, year, max_results, journal, pub_type)
    
    def _search_single_query(self, keyword: str, year: Optional[str] = None,
                            max_results: int = None, journal: Optional[str] = None,
                            pub_type: Optional[str] = None) -> List[str]:
        """
        Search article URLs for a single query.
        
        Args:
            keyword: Search keyword (already processed).
            year: Year filter (optional).
            max_results: Maximum number of results.
            journal: Journal SeriesKey filter (optional).
            pub_type: Publication type filter (optional).
            
        Returns:
            List of article DOI URLs.
        """
        self.logger.info(f"Search keyword: {keyword}, year: {year}, journal: {journal}, pub_type: {pub_type}, max results: {max_results}")
        
        # Choose search URL based on whether EZProxy is available
        if self.ezproxy_prefix:
            search_url = self._get_proxied_domain_url(f"{self.BASE_URL}/action/doSearch")
            self.logger.info(f"Using proxy search: {search_url}")
        else:
            search_url = f"{self.BASE_URL}/action/doSearch"
        
        article_urls = []
        page = 1
        
        while len(article_urls) < max_results:
            params = {
                'AllField': keyword,
                'pageSize': 20,
                'startPage': page - 1,
            }
            
            if year:
                params['AfterYear'] = year
                params['BeforeYear'] = year
            if journal:
                params['SeriesKey'] = journal
            if pub_type:
                params['PubType'] = pub_type
            
            self.rate_limiter.wait_if_needed()
            
            # Increase request interval to avoid detection
            if page > 1:
                time.sleep(2)
            
            try:
                # Set Referer
                if self.ezproxy_prefix:
                    referer = self._get_proxied_domain_url(self.BASE_URL)
                else:
                    referer = f'{self.BASE_URL}/action/doSearch' if page > 1 else self.BASE_URL
                
                headers = {'Referer': referer}
                
                # Retry mechanism
                max_retries = 3
                for retry in range(max_retries):
                    try:
                        response = self.session.get(
                            search_url, params=params, headers=headers,
                            timeout=self.config.request_timeout,
                            verify=not self.ezproxy_prefix  # Skip SSL verification when using proxy
                        )
                        
                        if response.status_code == 403:
                            self.logger.warning(f"Received 403 error, retrying after delay ({retry + 1}/{max_retries})...")
                            time.sleep(5 * (retry + 1))
                            continue
                        
                        response.raise_for_status()
                        break
                    except requests.exceptions.HTTPError as e:
                        if retry == max_retries - 1:
                            raise e
                        time.sleep(3)
                
                soup = BeautifulSoup(response.text, 'html.parser')
                
                # Find article links
                article_items = soup.find_all('div', class_=re.compile(r'item__body|search__item|item-info'))
                
                if not article_items:
                    article_items = soup.find_all('li', class_=re.compile(r'search-result|clearfix'))
                
                if not article_items:
                    # Directly find all DOI links
                    all_doi_links = soup.find_all('a', href=re.compile(r'/doi/10\.\d+/'))
                    if all_doi_links:
                        for link in all_doi_links:
                            href = link.get('href', '')
                            if '/doi/10.' in href and '/abs/' not in href:
                                article_url = urljoin(self.BASE_URL, href)
                                article_url = re.sub(r'/(full|abstract|abs|pdf)/', '/doi/', article_url)
                                if article_url not in article_urls:
                                    article_urls.append(article_url)
                                    self.logger.debug(f"Found article: {article_url}")
                                if len(article_urls) >= max_results:
                                    break
                    
                    if not all_doi_links:
                        self.logger.warning(f"No articles found on page {page}")
                        break
                else:
                    for item in article_items:
                        doi_link = item.find('a', href=re.compile(r'/doi/'))
                        if doi_link and doi_link.get('href'):
                            article_url = urljoin(self.BASE_URL, doi_link['href'])
                            if '/doi/' in article_url and article_url not in article_urls:
                                article_urls.append(article_url)
                                self.logger.debug(f"Found article: {article_url}")
                            if len(article_urls) >= max_results:
                                break
                
                # Check if there is a next page
                next_button = soup.find('a', class_=re.compile(r'next|pagination__btn--next'))
                if not next_button or next_button.get('disabled'):
                    break
                
                page += 1
                time.sleep(self.config.retry_delay)
                
            except Exception as e:
                self.logger.error(f"Search error (page {page}): {e}")
                break
        
        self.logger.info(f"Found {len(article_urls)} articles total")
        return article_urls[:max_results]
    
    def get_article_metadata(self, article_url: str) -> WileyArticle:
        """Get metadata for a single article."""
        soup = None
        used_proxy = False
        
        # Try proxy access first
        if self.ezproxy_prefix:
            proxy_url = self._get_proxied_domain_url(article_url)
            self.logger.info(f"Accessing via proxy: {proxy_url}")
            
            try:
                response = self.session.get(
                    proxy_url, timeout=self.config.request_timeout,
                    verify=self.verify_ssl_for_proxy, allow_redirects=True
                )
                
                if response.status_code == 200:
                    soup = BeautifulSoup(response.text, 'html.parser')
                    
                    # Check if there is article content
                    article_body = soup.find('div', class_=re.compile(r'article-body|article__body'))
                    has_content = article_body is not None and len(article_body.find_all('p')) > 5
                    
                    if has_content:
                        used_proxy = True
                        self.logger.info("Proxy access successful")
                    elif self._is_ezproxy_login_page(soup):
                        self.logger.warning("Proxy requires login, trying direct access...")
                        soup = None
                    elif self._is_paywall_page(soup):
                        self.logger.warning("Proxy access hit paywall, trying direct access...")
                        soup = None
                    else:
                        used_proxy = True
                        
            except Exception as e:
                self.logger.warning(f"Proxy access failed: {e}")
                soup = None
            
            # Try login?url= format
            if soup is None:
                proxy_url = self._get_proxied_url(article_url)
                try:
                    response = self.session.get(
                        proxy_url, timeout=self.config.request_timeout,
                        verify=self.verify_ssl_for_proxy, allow_redirects=True
                    )
                    if response.status_code == 200:
                        soup = BeautifulSoup(response.text, 'html.parser')
                        if not self._is_ezproxy_login_page(soup) and not self._is_paywall_page(soup):
                            used_proxy = True
                        else:
                            soup = None
                except Exception as e:
                    self.logger.warning(f"Proxy access failed (login?url=): {e}")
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
                return WileyArticle(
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
            
            article = WileyArticle(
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
            return WileyArticle(
                doi="error", title="Parse failed", authors=[], year=None,
                journal=None, link=article_url, access_status="error"
            )
    
    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract article title."""
        title_tag = soup.find('h1', class_=re.compile(r'citation__title|article-title'))
        if not title_tag:
            title_tag = soup.find('h1')
        if not title_tag:
            meta_title = soup.find('meta', {'name': 'citation_title'})
            if meta_title:
                return meta_title.get('content', 'Unknown Title')
        return title_tag.get_text(strip=True) if title_tag else "Unknown Title"
    
    def _extract_doi(self, url: str, soup: BeautifulSoup) -> str:
        """Extract DOI."""
        match = re.search(r'/doi/(10\.\d+/[^\s]+)', url)
        if match:
            return match.group(1)
        doi_tag = soup.find('meta', {'name': 'citation_doi'})
        if doi_tag:
            return doi_tag.get('content', '')
        return "DOI not found"
    
    def _extract_authors(self, soup: BeautifulSoup) -> List[str]:
        """Extract author list."""
        author_tags = soup.find_all('meta', {'name': 'citation_author'})
        if author_tags:
            return [tag.get('content', '') for tag in author_tags]
        author_list = soup.find('div', class_=re.compile(r'authors|article-header__authors'))
        if author_list:
            author_links = author_list.find_all('a', class_=re.compile(r'author'))
            if author_links:
                return [link.get_text(strip=True) for link in author_links]
        return []
    
    def _extract_abstract(self, soup: BeautifulSoup) -> str:
        """Extract abstract."""
        abstract_section = soup.find('section', class_=re.compile(r'abstract'))
        if not abstract_section:
            abstract_section = soup.find('div', class_=re.compile(r'abstract'))
        if not abstract_section:
            meta_abstract = soup.find('meta', {'name': 'citation_abstract'})
            if meta_abstract:
                return meta_abstract.get('content', 'Abstract not available')
        if abstract_section:
            for heading in abstract_section.find_all(['h2', 'h3', 'h4']):
                heading.decompose()
            return abstract_section.get_text(separator=' ', strip=True)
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
        else:
            online_date_tag = soup.find('meta', {'name': 'citation_online_date'})
            if online_date_tag:
                info['online_date'] = online_date_tag.get('content', '')
        volume_tag = soup.find('meta', {'name': 'citation_volume'})
        if volume_tag:
            info['volume'] = volume_tag.get('content', '')
        issue_tag = soup.find('meta', {'name': 'citation_issue'})
        if issue_tag:
            info['issue'] = issue_tag.get('content', '')
        return info
    
    def _is_ezproxy_login_page(self, soup: BeautifulSoup) -> bool:
        """Detect if this is an EZProxy login page."""
        title = soup.find('title')
        if title:
            title_text = title.get_text().lower().strip()
            if title_text in ['login', 'sign in', 'ezproxy login', 'library login']:
                return True
            if 'wiley' in title_text or 'article' in title_text or 'doi' in title_text:
                return False
        login_form = soup.find('form', {'action': re.compile(r'login|authenticate', re.I)})
        if login_form:
            password_input = login_form.find('input', {'type': 'password'})
            username_input = login_form.find('input', {'type': 'text'})
            if password_input and username_input:
                return True
        return False
    
    def _is_paywall_page(self, soup: BeautifulSoup) -> bool:
        """Detect if this is a paywall page."""
        paywall_indicators = [
            'purchase this article', 'buy this article', 'rent this article',
            'purchase options', 'subscription required to access'
        ]
        page_text = soup.get_text().lower()
        for indicator in paywall_indicators:
            if indicator in page_text:
                article_body = soup.find('div', class_=re.compile(r'article-body|article__body'))
                if article_body and len(article_body.find_all('p')) > 10:
                    return False
                return True
        return False
    
    def _extract_full_text(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract full text content."""
        article_body = soup.find('div', class_=re.compile(r'article-body|article__body'))
        if not article_body:
            article_sections = soup.find_all('section', class_=re.compile(r'article-section'))
            if article_sections:
                article_body = soup.new_tag('div')
                for section in article_sections:
                    article_body.append(section)
        if not article_body:
            article_body = soup.find('main', class_=re.compile(r'content'))
        if article_body:
            for element in article_body(['script', 'style', 'nav', 'header', 'footer', 'aside']):
                element.decompose()
            for ref_section in article_body.find_all(['section', 'div'],
                class_=re.compile(r'references|bibliography', re.I)):
                ref_section.decompose()
            paragraphs = article_body.find_all('p')
            valid_paragraphs = [p.get_text(strip=True) for p in paragraphs 
                              if p.get_text(strip=True) and len(p.get_text(strip=True)) > 20]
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
        if full_text:
            if len(full_text) > 2000:
                return 'open_access' if is_open_access else 'full_access'
            elif len(full_text) > 500:
                return 'partial_access'
        return 'abstract_only'
    
    def scrape_articles(self, article_urls: List[str],
                       output_file: Optional[str] = None,
                       completed_articles: List[WileyArticle] = None,
                       processed_urls: set = None,
                       use_checkpoint: bool = True) -> List[WileyArticle]:
        """Batch scrape articles with checkpoint support."""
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
        
        # Final checkpoint save
        if use_checkpoint and urls_to_process:
            self._save_checkpoint(results, processed)
        
        self.logger.info(f"Scraping complete! {len(results)} articles total")
        return results
    
    def _save_results(self, articles: List[WileyArticle], output_file: str):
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
        self.checkpoint_file = self.config.work_dir / self.config.checkpoint_dir / f"{safe_keyword}_wiley_checkpoint.json"
        
        # Ensure directory exists
        self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
        
        if self.checkpoint_file.exists():
            try:
                with open(self.checkpoint_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    articles = [WileyArticle.from_dict(item) for item in data.get("articles", [])]
                    processed_urls = set(data.get("processed_urls", []))
                    self.logger.info(f"Loaded {len(articles)} articles from checkpoint")
                    return articles, processed_urls
            except Exception as e:
                self.logger.error(f"Failed to load checkpoint: {e}")
        return [], set()
    
    def _save_checkpoint(self, articles: List[WileyArticle], processed_urls: set):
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
             max_results: int = None, pub_type: Optional[str] = None) -> List[WileyArticle]:
        """
        Full crawl workflow: search + fetch metadata.
        
        Args:
            keyword: Search keyword.
            year: Year filter.
            max_results: Maximum number of results.
            pub_type: Publication type ('journal', 'book', 'reference').
        Returns:
            List of WileyArticle objects.
        """
        article_urls = self.search_articles(keyword, year, max_results, pub_type=pub_type)
        if not article_urls:
            self.logger.warning("No articles found")
            return []
        return self.scrape_articles(article_urls)
    
    def build_database(self, keyword: str, max_results: int = None, 
                      pub_type: str = 'journal', use_checkpoint: bool = True) -> List[Dict]:
        """
        Build a literature database (unified interface with Elsevier).
        
        Args:
            keyword: Search keyword.
            max_results: Maximum number of results.
            pub_type: Publication type, defaults to 'journal'.
            use_checkpoint: Whether to use checkpointing.
        Returns:
            List of standardized literature records.
        """
        self.logger.info(f"Starting database construction, keyword: {keyword}")
        completed_articles, processed_urls = [], set()
        if use_checkpoint:
            completed_articles, processed_urls = self._load_checkpoint(keyword)
        
        article_urls = self.search_articles(keyword, max_results=max_results, pub_type=pub_type)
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
    
    def _articles_to_database(self, articles: List[WileyArticle]) -> List[Dict]:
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
                'source': 'wiley'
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
        source = 'wiley'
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
