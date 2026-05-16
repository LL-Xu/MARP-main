"""
API Client Module
Handles communication with multiple LLM providers.
"""

import requests
import time
from typing import List, Dict, Any


class APIClient:
    """Unified LLM API client supporting multiple providers."""

    # API Configuration
    API_CONFIGS = {
        'deepseek': {
            'base_url': 'https://api.deepseek.com',
            'chat_model': 'deepseek-chat',
            'code_model': 'deepseek-coder',
            'code_reason_model': 'deepseek-reasoner',
            'max_token_chat': 8000,
            'max_reason_token': 64000,
            'max_token_code': 8000
        },
        'azure': {
            'base_url': None,  # Provided by user
            'chat_model': None,  # Provided by user
            'code_model': None,   # Provided by user
            'max_token_chat': 16000,
            'max_token_code': 16000
        },
        'kimi': {
            'base_url': 'https://api.moonshot.cn/v1',
            'chat_model': 'kimi-k2-0905-preview',
            'code_model': 'kimi-k2-0905-preview',
            'max_token_chat': 16000,
            'max_token_code': 16000
        },
        'qwen': {
            'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
            'chat_model': 'qwen3-max',
            'code_model': 'qwen3-coder-plus',
            'max_token_chat': 32000,
            'max_token_code': 64000
        }
    }

    def __init__(self, api_key: str = None, api_base: str = None, provider: str = 'deepseek'):
        """
        Initialize API client.

        Args:
            api_key: API key (optional)
            api_base: API base URL (optional, for custom endpoints like Azure)
            provider: Default provider ('deepseek', 'azure', 'kimi', 'qwen')
        """
        self.default_api_key = api_key
        self.default_api_base = api_base
        self.default_provider = provider

    def call_llm(self, 
                 messages: List[Dict[str, str]],
                 provider: str = None,
                 api_key: str = None,
                 api_base: str = None,
                 temperature: float = 0.7,
                 model: str = None,
                 max_retries: int = 3) -> Dict[str, Any]:
        """
        Call LLM API (for dialogue tasks).

        Args:
            messages: Message list
            provider: Provider ('auto', 'azure', 'deepseek', 'kimi', 'qwen'), defaults to init provider
            api_key: API key (if not provided, uses default)
            api_base: API base URL (optional, for custom endpoints like Azure)
            temperature: Temperature parameter
            model: Model name (optional, uses default if not provided)
            max_retries: Maximum retry count

        Returns:
            API response dictionary
        """
        # Use initialized provider as default
        provider = provider or self.default_provider
        
        # Handle provider='auto' case
        if provider == 'auto':
            provider = 'deepseek'

        # Use provided api_key or default
        api_key = api_key or self.default_api_key
        if not api_key:
            raise ValueError("API key is required")

        # Get configuration
        config = self.API_CONFIGS.get(provider)
        if not config:
            raise ValueError(f"Unsupported provider: {provider}")

        # Determine API base URL
        if api_base:
            base_url = api_base
        elif provider == 'azure':
            base_url = self.default_api_base
            if not base_url:
                raise ValueError("Azure provider requires api_base parameter")
        else:
            base_url = config['base_url']

        # Determine model
        if not model:
            model = config['chat_model']
            if not model and provider == 'azure':
                raise ValueError("Azure provider requires model parameter")
        
        # Get max_tokens from configuration
        max_tokens = config.get('max_token_chat', 8000)

        return self._call_api(
            base_url=base_url,
            api_key=api_key,
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=max_retries
        )

    def call_codellm(self, 
                     messages: List[Dict[str, str]],
                     provider: str = None,
                     api_key: str = None,
                     api_base: str = None,
                     temperature: float = 0.7,
                     model: str = None,
                     max_retries: int = 3) -> Dict[str, Any]:
        """
        Call LLM API (for code generation tasks).

        Args:
            messages: Message list
            provider: Provider ('auto', 'azure', 'deepseek', 'kimi', 'qwen'), defaults to init provider
            api_key: API key (if not provided, uses default)
            api_base: API base URL (optional, for custom endpoints like Azure)
            temperature: Temperature parameter
            model: Model name (optional, uses default if not provided)
            max_retries: Maximum retry count

        Returns:
            API response dictionary
        """
        # Use initialized provider as default
        provider = provider or self.default_provider
        
        # Handle provider='auto' case
        if provider == 'auto':
            provider = 'deepseek'

        # Use provided api_key or default
        api_key = api_key or self.default_api_key
        if not api_key:
            raise ValueError("API key is required")

        # Get configuration
        config = self.API_CONFIGS.get(provider)
        if not config:
            raise ValueError(f"Unsupported provider: {provider}")

        # Determine API base URL
        if api_base:
            base_url = api_base
        elif provider == 'azure':
            base_url = self.default_api_base
            if not base_url:
                raise ValueError("Azure provider requires api_base parameter")
        else:
            base_url = config['base_url']

        # Determine model (using code_model)
        if not model:
            model = config['code_model']
            if not model and provider == 'azure':
                raise ValueError("Azure provider requires model parameter")
        
        # Get max_tokens from configuration
        max_tokens = config.get('max_token_code', 8000)

        return self._call_api(
            base_url=base_url,
            api_key=api_key,
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=max_retries
        )

    def _call_api(self,
                  base_url: str,
                  api_key: str,
                  messages: List[Dict[str, str]],
                  model: str,
                  temperature: float = 0.7,
                  max_tokens: int = 4096,
                  max_retries: int = 3) -> Dict[str, Any]:
        """
        Perform the actual API call.

        Args:
            base_url: API base URL
            api_key: API key
            messages: Message list
            model: Model name
            temperature: Temperature parameter
            max_tokens: Maximum token count
            max_retries: Maximum retry count

        Returns:
            API response dictionary
        """
        url = f"{base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

        data = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }

        for attempt in range(max_retries):
            try:
                response = requests.post(url, headers=headers, json=data, timeout=120)
                response.raise_for_status()

                result = response.json()
                if "choices" not in result or not result["choices"]:
                    raise ValueError("API response format error")

                return result

            except requests.exceptions.RequestException as e:
                if attempt == max_retries - 1:
                    raise e
                print(f"API call failed (attempt {attempt + 1}/{max_retries}): {e}")
                time.sleep(2 ** attempt)  # Exponential backoff

        raise ValueError("API call failed")