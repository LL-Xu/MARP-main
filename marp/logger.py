"""
Logging Module
Handles logging and dialogue history compression.
"""

import os
from datetime import datetime
from typing import List, Dict, Any


class Logger:
    """Logger for activity tracking and dialogue compression."""

    def __init__(self, log_dir: str, session_id: str, api_client=None):
        """
        Initialize logger.

        Args:
            log_dir: Log directory
            session_id: Session identifier
            api_client: API client (optional, used for intelligent compression)
        """
        self.log_dir = log_dir
        self.api_client = api_client

        # Log file path
        self.activity_log_path = os.path.join(self.log_dir, "assistant_activity.log")

    def log(self, message: str, msg_type: str = "INFO"):
        """
        Record a log message.

        Args:
            message: Log message
            msg_type: Message type
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_entry = f"[{timestamp}] [{msg_type}] {message}\n"

        try:
            with open(self.activity_log_path, 'a', encoding='utf-8') as f:
                f.write(log_entry)
        except Exception as e:
            print(f"Logging failed: {e}")

    def compress_dialogue_history(self, conversation_histories: List[Dict[str, Any]],
                                max_tokens: int = 127000) -> str:
        """
        Compress discussion records to fit model input length limits.
        Uses API for intelligent compression, ensuring output stays within 500 characters.

        Args:
            conversation_histories: Dialogue message list, each element is a dict
                                   containing 'role' and 'content' fields.
                                   Example: [{'role': 'assistant', 'content': '...'}, 
                                             {'role': 'scientist', 'content': '...'}]
            max_tokens: Maximum token count limit (default 127000, i.e. 90% of 128,000)

        Returns:
            Compressed discussion record string
        """
        if not conversation_histories:
            return "No discussion records available"

        # Estimate token count (rough estimate: 1 Chinese char ≈ 1.5 tokens)
        def estimate_tokens(text: str) -> int:
            return int(len(text) * 1.5)

        # Convert dialogue history to text format
        def format_messages(messages: List[Dict[str, Any]]) -> str:
            formatted = ""
            for i, msg in enumerate(messages):
                role = msg.get('role', 'unknown')
                content = msg.get('content', '')
                role_display = "assistant" if role == 'assistant' else "Scientist" if role == 'scientist' else role
                formatted += f"\n{role_display}: {content}\n"
            return formatted

        # If total token count doesn't exceed limit, return complete record directly
        full_text = format_messages(conversation_histories)

        if estimate_tokens(full_text) <= max_tokens:
            self.log("Dialogue history within token limit, returning complete text", "DEBUG")
            return full_text

        self.log(f"Dialogue history exceeds token limit, starting compression ({len(conversation_histories)} messages)", "DEBUG")

        n = len(conversation_histories)
        
        # Strategy: gradually increase retained recent messages from back to front,
        # find the maximum retention count that fits within the token limit
        for keep_recent in range(1, n + 1):
            # Split into earlier messages (to compress) and recent messages (to keep)
            previous_messages = conversation_histories[0:keep_recent]
            recent_messages = conversation_histories[keep_recent:]
            
            # Format recent messages
            recent_text = format_messages(recent_messages)
            
            # Check if it fits within the token limit

            if estimate_tokens(recent_text) <= max_tokens or keep_recent == n:
                # Found a satisfactory retention count
                self.log(f"Retaining {n - keep_recent} recent messages, compressing first {keep_recent}", "DEBUG")
                
                if len(previous_messages) == 0:
                    # No compression needed, all messages retained
                    return recent_text
                
                # Need to compress earlier messages
                previous_text = format_messages(previous_messages)
                
                if self.api_client is not None:
                    # Use API for intelligent compression
                    self.log("Using API for intelligent compression", "DEBUG")
                    try:
                        compression_prompt = f"""Please compress the following dialogue record to within 500 characters, retaining key information:

Dialogue record:
{previous_text}

Requirements:
1. Compress to within 500 characters
2. Retain all key points and decisions
3. Maintain logical coherence
4. Highlight important technical plans and conclusions
5. Directly output compressed text, no extra descriptions needed

Compressed summary:"""

                        messages = [
                            {"role": "system", "content": "You are a professional text compression assistant, skilled at extracting key information while maintaining logical coherence."},
                            {"role": "user", "content": compression_prompt}
                        ]

                        # Call API for compression
                        response = self.api_client.call_llm(
                            messages=messages,
                            temperature=0.3,
                            max_tokens=2000
                        )
                        compressed_summary = response["choices"][0]["message"]["content"].strip()
                        
                        # Combine compressed summary and recent complete messages
                        compressed = f"[Dialogue history summary - first {keep_recent} messages]:\n{compressed_summary}\n\n"
                        compressed += f"[Last {n - keep_recent} complete messages]:\n{recent_text}"
                        
                        self.log(f"Compression complete, {len(previous_text)} chars compressed to {len(compressed_summary)} chars", "DEBUG")
                        return compressed
                        
                    except Exception as e:
                        self.log(f"API compression failed, falling back to simple truncation: {str(e)}", "WARNING")
                        # Fall back to simple truncation
                        compressed_summary = previous_text[:500] + "..."
                        compressed = f"[Dialogue history summary - first {keep_recent} messages (truncated)]:\n{compressed_summary}\n\n"
                        compressed += f"[Last {n - keep_recent} complete messages]:\n{recent_text}"
                        return compressed
                else:
                    # No API client, use simple truncation
                    self.log("No API client configured, using simple truncation", "DEBUG")
                    compressed_summary = previous_text[:500] + "..."
                    compressed = f"[Dialogue history summary - first {keep_recent} messages (truncated)]:\n{compressed_summary}\n\n"
                    compressed += f"[Last {n - keep_recent} complete messages]:\n{recent_text}"
                    return compressed
        
        # If all messages exceed the limit (should not normally reach here), return only the last message
        self.log("All messages exceed limit, retaining only the last one", "WARNING")
        last_message = conversation_histories[-1]
        role_display = "assistant" if last_message.get('role') == 'assistant' else "Scientist"
        return f"[Only last message retained]:\n{role_display}: {last_message.get('content', '')}"