"""
File Management Module
Handles state saving, conversation recording, and other file operations.
"""

import json
import os
from datetime import datetime
from typing import Dict, Any, List


class FileManager:
    """File manager for session data persistence."""

    def __init__(self, session_dir: str):
        """
        Initialize file manager.

        Args:
            session_dir: Session directory path
        """
        self.session_dir = session_dir

    def save_state(self, state_data: Dict[str, Any]):
        """
        Save state data.

        Args:
            state_data: State data dictionary
        """
        state_file = os.path.join(self.session_dir, "agent_state.json")
        try:
            with open(state_file, 'w', encoding='utf-8') as f:
                json.dump(state_data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"State save failed: {e}")

    def save_conversation(self, conversation_history: List[Dict[str, Any]]):
        """
        Save conversation history.

        Args:
            conversation_history: Conversation history list
        """
        conv_file = os.path.join(self.session_dir, "conversation_history.json")
        try:
            with open(conv_file, 'w', encoding='utf-8') as f:
                json.dump(conversation_history, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Conversation history save failed: {e}")

    def save_dialogues(self, dialogue_rounds: List[Dict[str, Any]]):
        """
        Save dialogue rounds.

        Args:
            dialogue_rounds: Dialogue rounds list
        """
        dialogues_file = os.path.join(self.session_dir, "dialogue_rounds.json")
        try:
            with open(dialogues_file, 'w', encoding='utf-8') as f:
                json.dump(dialogue_rounds, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Dialogue rounds save failed: {e}")

    def save_code_files(self, code_files: List[Dict[str, Any]]):
        """
        Save code file records.

        Args:
            code_files: Code file list
        """
        code_file = os.path.join(self.session_dir, "generated_code_files.json")
        try:
            with open(code_file, 'w', encoding='utf-8') as f:
                json.dump(code_files, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Code file record save failed: {e}")

    def save_execution_results(self, execution_results: List[Dict[str, Any]]):
        """
        Save execution results.

        Args:
            execution_results: Execution results list
        """
        results_file = os.path.join(self.session_dir, "execution_results.json")
        try:
            with open(results_file, 'w', encoding='utf-8') as f:
                json.dump(execution_results, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Execution results save failed: {e}")

    def load_state(self) -> Dict[str, Any]:
        """
        Load state data.

        Returns:
            State data dictionary
        """
        state_file = os.path.join(self.session_dir, "agent_state.json")
        if os.path.exists(state_file):
            try:
                with open(state_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"State load failed: {e}")
        return {}

    def load_conversation(self) -> List[Dict[str, Any]]:
        """
        Load conversation history.

        Returns:
            Conversation history list
        """
        conv_file = os.path.join(self.session_dir, "conversation_history.json")
        if os.path.exists(conv_file):
            try:
                with open(conv_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Conversation history load failed: {e}")
        return []

    def load_dialogues(self) -> List[Dict[str, Any]]:
        """
        Load dialogue rounds.

        Returns:
            Dialogue rounds list
        """
        dialogues_file = os.path.join(self.session_dir, "dialogue_rounds.json")
        if os.path.exists(dialogues_file):
            try:
                with open(dialogues_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Dialogue rounds load failed: {e}")
        return []

    def load_code_files(self) -> List[Dict[str, Any]]:
        """
        Load code file records.

        Returns:
            Code file list
        """
        code_file = os.path.join(self.session_dir, "generated_code_files.json")
        if os.path.exists(code_file):
            try:
                with open(code_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Code file record load failed: {e}")
        return []

    def load_execution_results(self) -> List[Dict[str, Any]]:
        """
        Load execution results.

        Returns:
            Execution results list
        """
        results_file = os.path.join(self.session_dir, "execution_results.json")
        if os.path.exists(results_file):
            try:
                with open(results_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Execution results load failed: {e}")
        return []