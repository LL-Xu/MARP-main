"""
Keyword and Prompts Loader Module
Load keywords and extraction prompts from YAML or JSON configuration files
"""
import json
import yaml
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import logging


class KeywordPromptsLoader:
    """Load and manage keywords and their extraction prompts from configuration files"""
    
    def __init__(self, filepath: str):
        """
        Initialize the loader
        
        Args:
            filepath: Path to the configuration file (YAML or JSON)
        """
        self.filepath = Path(filepath)
        self.logger = logging.getLogger(self.__class__.__name__)
        
        if not self.filepath.exists():
            raise FileNotFoundError(f"Configuration file not found: {filepath}")
        
        self.keywords: List[str] = []
        self.prompts: Dict[str, str] = {}
        
        self._load_config()
    
    def _load_config(self) -> None:
        """Load configuration from file"""
        suffix = self.filepath.suffix.lower()
        
        try:
            if suffix in ['.yaml', '.yml']:
                self._load_yaml()
            elif suffix == '.json':
                self._load_json()
            else:
                raise ValueError(f"Unsupported file format: {suffix}. Use .yaml, .yml, or .json")
        except Exception as e:
            self.logger.error(f"Failed to load configuration: {e}")
            raise
    
    def _load_yaml(self) -> None:
        """Load YAML configuration"""
        with open(self.filepath, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
        
        self._parse_data(data)
    
    def _load_json(self) -> None:
        """Load JSON configuration"""
        with open(self.filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        self._parse_data(data)
    
    def _parse_data(self, data: Dict) -> None:
        """
        Parse loaded data
        
        Expected format:
        {
            "keywords": ["keyword1", "keyword2", ...],
            "prompts": {
                "keyword1": "extraction prompt for keyword1",
                "keyword2": "extraction prompt for keyword2",
                ...
            }
        }
        """
        if 'keywords' not in data:
            raise ValueError("Configuration must contain 'keywords' field")
        
        if 'prompts' not in data:
            raise ValueError("Configuration must contain 'prompts' field")
        
        self.keywords = data['keywords']
        self.prompts = data['prompts']
        
        # Validate that all keywords have corresponding prompts
        missing_prompts = [kw for kw in self.keywords if kw not in self.prompts]
        if missing_prompts:
            self.logger.warning(
                f"Keywords without prompts: {', '.join(missing_prompts)}"
            )
        
        self.logger.info(f"Loaded {len(self.keywords)} keywords and {len(self.prompts)} prompts")
    
    def get_keywords(self) -> List[str]:
        """Get list of all keywords"""
        return self.keywords.copy()
    
    def get_prompt(self, keyword: str) -> Optional[str]:
        """
        Get extraction prompt for a specific keyword
        
        Args:
            keyword: The keyword
        
        Returns:
            Extraction prompt string, or None if not found
        """
        return self.prompts.get(keyword)
    
    def get_all_prompts(self) -> Dict[str, str]:
        """Get all prompts as a dictionary"""
        return self.prompts.copy()
    
    def get_keyword_prompt_pairs(self) -> List[Tuple[str, str]]:
        """
        Get list of (keyword, prompt) tuples
        
        Returns:
            List of tuples with (keyword, prompt)
        """
        return [(kw, self.prompts.get(kw, "")) for kw in self.keywords]
    
    def validate(self) -> Tuple[bool, List[str]]:
        """
        Validate the configuration
        
        Returns:
            (is_valid, error_messages)
        """
        errors = []
        
        if not self.keywords:
            errors.append("No keywords defined")
        
        if not self.prompts:
            errors.append("No prompts defined")
        
        # Check for keywords without prompts
        for keyword in self.keywords:
            if keyword not in self.prompts:
                errors.append(f"Keyword '{keyword}' has no prompt defined")
            elif not self.prompts[keyword] or not self.prompts[keyword].strip():
                errors.append(f"Prompt for keyword '{keyword}' is empty")
        
        # Check for prompts without keywords
        for prompt_key in self.prompts:
            if prompt_key not in self.keywords:
                errors.append(f"Prompt defined for '{prompt_key}' but keyword not in list")
        
        return len(errors) == 0, errors
    
    def __repr__(self) -> str:
        return f"KeywordPromptsLoader(filepath='{self.filepath}', keywords={len(self.keywords)}, prompts={len(self.prompts)})"
