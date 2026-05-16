"""
Mistral Literature Reader - Production Grade (Enhanced Checkpoint)

This module provides a robust, production-ready system for processing academic literature
using the Mistral AI API. Enhanced checkpoint system saves extracted data to enable
fast recovery from interruptions without reprocessing.

Features:
    - Enhanced checkpoint with full extracted data
    - Fast recovery from interruptions
    - Secure API key management
    - Configurable retry logic with exponential backoff
    - Thread-safe concurrent processing
    - Incremental processing to avoid reprocessing
    - Comprehensive logging and monitoring
    - Data validation and integrity checks
    - Graceful shutdown handling
"""

import argparse
import json
import logging
import os
import re
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from queue import Queue
from typing import Dict, List, Optional, Set, Tuple

import pandas as pd
from mistralai import Mistral
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

# Import unified config
from ..utils.config import CrawlerConfig, load_config


class SecureAPIKeyManager:
    """Manages API keys securely from environment variables."""
    
    def __init__(self, config: CrawlerConfig):
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)
        self._keys: List[str] = []
        self._load_keys()
    
    def _load_keys(self) -> None:
        """Load API keys from config file or environment variables."""
        # 首先从配置对象中读取
        if hasattr(self.config, 'mistral_api_keys') and self.config.mistral_api_keys:
            self._keys.extend(self.config.mistral_api_keys)
            self.logger.info(f"Loaded {len(self.config.mistral_api_keys)} API keys from config file")
        
        # 然后从环境变量读取（如果配置文件中没有）
        if not self._keys:
            i = 1
            while True:
                key_var = f"{self.config.mistral_env_api_key_prefix}{i}"
                key = os.environ.get(key_var)
                if not key:
                    break
                self._keys.append(key)
                i += 1
            if self._keys:
                self.logger.info(f"Loaded {len(self._keys)} API keys from environment variables")
        
        if not self._keys:
            raise ValueError(
                f"No API keys found. Please either:\n"
                f"1. Add MISTRAL_API_KEY_1, MISTRAL_API_KEY_2, etc. to config.json, or\n"
                f"2. Set environment variables {self.config.mistral_env_api_key_prefix}1, "
                f"{self.config.mistral_env_api_key_prefix}2, etc."
            )
        
        self.logger.info(f"Loaded {len(self._keys)} API keys")
    
    def get_key(self, index: int) -> str:
        """Get API key by index with rotation."""
        return self._keys[index % len(self._keys)]
    
    def get_key_count(self) -> int:
        """Get the total number of available API keys."""
        return len(self._keys)


class PromptBuilder:
    """Builds prompts for Mistral API."""
    
    @staticmethod
    def build_extraction_prompt(text: str, extraction_keys: str) -> str:
        """
        Build a prompt for extracting structured information from text.
        
        Args:
            text: The source text to extract from
            extraction_keys: Keys/fields to extract
            
        Returns:
            Formatted prompt string
        """
        return f"""Context information is below.
---------------------
{text}
---------------------
Given the context information and not prior knowledge, answer the following queries respectively
and write to a json document with the keys: 
** important: the following queries should be all about the main catalyst/material enphasized in the context. **
{extraction_keys}
** important: answers to the above queries should be all about the main catalyst/material enphasized in the context. **
Important: Return ONLY valid JSON. Do not include any explanatory text outside the JSON structure.
"""


class MistralAPIClient:
    """Wrapper for Mistral API with retry logic and error handling."""
    
    def __init__(self, api_key: str, config: CrawlerConfig):
        self.client = Mistral(api_key=api_key)
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=60),
        retry=retry_if_exception_type((ConnectionError, TimeoutError)),
    )
    def complete(self, prompt: str) -> str:
        """
        Send a completion request to Mistral API.
        
        Args:
            prompt: The prompt to send
            
        Returns:
            Response content as string
            
        Raises:
            Exception: If request fails after retries
        """
        messages = [{"role": "user", "content": prompt}]
        
        try:
            response = self.client.chat.complete(
                model=self.config.mistral_model_name,
                messages=messages,
                response_format={"type": "json_object"},
            )
            return response.choices[0].message.content
        
        except Exception as e:
            error_msg = str(e).lower()
            if "rate limit" in error_msg or "429" in error_msg:
                self.logger.warning(
                    f"Rate limit hit, sleeping for {self.config.mistral_rate_limit_sleep}s"
                )
                time.sleep(self.config.mistral_rate_limit_sleep)
                raise  # Retry via tenacity
            
            self.logger.error(f"API request failed: {e}")
            raise


class DataValidator:
    """Validates data integrity and format."""
    
    @staticmethod
    def validate_json_response(response: str) -> Dict:
        """
        Validate and parse JSON response.
        
        Args:
            response: JSON string to validate
            
        Returns:
            Parsed dictionary
            
        Raises:
            ValueError: If JSON is invalid
        """
        try:
            data = json.loads(response)
            if not isinstance(data, dict):
                raise ValueError("Response must be a JSON object")
            return data
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON response: {e}")
    
    @staticmethod
    def sanitize_filename(text: str) -> str:
        """
        Sanitize text for use in filenames.
        
        Args:
            text: Text to sanitize
            
        Returns:
            Sanitized filename-safe string
        """
        safe = re.sub(r'[^\w\s-]', '', text).strip().lower()
        return re.sub(r'[-\s]+', '_', safe)
    
    @staticmethod
    def validate_doi(doi: str) -> bool:
        """
        Validate DOI format.
        
        Args:
            doi: DOI string to validate
            
        Returns:
            True if valid DOI format
        """
        if not doi or doi == "ND":
            return False
        # Basic DOI pattern: 10.xxxx/yyyy
        pattern = r'^10\.\d{4,9}/[-._;()/:A-Z0-9]+$'
        return bool(re.match(pattern, str(doi), re.IGNORECASE))


class EnhancedCheckpoint:
    """
    Enhanced checkpoint that stores complete extraction results.
    
    This allows for fast recovery from interruptions without reprocessing.
    """
    
    def __init__(self, filepath: Path, logger: logging.Logger):
        self.filepath = filepath
        self.logger = logger
        self.metadata: Dict = {}
        self.results: List[Dict] = []
        self._lock = threading.Lock()
    
    def load(self) -> Tuple[Dict[str, Dict], Set[str]]:
        """
        Load checkpoint from disk.
        
        Returns:
            Tuple of (results_by_doi, processed_dois)
        """
        if not self.filepath.exists():
            self.logger.info(f"No checkpoint found at {self.filepath}")
            return {}, set()
        
        try:
            with open(self.filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            self.metadata = data.get('metadata', {})
            self.results = data.get('results', [])
            
            # Build lookup dictionaries
            results_by_doi = {
                str(r['doi']): r for r in self.results 
                if r.get('doi') and r['doi'] != 'ND'
            }
            processed_dois = set(results_by_doi.keys())
            
            self.logger.info(
                f"Loaded checkpoint: {len(processed_dois)} processed records from {self.filepath}"
            )
            
            return results_by_doi, processed_dois
        
        except Exception as e:
            self.logger.error(f"Failed to load checkpoint from {self.filepath}: {e}")
            return {}, set()
    
    def save(
        self,
        keyword: str,
        name_code: str,
        results: List[Dict],
    ) -> None:
        """
        Save checkpoint to disk with complete results.
        
        Args:
            keyword: Search keyword
            name_code: Name code for identification
            results: List of all processed results
        """
        with self._lock:
            checkpoint_data = {
                'metadata': {
                    'keyword': keyword,
                    'name_code': name_code,
                    'last_updated': time.time(),
                    'total_processed': len(results),
                    'format_version': '2.0',  # Enhanced format
                },
                'results': results
            }
            
            try:
                # Write to temporary file first
                temp_path = self.filepath.with_suffix('.tmp')
                with open(temp_path, 'w', encoding='utf-8') as f:
                    json.dump(checkpoint_data, f, indent=2, ensure_ascii=False)
                
                # Atomic rename
                temp_path.replace(self.filepath)
                
                self.logger.debug(
                    f"Checkpoint saved: {len(results)} records -> {self.filepath}"
                )
            
            except Exception as e:
                self.logger.error(f"Failed to save checkpoint to {self.filepath}: {e}")
                raise


class LiteratureDatabase:
    """Manages literature database operations with enhanced checkpoint support."""
    
    def __init__(self, config: CrawlerConfig):
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)

    def get_checkpoint_path(self, keyword: str, name_code: str = "") -> Path:
        """Return path to checkpoint file for given keyword/code."""
        safe_keyword = DataValidator.sanitize_filename(keyword)
        suffix = f"_{name_code}" if name_code else ""
        checkpoint_dir = self.config.work_dir / self.config.checkpoint_dir
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        return checkpoint_dir / f"{safe_keyword}{suffix}_mistral_checkpoint.json"
    
    def create_checkpoint(self, keyword: str, name_code: str = "") -> EnhancedCheckpoint:
        """Create an EnhancedCheckpoint instance for the given keyword."""
        checkpoint_path = self.get_checkpoint_path(keyword, name_code)
        return EnhancedCheckpoint(checkpoint_path, self.logger)
    
    def get_original_db_path(self, keyword: str) -> Path:
        """Get path to original literature database file (prioritize merged file)."""
        safe_keyword = DataValidator.sanitize_filename(keyword)
        base_dir = self.config.work_dir / self.config.database_dir
        
        # Priority 1: Use merged file if it exists
        merged_path = base_dir / f"{safe_keyword}_merged_literature_db.json"
        if merged_path.exists():
            return merged_path
        
        # Priority 2: Use old format (single source without suffix)
        old_path = base_dir / f"{safe_keyword}_literature_db.json"
        if old_path.exists():
            return old_path
        
        # Priority 3: Try to find any source-specific file
        for source in ['nature', 'elsevier', 'wiley']:
            source_path = base_dir / f"{safe_keyword}_{source}_literature_db.json"
            if source_path.exists():
                return source_path
        
        # Return merged path as default (for error messages)
        return merged_path
    
    def get_processed_db_paths(
        self, keyword: str, name_code: str = ""
    ) -> Tuple[Path, Path]:
        """Get paths to processed database files (CSV and PKL)."""
        safe_keyword = DataValidator.sanitize_filename(keyword)
        suffix = f"_{name_code}" if name_code else ""
        base_dir = self.config.work_dir / self.config.processed_db_subdir
        
        csv_path = base_dir / f"{safe_keyword}{suffix}_mistral_readed.csv"
        pkl_path = base_dir / f"{safe_keyword}{suffix}_mistral_readed.pkl"
        
        return csv_path, pkl_path
    
    def load_original_data(self, keyword: str) -> List[Dict]:
        """
        Load data from original literature database.
        
        Args:
            keyword: Search keyword
            
        Returns:
            List of literature records
            
        Raises:
            FileNotFoundError: If database file doesn't exist
        """
        filepath = self.get_original_db_path(keyword)
        
        if not filepath.exists():
            raise FileNotFoundError(
                f"Original database not found: {filepath}. "
                f"Please ensure the database exists before processing."
            )
        
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            self.logger.info(f"Loaded {len(data)} records from {filepath}")
            return data
        
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in database file {filepath}: {e}")
    
    def save_results(
        self,
        keyword: str,
        results_df: pd.DataFrame,
        name_code: str = "",
        merge: bool = True,
    ) -> None:
        """
        Save processing results to database.
        
        Args:
            keyword: Search keyword
            results_df: Results DataFrame to save
            name_code: Optional name code for file naming
            merge: Whether to merge with existing data
        """
        csv_path, pkl_path = self.get_processed_db_paths(keyword, name_code)
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Merge with existing data if requested
        if merge:
            old_df = None
            
            if csv_path.exists():
                try:
                    old_df = pd.read_csv(csv_path)
                except Exception as e:
                    self.logger.warning(f"Failed to read existing CSV: {e}")
            
            if old_df is None and pkl_path.exists():
                try:
                    old_df = pd.read_pickle(pkl_path)
                except Exception as e:
                    self.logger.warning(f"Failed to read existing PKL: {e}")
            
            if old_df is not None and not old_df.empty:
                combined = pd.concat([old_df, results_df], ignore_index=True)
                
                # Deduplicate by DOI
                if 'doi' in combined.columns:
                    initial_count = len(combined)
                    combined = combined.drop_duplicates(subset=['doi'], keep='last')
                    removed = initial_count - len(combined)
                    if removed > 0:
                        self.logger.info(f"Removed {removed} duplicate DOIs")
                
                results_df = combined
        
        # Save to CSV
        try:
            results_df.to_csv(csv_path, index=False)
            self.logger.info(f"Saved {len(results_df)} records to CSV: {csv_path}")
        except Exception as e:
            self.logger.error(f"Failed to save CSV: {e}")
            raise
        
        # Save to PKL
        try:
            results_df.to_pickle(pkl_path)
            self.logger.info(f"Saved {len(results_df)} records to PKL: {pkl_path}")
        except Exception as e:
            self.logger.error(f"Failed to save PKL: {e}")
            raise


class ProcessingWorker:
    """Worker for processing literature records."""
    
    def __init__(
        self,
        worker_id: int,
        api_client: MistralAPIClient,
        config: CrawlerConfig,
    ):
        self.worker_id = worker_id
        self.api_client = api_client
        self.config = config
        self.logger = logging.getLogger(f"{self.__class__.__name__}-{worker_id}")
        self._shutdown_flag = threading.Event()
    
    def signal_shutdown(self):
        """Signal the worker to shutdown gracefully."""
        self._shutdown_flag.set()
    
    def process_record(
        self,
        record: Dict,
        prompt_template: str,
        all_keys: List[str],
    ) -> Optional[Dict]:
        """
        Process a single literature record.
        
        Args:
            record: Literature record to process
            prompt_template: Template for extraction prompt
            all_keys: All expected keys in result
            
        Returns:
            Processed result dict or None if failed
        """
        if self._shutdown_flag.is_set():
            self.logger.info("Shutdown signal received, stopping processing")
            return None
        
        text = record.get("full_text", "")
        if not text:
            self.logger.warning(f"Empty text for DOI: {record.get('doi', 'unknown')}")
            return None
        
        # Add delay to prevent rate limiting
        time.sleep(self.config.mistral_request_delay)
        
        try:
            prompt = PromptBuilder.build_extraction_prompt(text, prompt_template)
            response = self.api_client.complete(prompt)
            result = DataValidator.validate_json_response(response)
            
            # Add metadata
            metadata = {
                'url': record.get('doi', ''),
                'title': record.get('title', ''),
                'link': record.get('link', ''),
                'doi': record.get('doi', ''),
                'authors': record.get('authors', ''),
                'year': record.get('year', ''),
                'journal': record.get('journal', ''),
                'worker_id': self.worker_id,
                'processed_at': time.time(),  # Add timestamp
            }
            result.update(metadata)
            
            # Ensure all keys are present
            for key in all_keys:
                if key not in result:
                    result[key] = "ND"
            
            # Filter to only expected keys
            result = {k: result[k] for k in all_keys if k in result}
            
            self.logger.debug(f"Successfully processed DOI: {record.get('doi', 'unknown')}")
            return result
        
        except Exception as e:
            self.logger.error(
                f"Failed to process record (DOI: {record.get('doi', 'unknown')}): {e}",
                exc_info=True
            )
            return None


class MistralProcessor:
    """Main orchestrator for literature processing with enhanced checkpoint."""
    
    def __init__(self, config: CrawlerConfig):
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)
        self.key_manager = SecureAPIKeyManager(config)
        self.database = LiteratureDatabase(config)
        self._shutdown_flag = threading.Event()
        self._setup_signal_handlers()
    
    def _setup_signal_handlers(self):
        """Setup handlers for graceful shutdown."""
        def signal_handler(signum, frame):
            self.logger.info(f"Received signal {signum}, initiating graceful shutdown...")
            self._shutdown_flag.set()
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    @staticmethod
    def extract_keys_from_prompt(prompt: str) -> List[str]:
        """
        Extract field keys from prompt template.
        
        Args:
            prompt: Prompt template string
            
        Returns:
            List of extracted keys
        """
        # 支持双引号和单引号格式
        keys = []
        
        # 首先尝试匹配 "key": 格式（JSON风格）
        json_style_keys = re.findall(r'"([^"]+)"\s*:', prompt)
        if json_style_keys:
            keys.extend(json_style_keys)
        
        # 然后尝试匹配单引号 'key' 格式
        if not keys:
            single_quote_keys = re.findall(r"'([^']+)'", prompt)
            keys.extend(single_quote_keys)
        
        # 清理并去重
        cleaned_keys = [k.strip().replace(" ", "_") for k in keys]
        return list(dict.fromkeys(cleaned_keys))  # 保持顺序去重
    
    def process_literature(
        self,
        keyword: str,
        prompt_template: str,
        name_code: str = "",
    ) -> pd.DataFrame:
        """
        Process literature records using Mistral API with enhanced checkpoint.
        
        Args:
            keyword: Search keyword
            prompt_template: Template for extraction
            name_code: Optional name code for output files
            
        Returns:
            DataFrame with processed results
        """
        self.logger.info(f"Starting literature processing for keyword: {keyword}")
        
        # Load original data
        try:
            data = self.database.load_original_data(keyword)
        except FileNotFoundError as e:
            self.logger.error(str(e))
            raise
        
        # Extract keys
        keys = self.extract_keys_from_prompt(prompt_template)
        meta_keys = ['url', 'title', 'link', 'doi', 'authors', 'year', 'journal', 'worker_id', 'processed_at']
        all_keys = keys + meta_keys
        
        # Load checkpoint
        checkpoint = self.database.create_checkpoint(keyword, name_code)
        checkpoint_results, processed_dois = checkpoint.load()
        
        # Convert checkpoint results to list for DataFrame
        existing_results = list(checkpoint_results.values())
        
        self.logger.info(
            f"Checkpoint loaded: {len(processed_dois)} records already processed"
        )
        
        # Filter for incremental processing
        data_to_process = [
            item for item in data
            if str(item.get("doi", "")) not in processed_dois
        ]
        
        if not data_to_process:
            self.logger.info("All records already processed in checkpoint")
            if existing_results:
                # Return existing results as DataFrame
                df = pd.DataFrame(existing_results)
                # Ensure all keys are present
                for key in all_keys:
                    if key not in df.columns:
                        df[key] = "ND"
                return df[all_keys]
            return pd.DataFrame(columns=all_keys)
        
        self.logger.info(
            f"Found {len(data_to_process)} new records to process "
            f"(out of {len(data)} total, {len(processed_dois)} in checkpoint)"
        )
        
        # Process with thread pool
        new_results = self._process_with_threadpool(
            data_to_process,
            prompt_template,
            all_keys,
            keyword,
            name_code,
            existing_results,
            checkpoint,
        )
        
        # Combine checkpoint results with new results
        all_results = existing_results + new_results
        
        if not all_results:
            self.logger.warning("No results available")
            return pd.DataFrame(columns=all_keys)
        
        df = pd.DataFrame(all_results)
        
        # Ensure all keys are present and in correct order
        for key in all_keys:
            if key not in df.columns:
                df[key] = "ND"
        
        df = df[all_keys]
        
        self.logger.info(
            f"Total results: {len(df)} records "
            f"({len(existing_results)} from checkpoint + {len(new_results)} newly processed)"
        )
        
        return df
    
    def _process_with_threadpool(
        self,
        records: List[Dict],
        prompt_template: str,
        all_keys: List[str],
        keyword: str,
        name_code: str,
        existing_results: List[Dict],
        checkpoint: EnhancedCheckpoint,
    ) -> List[Dict]:
        """
        Process records using a thread pool with enhanced checkpoint.
        
        Args:
            records: Records to process
            prompt_template: Prompt template
            all_keys: All expected keys
            keyword: Search keyword
            name_code: Name code
            existing_results: Results from checkpoint
            checkpoint: Checkpoint manager
            
        Returns:
            List of newly processed results
        """
        new_results = []
        all_results = existing_results.copy()  # Start with existing results
        
        checkpoint_interval = max(1, self.config.mistral_checkpoint_interval)
        results_since_last_checkpoint = 0

        def flush_checkpoint() -> None:
            """Save checkpoint with all results."""
            nonlocal results_since_last_checkpoint
            try:
                checkpoint.save(keyword, name_code, all_results)
                results_since_last_checkpoint = 0
                self.logger.info(f"Checkpoint saved: {len(all_results)} total records")
            except Exception as e:
                self.logger.warning(f"Checkpoint save failed: {e}")
        
        max_workers = min(self.config.mistral_max_workers, self.key_manager.get_key_count())
        
        self.logger.info(f"Starting processing with {max_workers} workers")
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Create workers
            workers = []
            for i in range(max_workers):
                api_key = self.key_manager.get_key(i)
                api_client = MistralAPIClient(api_key, self.config)
                worker = ProcessingWorker(i, api_client, self.config)
                workers.append(worker)
            
            # Add startup delay
            time.sleep(self.config.mistral_thread_startup_delay)
            
            # Submit tasks
            future_to_record = {}
            for idx, record in enumerate(records):
                if self._shutdown_flag.is_set():
                    self.logger.info("Shutdown requested, stopping submission")
                    break
                
                worker = workers[idx % max_workers]
                future = executor.submit(
                    worker.process_record,
                    record,
                    prompt_template,
                    all_keys,
                )
                future_to_record[future] = record
            
            # Collect results with progress tracking
            completed = 0
            total = len(future_to_record)
            
            for future in as_completed(future_to_record):
                if self._shutdown_flag.is_set():
                    self.logger.info("Shutdown requested, saving checkpoint and cancelling remaining tasks")
                    flush_checkpoint()  # Save before cancelling
                    for f in future_to_record:
                        f.cancel()
                    break
                
                completed += 1
                
                try:
                    result = future.result(timeout=self.config.mistral_api_timeout)
                    if result:
                        new_results.append(result)
                        all_results.append(result)
                        results_since_last_checkpoint += 1
                        
                        # Checkpoint at intervals
                        if results_since_last_checkpoint >= checkpoint_interval:
                            flush_checkpoint()
                    
                    if completed % 10 == 0:
                        self.logger.info(
                            f"Progress: {completed}/{total} "
                            f"({completed/total*100:.1f}%) - "
                            f"{len(new_results)} newly processed, "
                            f"{len(all_results)} total"
                        )
                
                except Exception as e:
                    record = future_to_record[future]
                    self.logger.error(
                        f"Failed to process record {record.get('doi', 'unknown')}: {e}"
                    )
        
        # Final checkpoint save
        if new_results:
            flush_checkpoint()

        self.logger.info(
            f"Processing complete: {len(new_results)}/{total} new records successful, "
            f"{len(all_results)} total in checkpoint"
        )
        return new_results


def setup_logging(config: CrawlerConfig, keyword: str) -> None:
    """Setup logging configuration."""
    safe_keyword = DataValidator.sanitize_filename(keyword)
    log_file = config.work_dir / config.log_dir / f"mistral_reader_{safe_keyword}.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    
    # Create formatters
    detailed_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    simple_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s'
    )
    
    # File handler (detailed)
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(detailed_formatter)
    
    # Console handler (simpler)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(simple_formatter)
    
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)


def main():
    """Main entry point."""
    # Parse arguments
    parser = argparse.ArgumentParser(
        description='Mistral Literature Reader - Production Grade (Enhanced Checkpoint)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --keyword "polyethylene_upcycling"
  %(prog)s --keyword "solar cells" --name-code "experiment1"
  %(prog)s --keyword "batteries" --max-workers 3

Features:
  - Enhanced checkpoint system saves extracted data
  - Fast recovery from interruptions
  - No need to reprocess after crashes

Environment Variables:
  MISTRAL_API_KEY_1, MISTRAL_API_KEY_2, etc. - API keys for Mistral
        """
    )
    
    parser.add_argument(
        '--keyword',
        type=str,
        required=True,
        help='Keyword for literature search'
    )
    parser.add_argument(
        '--prompt',
        type=str,
        required=True,
        help='Extraction prompt template'
    )
    parser.add_argument(
        '--name-code',
        type=str,
        default="",
        help='Optional code for output file naming'
    )
    parser.add_argument(
        '--max-workers',
        type=int,
        default=5,
        help='Maximum number of concurrent workers'
    )
    parser.add_argument(
        '--log-level',
        type=str,
        default='INFO',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        help='Logging level'
    )
    parser.add_argument(
        '--config',
        type=str,
        default='./config.json',
        help='Configuration file path'
    )
    parser.add_argument(
        '--work-dir',
        type=str,
        help='Working directory'
    )
    
    args = parser.parse_args()
    
    # Setup configuration
    config = load_config(
        config_file=args.config,
        work_dir=args.work_dir,
        mistral_max_workers=args.max_workers,
        log_level=args.log_level
    )
    
    # Setup logging
    setup_logging(config, args.keyword)
    logger = logging.getLogger('main')
    
    try:
        # Log startup info
        logger.info("="*80)
        logger.info("Mistral Literature Reader - Starting (Enhanced Checkpoint)")
        logger.info(f"Keyword: {args.keyword}")
        logger.info(f"Max Workers: {args.max_workers}")
        logger.info(f"Name Code: {args.name_code or 'default'}")
        logger.info("="*80)
        
        # Create processor and process
        processor = MistralProcessor(config)
        results_df = processor.process_literature(
            keyword=args.keyword,
            prompt_template=args.prompt,
            name_code=args.name_code,
        )
        
        # Save results
        if not results_df.empty:
            processor.database.save_results(
                keyword=args.keyword,
                results_df=results_df,
                name_code=args.name_code,
                merge=True,
            )
            logger.info("Processing completed successfully")
        else:
            logger.info("No results to save")
        
        return 0
    
    except KeyboardInterrupt:
        logger.info("Interrupted by user - checkpoint has been saved")
        return 130
    
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        return 1


# Keep backward compatibility
MistralLiteratureReader = MistralProcessor


if __name__ == '__main__':
    sys.exit(main())