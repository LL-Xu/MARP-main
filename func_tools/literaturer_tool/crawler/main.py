"""
Main entry point for the crawler package
Supports literature crawling and structured data mining
"""
import argparse
import sys
import logging
import json
import re
from pathlib import Path
from typing import List

from .utils import CrawlerConfig, load_config, CrawlerLogger, KeywordPromptsLoader
from .crawlers import ElsevierCrawler, NatureCrawler, WileyCrawler
from .processors import MistralProcessor


def setup_logging(work_dir: Path, log_level: str = "INFO") -> None:
    """Setup logging configuration"""
    log_dir = work_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    
    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_dir / "crawler_main.log"),
            logging.StreamHandler()
        ]
    )


def _merge_sources_for_keyword(keyword: str, config: CrawlerConfig, logger: logging.Logger) -> None:
    """
    Merge all source-specific databases for a keyword into a single merged file
    
    Args:
        keyword: The search keyword
        config: Configuration object
        logger: Logger instance
    """
    # Sanitize keyword for filename
    safe_keyword = re.sub(r'[^\w\s-]', '', keyword).strip().lower()
    safe_keyword = re.sub(r'[-\s]+', '_', safe_keyword)
    
    database_dir = config.work_dir / config.database_dir
    sources = ['elsevier', 'nature', 'wiley']
    
    # Collect all data from source-specific files
    all_data = []
    sources_found = []
    
    for source in sources:
        source_file = database_dir / f"{safe_keyword}_{source}_literature_db.json"
        if source_file.exists():
            try:
                with open(source_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    all_data.extend(data)
                    sources_found.append(source)
                    logger.info(f"  ✓ Loaded {len(data)} records from {source}")
            except Exception as e:
                logger.warning(f"  ✗ Could not load {source} data: {e}")
    
    if not all_data:
        logger.warning(f"No source data found for keyword '{keyword}', skipping merge")
        return
    
    # Deduplicate by DOI across all sources
    merged_dois = {}
    for item in all_data:
        doi = item.get('doi')
        if doi:
            # Keep the latest version (last one wins)
            merged_dois[doi] = item
    
    merged_database = list(merged_dois.values())
    
    # Save merged file
    merged_filename = f"{safe_keyword}_merged_literature_db.json"
    merged_filepath = database_dir / merged_filename
    
    try:
        with open(merged_filepath, 'w', encoding='utf-8') as f:
            json.dump(merged_database, f, indent=2, ensure_ascii=False)
        
        logger.info(f"✓ Merged database saved: {merged_filepath}")
        logger.info(f"  Sources: {', '.join(sources_found)}")
        logger.info(f"  Total records: {len(all_data)} → {len(merged_database)} (after DOI deduplication)")
    except Exception as e:
        logger.error(f"Failed to save merged database: {e}")


def process_crawling(
    keywords: List[str],
    crawler_types: List[str],
    config: CrawlerConfig,
    logger: logging.Logger
) -> None:
    """
    Execute literature crawling process
    
    Args:
        keywords: List of keywords to crawl
        crawler_types: List of crawler types (elsevier, nature, wiley)
        config: Configuration object
        logger: Logger instance
    """
    logger.info("=" * 80)
    logger.info("Starting Literature Crawling Process")
    logger.info(f"Keywords: {', '.join(keywords)}")
    logger.info(f"Crawlers: {', '.join(crawler_types)}")
    logger.info("=" * 80)
    
    for keyword in keywords:
        logger.info(f"\nProcessing keyword: {keyword}")
        
        for crawler_type in crawler_types:
            try:
                if crawler_type == "elsevier":
                    if not config.elsevier_api_key:
                        logger.warning("Elsevier API key not configured, skipping")
                        continue
                    
                    logger.info(f"Crawling from Elsevier for '{keyword}'...")
                    crawler = ElsevierCrawler(config)
                    database = crawler.build_database(keyword, config.max_results)
                    
                    if database:
                        filepath = crawler.save_database(database, keyword)
                        logger.info(f"✓ Elsevier: {len(database)} papers saved to {filepath}")
                    else:
                        logger.warning(f"✗ Elsevier: No papers found for '{keyword}'")
                
                elif crawler_type == "nature":
                    logger.info(f"Crawling from Nature for '{keyword}'...")
                    crawler = NatureCrawler(config)
                    
                    # Build database (search + scrape + convert to unified format)
                    database = crawler.build_database(keyword, config.max_results)
                    
                    if database:
                        filepath = crawler.save_database(database, keyword)
                        logger.info(f"✓ Nature: {len(database)} papers saved to {filepath}")
                    else:
                        logger.warning(f"✗ Nature: No papers found for '{keyword}'")
                
                elif crawler_type == "wiley":
                    logger.info(f"Crawling from Wiley for '{keyword}'...")
                    crawler = WileyCrawler(config)
                    
                    # Build database (search + scrape + convert to unified format)
                    database = crawler.build_database(keyword, config.max_results, pub_type='journal')
                    
                    if database:
                        filepath = crawler.save_database(database, keyword)
                        logger.info(f"✓ Wiley: {len(database)} papers saved to {filepath}")
                    else:
                        logger.warning(f"✗ Wiley: No papers found for '{keyword}'")
                
                else:
                    logger.error(f"Unknown crawler type: {crawler_type}")
            
            except Exception as e:
                logger.error(f"Error crawling {crawler_type} for '{keyword}': {e}", exc_info=True)
        
        # After all crawlers finished for this keyword, merge all sources
        try:
            _merge_sources_for_keyword(keyword, config, logger)
        except Exception as e:
            logger.error(f"Error merging sources for '{keyword}': {e}", exc_info=True)
    
    logger.info("\n" + "=" * 80)
    logger.info("Literature Crawling Process Completed")
    logger.info("=" * 80)


def process_sd_mining(
    kp_loader: KeywordPromptsLoader,
    config: CrawlerConfig,
    logger: logging.Logger
) -> None:
    """
    Execute structured data mining process
    
    Args:
        kp_loader: Keyword prompts loader
        config: Configuration object
        logger: Logger instance
    """
    logger.info("=" * 80)
    logger.info("Starting Structured Data Mining Process")
    logger.info("=" * 80)
    
    # Get keywords and prompts
    keywords = kp_loader.get_keywords()
    
    for keyword in keywords:
        prompt = kp_loader.get_prompt(keyword)
        
        if not prompt:
            logger.warning(f"No prompt found for keyword '{keyword}', skipping")
            continue
        
        try:
            logger.info(f"\nProcessing keyword: {keyword}")
            
            # Create Mistral processor
            processor = MistralProcessor(config)
            
            # Process literature
            results_df = processor.process_literature(
                keyword=keyword,
                prompt_template=prompt,
                name_code="default"
            )
            
            if results_df is not None and not results_df.empty:
                # Save results to CSV and PKL
                processor.database.save_results(
                    keyword=keyword,
                    results_df=results_df,
                    name_code="default",
                    merge=True
                )
                processor.database.clear_checkpoint(keyword, "default")
                logger.info(f"✓ Successfully processed {len(results_df)} papers for '{keyword}'")
            else:
                logger.warning(f"✗ No results for '{keyword}'")
        
        except Exception as e:
            logger.error(f"Error processing '{keyword}': {e}", exc_info=True)
    
    logger.info("\n" + "=" * 80)
    logger.info("Structured Data Mining Process Completed")
    logger.info("=" * 80)


def main():
    """Main function"""
    parser = argparse.ArgumentParser(
        description="Academic Literature Crawler and Structured Data Mining System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Crawl literature from Elsevier
  crawler --kp_filepath keywords_prompts.yaml --processes crawling --crawler elsevier
  
  # Extract structured data
  crawler --kp_filepath keywords_prompts.yaml --processes sd_mining
  
  # Both crawling and mining
  crawler --kp_filepath keywords_prompts.yaml --processes crawling sd_mining --crawler elsevier
  
  # Specify working directory
  crawler --kp_filepath my_config.yaml --processes crawling --work_dir ./results/experiment1
        """
    )
    
    parser.add_argument(
        '--kp_filepath',
        type=str,
        default='keywords_prompts.yaml',
        help='Path to keywords and prompts configuration file (YAML or JSON)'
    )
    
    parser.add_argument(
        '--processes',
        nargs='+',
        choices=['crawling', 'sd_mining'],
        default=['crawling'],
        help='Process(es) to execute: crawling and/or sd_mining'
    )
    
    parser.add_argument(
        '--crawler',
        nargs='+',
        choices=['elsevier', 'nature', 'wiley'],
        default=['elsevier'],
        help='Crawler type(s) to use for literature crawling'
    )
    
    parser.add_argument(
        '--work_dir',
        type=str,
        default='/data/ubuntu/kris/xuxiaorui/llama_dataset/crawler_package/results/overall',  ## changeable
        help='Working directory for storing results'
    )
    
    parser.add_argument(
        '--config',
        type=str,
        default='./config.json',
        help='Path to general configuration file'
    )
    
    parser.add_argument(
        '--log_level',
        type=str,
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Logging level'
    )
    
    args = parser.parse_args()
    
    # Convert paths
    work_dir = Path(args.work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    
    # Setup logging
    setup_logging(work_dir, args.log_level)
    logger = logging.getLogger("crawler.main")
    
    logger.info("=" * 80)
    logger.info("Crawler Package - Academic Literature Mining System")
    logger.info("=" * 80)
    logger.info(f"Version: 2.0.0")
    logger.info(f"Working Directory: {work_dir}")
    logger.info(f"Configuration File: {args.kp_filepath}")
    logger.info(f"Processes: {', '.join(args.processes)}")
    if 'crawling' in args.processes:
        logger.info(f"Crawlers: {', '.join(args.crawler)}")
    logger.info("=" * 80 + "\n")
    
    try:
        # Load keywords and prompts configuration
        logger.info(f"Loading keywords and prompts from {args.kp_filepath}...")
        kp_loader = KeywordPromptsLoader(args.kp_filepath)
        
        # Validate configuration
        is_valid, errors = kp_loader.validate()
        if not is_valid:
            logger.error("Configuration validation failed:")
            for error in errors:
                logger.error(f"  - {error}")
            sys.exit(1)
        
        logger.info(f"✓ Loaded {len(kp_loader.get_keywords())} keywords")
        
        # Load general configuration
        config = load_config(
            config_file=args.config,
            work_dir=str(work_dir),
            log_level=args.log_level
        )
        
        # Validate general configuration
        is_valid, errors = config.validate()
        if not is_valid:
            logger.warning("Configuration warnings:")
            for error in errors:
                logger.warning(f"  - {error}")
        
        # Execute processes
        keywords = kp_loader.get_keywords()
        
        if 'crawling' in args.processes:
            process_crawling(keywords, args.crawler, config, logger)
        
        if 'sd_mining' in args.processes:
            process_sd_mining(kp_loader, config, logger)
        
        logger.info("\n" + "=" * 80)
        logger.info("All processes completed successfully!")
        logger.info("=" * 80)
        
    except FileNotFoundError as e:
        logger.error(f"Configuration file not found: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
