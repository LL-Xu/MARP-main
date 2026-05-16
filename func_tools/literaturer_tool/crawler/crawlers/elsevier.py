"""
Enhanced Elsevier/ScienceDirect Literature Crawler
Production-grade implementation with comprehensive error handling, retries, rate limiting, and checkpointing.
"""
import argparse
import json
import re
import time
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, asdict
import requests
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry

from ..utils.config import CrawlerConfig, load_config
from ..utils.logger import CrawlerLogger
from ..utils.utils import RateLimiter, retry, CircuitBreaker


@dataclass
class Article:
    """Article data class"""
    doi: str
    title: str
    authors: Optional[str]
    year: str
    journal: Optional[str]
    link: Optional[str]
    abstract: Optional[str] = None
    full_text: Optional[str] = None
    raw_text: Optional[str] = None
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'Article':
        """Create from dictionary"""
        return cls(**data)
    
    def is_complete(self) -> bool:
        """Check if article data is complete"""
        return self.full_text is not None


class ElsevierCrawler:
    """Elsevier literature crawler class"""
    
    BASE_SEARCH_URL = "https://api.elsevier.com/content/search/sciencedirect"
    BASE_ARTICLE_URL = "https://api.elsevier.com/content/article/doi"
    
    def __init__(self, config: CrawlerConfig):
        """
        Initialize the crawler.
        
        Args:
            config: Configuration object.
        """
        self.config = config
        self.logger = CrawlerLogger.get_logger(
            "elsevier_crawler",
            config.work_dir / config.log_dir,
            config.log_level
        )
        
        # Create session with retry mechanism
        self.session = self._create_session()
        
        # Rate limiter
        self.rate_limiter = RateLimiter(
            calls=config.rate_limit_calls,
            period=config.rate_limit_period
        )
        
        # Circuit breaker
        self.circuit_breaker = CircuitBreaker(failure_threshold=5, timeout=60)
        
        # Checkpoint management
        self.checkpoint_file = None
        
        self.logger.info("Elsevier crawler initialization complete")
    
    def _create_session(self) -> requests.Session:
        """
        Create an HTTP session with retry mechanism.
        
        Returns:
            Configured requests.Session object.
        """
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
        
        return session
    
    def _clean_text_content(self, text: str) -> str:
        """
        Deep clean text content.
        
        Args:
            text: Raw text.
        
        Returns:
            Cleaned text.
        """
        if not text or not self.config.enable_text_cleaning:
            return text or ""
        
        # Remove HTTP/HTTPS links
        text = re.sub(r'https?://\S+', '', text)
        
        # Remove Elsevier-specific file references
        patterns = [
            r'\b\d+-s\d\.\d-\w+-\w+\.(pdf|png|jpg|jpeg|gif|svg)\b',
            r'\b(gr\d+|si\d+|fig\d+|main(_\d+)?|mmc\d+|[\w-]+\.(pdf|jpg|jpeg|png|gif|svg|tiff))\b',
            r'\b(pdf|png|jpg|jpeg|gif|svg|tiff)\s+\d+\s+\d+\s+\d+\b',
            r'\b(prod-ucs-content-store-\w+/content/pii/\S+)\b',
            r'\b(IMAGE-\w+|DOWNSAMPLED|PREVIEW|WEB-PDF|MAIN)\b',
            r'https://api\.elsevier\.com/content/object/eid/\S+\?httpAccept=%2A%2F%2A',
            r'\bapplication/pdf\b'
        ]
        
        for pattern in patterns:
            text = re.sub(pattern, '', text, flags=re.IGNORECASE)
        
        # Remove references section
        ref_patterns = [r'References\s\[1\]\s']
        for pattern in ref_patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if match:
                text = text[:match.start()]
                break
        
        # Clean special characters and extra whitespace
        text = re.sub(r'[^\w\s,.;:!?\'\"-]', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        
        return text
    
    def _extract_abstract(self, text: str) -> Optional[str]:
        """
        Extract abstract from text.
        
        Args:
            text: Full text.
        
        Returns:
            Abstract text or None.
        """
        if not text:
            return None
        
        # Find the end position of the abstract
        end_markers = ["Introduction", "INTRODUCTION", "1. Introduction"]
        abstract_end = len(text)
        
        for marker in end_markers:
            pos = text.find(marker)
            if pos != -1:
                abstract_end = min(abstract_end, pos)
        
        # If no marker found, limit maximum length
        if abstract_end == len(text):
            abstract_end = min(len(text), self.config.max_abstract_length)
        
        abstract = text[:abstract_end].strip()
        
        # Remove "Abstract" heading
        abstract = re.sub(r'^\s*Abstract\s*', '', abstract, flags=re.IGNORECASE)
        abstract = re.sub(r'\s+', ' ', abstract).strip()
        
        return abstract if abstract else None
    
    @retry(max_attempts=3, delay=2.0, backoff=2.0, exceptions=(requests.RequestException,))
    def _make_request(self, url: str, params: Dict) -> requests.Response:
        """
        Send an HTTP request (with retry).
        
        Args:
            url: Request URL.
            params: Request parameters.
        
        Returns:
            Response object.
        
        Raises:
            requests.RequestException: If the request fails.
        """
        self.rate_limiter.wait_if_needed()
        
        response = self.session.get(
            url,
            params=params,
            headers={"Accept": "application/json"},
            timeout=self.config.request_timeout
        )
        response.raise_for_status()
        
        return response
    
    def search_page(self, keyword: str, start: int = 0, count: int = 25) -> Optional[Dict]:
        """
        Search a single page of results.
        
        Args:
            keyword: Search keyword.
            start: Start position.
            count: Number of results per page.
        
        Returns:
            Search results dictionary or None.
        """
        params = {
            "query": keyword,
            "apiKey": self.config.elsevier_api_key,
            "count": count,
            "start": start,
            "httpAccept": "application/json",
            "subtype": "AR"  # Research articles only
        }
        
        try:
            response = self._make_request(self.BASE_SEARCH_URL, params)
            self.logger.debug(f"Successfully fetched search results (start={start}, count={count})")
            return response.json()
        
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401:
                key_preview = self.config.elsevier_api_key[:8] + "..." if self.config.elsevier_api_key else "[not set]"
                self.logger.error(f"API key is invalid or expired (key used: {key_preview})")
            elif e.response.status_code == 429:
                self.logger.warning("API rate limit reached, retrying after delay")
            else:
                self.logger.error(f"HTTP error {e.response.status_code}: {e}")
            return None
        
        except requests.RequestException as e:
            self.logger.error(f"Search request failed (start={start}): {e}")
            return None
    
    def get_total_results(self, keyword: str) -> int:
        """
        Get the total number of search results.
        
        Args:
            keyword: Search keyword.
        
        Returns:
            Total number of results.
        """
        data = self.search_page(keyword, start=0, count=1)
        if data and "search-results" in data:
            total = int(data["search-results"].get("opensearch:totalResults", 0))
            self.logger.info(f"Keyword '{keyword}' has {total} results")
            return total
        return 0
    
    def search_articles(self, keyword: str, max_results: Optional[int] = None) -> List[Article]:
        """
        Search for article metadata, supporting complex OR queries via batch processing.
        
        Args:
            keyword: Search keyword (supports OR-separated multiple queries).
            max_results: Maximum number of results (None uses config value).
        
        Returns:
            List of articles.
        """
        # Replace underscores with spaces for better search results
        search_keyword = keyword*1
        keyword = search_keyword.replace('_', ' ')

        # If keyword contains OR, split into multiple sub-queries
        if ' OR ' in keyword:
            sub_queries = [q.strip() for q in keyword.split(' OR ')]
            self.logger.info(f"Detected OR query, splitting into {len(sub_queries)} sub-queries")
            
            all_articles = []
            seen_dois = set()
            
            for sub_query in sub_queries:
                self.logger.info(f"Sub-query: {sub_query}")
                sub_articles = self._search_single_query(sub_query, max_results // len(sub_queries) if max_results else None)
                
                # Deduplicate
                for article in sub_articles:
                    if article.doi not in seen_dois:
                        all_articles.append(article)
                        seen_dois.add(article.doi)
            
            # Limit total results
            if max_results:
                all_articles = all_articles[:max_results]
            
            self.logger.info(f"Total {len(all_articles)} unique articles after merging")
            return all_articles
        else:
            return self._search_single_query(keyword, max_results)
    
    def _search_single_query(self, keyword: str, max_results: Optional[int] = None) -> List[Article]:
        """
        Search article metadata for a single query.
        
        Args:
            keyword: Search keyword.
            max_results: Maximum number of results.
        
        Returns:
            List of articles.
        """

        
        if max_results is None:
            max_results = self.config.max_results
        
        total_results = self.get_total_results(keyword)
        if total_results == 0:
            self.logger.warning(f"No results found for keyword '{keyword}'")
            return []
        
        max_results = min(max_results, total_results)
        articles = []
        page_size = self.config.page_size
        
        self.logger.info(f"Fetching {max_results} search results...")
        
        for start in range(0, max_results, page_size):
            remaining = max_results - start
            current_count = min(page_size, remaining)
            
            self.logger.info(f"Fetching results {start+1}-{start+current_count}/{max_results}")
            
            data = self.search_page(keyword, start=start, count=current_count)
            
            if not data:
                self.logger.warning(f"Failed to fetch page {(start//page_size)+1}, stopping")
                break
            
            entries = data.get("search-results", {}).get("entry", [])
            
            for entry in entries:
                doi = entry.get("prism:doi")
                if doi:
                    article = Article(
                        doi=doi,
                        title=entry.get("dc:title", ""),
                        authors=entry.get("dc:creator"),
                        year=entry.get("prism:coverDate", "")[:4],
                        journal=entry.get("prism:publicationName"),
                        link=entry.get("prism:url")
                    )
                    articles.append(article)
            
            time.sleep(1)  # Avoid sending requests too quickly
            
            if len(articles) >= max_results:
                break
        
        self.logger.info(f"Successfully fetched {len(articles)} article metadata entries")
        return articles[:max_results]
    
    @retry(max_attempts=3, delay=2.0, backoff=2.0, exceptions=(requests.RequestException,))
    def get_full_text(self, doi: str) -> Dict[str, Optional[str]]:
        """
        Get the full text of an article.
        
        Args:
            doi: Article DOI.
        
        Returns:
            Dictionary containing full_text, abstract, and raw_text.
        """
        url = f"{self.BASE_ARTICLE_URL}/{doi}"
        params = {
            "APIKey": self.config.elsevier_api_key,
            "httpAccept": "text/plain"
        }
        
        try:
            self.rate_limiter.wait_if_needed()
            response = self.session.get(url, params=params, timeout=self.config.request_timeout)
            response.raise_for_status()
            
            raw_text = response.text
            cleaned_text = self._clean_text_content(raw_text)
            abstract = self._extract_abstract(cleaned_text)
            
            return {
                "raw_text": raw_text,
                "full_text": cleaned_text,
                "abstract": abstract
            }
        
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                self.logger.warning(f"Full text not available for DOI: {doi}")
            else:
                self.logger.error(f"Failed to fetch full text for DOI {doi}: HTTP {e.response.status_code}")
            return {"raw_text": None, "full_text": None, "abstract": None}
        
        except requests.RequestException as e:
            self.logger.error(f"Failed to fetch full text for DOI {doi}: {e}")
            return {"raw_text": None, "full_text": None, "abstract": None}
    
    def _load_checkpoint(self, keyword: str) -> Tuple[List[Article], set]:
        """
        Load checkpoint.
        
        Args:
            keyword: Search keyword.
        
        Returns:
            (List of completed articles, set of processed DOIs).
        """
        safe_keyword = re.sub(r'[^\w\s-]', '', keyword).strip().lower()
        safe_keyword = re.sub(r'[-\s]+', '_', safe_keyword)
        self.checkpoint_file = self.config.work_dir / self.config.checkpoint_dir / f"{safe_keyword}_checkpoint.json"
        
        if self.checkpoint_file.exists():
            try:
                with open(self.checkpoint_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    articles = [Article.from_dict(item) for item in data.get("articles", [])]
                    processed_dois = set(data.get("processed_dois", []))
                    self.logger.info(f"Loaded {len(articles)} articles from checkpoint")
                    return articles, processed_dois
            except Exception as e:
                self.logger.error(f"Failed to load checkpoint: {e}")
        
        return [], set()
    
    def _save_checkpoint(self, articles: List[Article], processed_dois: set):
        """
        Save checkpoint.
        
        Args:
            articles: List of articles.
            processed_dois: Set of processed DOIs.
        """
        if self.checkpoint_file is None:
            return
        
        try:
            data = {
                "articles": [article.to_dict() for article in articles],
                "processed_dois": list(processed_dois),
                "timestamp": time.time()
            }
            with open(self.checkpoint_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self.logger.debug("Checkpoint saved")
        except Exception as e:
            self.logger.error(f"Failed to save checkpoint: {e}")
    
    def build_database(self, keyword: str, max_results: Optional[int] = None,
                      use_checkpoint: bool = True) -> List[Dict]:
        """
        Build a literature database.
        
        Args:
            keyword: Search keyword.
            max_results: Maximum number of results.
            use_checkpoint: Whether to use checkpointing.
        
        Returns:
            List of literature data dictionaries.
        """
        self.logger.info(f"Starting database construction, keyword: {keyword}")
        
        # Load checkpoint
        completed_articles, processed_dois = [], set()
        if use_checkpoint:
            completed_articles, processed_dois = self._load_checkpoint(keyword)
        
        # Search articles
        articles = self.search_articles(keyword, max_results)
        if not articles:
            self.logger.warning("No search results obtained")
            return [article.to_dict() for article in completed_articles]
        
        # Filter already processed articles
        articles_to_process = [a for a in articles if a.doi not in processed_dois]
        self.logger.info(f"{len(articles_to_process)} new articles to process")
        
        # Fetch full text
        total = len(articles_to_process)
        for i, article in enumerate(articles_to_process, 1):
            self.logger.info(f"Processing article {i}/{total}: {article.title}")
            
            content = self.get_full_text(article.doi)
            article.abstract = content["abstract"]
            article.full_text = content["full_text"]
            article.raw_text = content["raw_text"]
            
            completed_articles.append(article)
            processed_dois.add(article.doi)
            
            # Periodically save checkpoint
            if i % 10 == 0:
                self._save_checkpoint(completed_articles, processed_dois)
            
            time.sleep(self.config.retry_delay)  # Avoid sending requests too quickly
        
        # Final save
        if use_checkpoint:
            self._save_checkpoint(completed_articles, processed_dois)
        
        self.logger.info(f"Database construction complete, {len(completed_articles)} articles total")
        
        return [article.to_dict() for article in completed_articles]
    
    def save_database(self, database: List[Dict], keyword: str) -> Optional[Path]:
        """
        Save database to file, with support for source-specific storage and DOI deduplication merging.
        
        Args:
            database: Database list.
            keyword: Search keyword.
        
        Returns:
            Saved file path or None.
        """
        safe_keyword = re.sub(r'[^\w\s-]', '', keyword).strip().lower()
        safe_keyword = re.sub(r'[-\s]+', '_', safe_keyword)
        
        # Source-specific filename
        source = 'elsevier'
        filename = f"{safe_keyword}_{source}_literature_db.json"
        
        directory = self.config.work_dir / self.config.database_dir
        directory.mkdir(parents=True, exist_ok=True)
        filepath = directory / filename
        
        try:
            # Load existing data if file exists
            existing_data = []
            if filepath.exists():
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        existing_data = json.load(f)
                    self.logger.info(f"Loaded {len(existing_data)} existing records from {filepath}")
                except Exception as e:
                    self.logger.warning(f"Unable to load existing data: {e}")
            
            # Merge by DOI deduplication
            existing_dois = {item.get('doi'): item for item in existing_data if item.get('doi')}
            new_dois = {item.get('doi'): item for item in database if item.get('doi')}
            
            # Update with new data (newer data overwrites older)
            existing_dois.update(new_dois)
            merged_database = list(existing_dois.values())
            
            self.logger.info(f"Merged: {len(existing_data)} existing + {len(database)} new = {len(merged_database)} total (deduplicated by DOI)")
            
            # Save merged data
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(merged_database, f, indent=2, ensure_ascii=False)
            self.logger.info(f"Database saved to {filepath}")
            return filepath
        except Exception as e:
            self.logger.error(f"Failed to save file: {e}")
            return None


def main():
    """Main function"""
    parser = argparse.ArgumentParser(description="Enhanced ScienceDirect Literature Crawler")
    parser.add_argument('--keyword', type=str, required=False, help='Search keyword')
    parser.add_argument('--max_results', type=int, help='Maximum number of results')
    parser.add_argument('--api_key', type=str, help='Elsevier API key')
    parser.add_argument('--config', type=str, default="./structural_data_mining/config.json", help='Configuration file path')
    parser.add_argument('--work_dir', type=str, help='Working directory')
    parser.add_argument('--no_checkpoint', action='store_true', help='Disable checkpointing')
    
    args = parser.parse_args()
    
    # Load configuration
    config = load_config(
        config_file=args.config,
        work_dir=args.work_dir,
        max_results=args.max_results,
        elsevier_api_key=args.api_key
    )
    
    # Validate configuration
    is_valid, errors = config.validate()
    if not is_valid:
        print("Configuration validation failed:")
        for error in errors:
            print(f"  - {error}")
        return

    keyword = args.keyword or config.default_keyword
    if not keyword:
        print("No search keyword provided. Use --keyword argument or set default_keyword/keyword in the config file.")
        return
    
    # Create crawler
    crawler = ElsevierCrawler(config)
    
    # Build database
    database = crawler.build_database(
        keyword,
        use_checkpoint=not args.no_checkpoint
    )
    
    if database:
        print(f"\nSuccessfully built database with {len(database)} articles")
        
        # Display examples
        print("\nDatabase examples:")
        for i, item in enumerate(database[:3], 1):
            print(f"{i}. Title: {item['title']}")
            print(f"   Journal: {item['journal']}")
            print(f"   Authors: {item['authors']}")
            print(f"   Year: {item['year']}")
            abstract = item.get('abstract', '')
            if abstract:
                print(f"   Abstract: {abstract[:100]}...")
            print(f"   Full text length: {len(item.get('full_text', '')) if item.get('full_text') else 0} characters")
            print(f"   DOI: {item['doi']}\n")
        
        # Save database
        crawler.save_database(database, args.keyword)
    else:
        print("Failed to build database")


if __name__ == "__main__":
    main()
