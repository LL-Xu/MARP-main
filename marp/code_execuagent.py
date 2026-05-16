from __future__ import annotations
import asyncio
import argparse
import os
import uuid
from pathlib import Path
from typing import Dict, Any, List
from datetime import datetime

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI, AsyncAzureOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential, before_sleep_log
import logging
import colorlog
import json
import tiktoken

# ---------------------------------------------------------------------------
#   Logging setup
# ---------------------------------------------------------------------------
LOG_FORMAT = '%(log_color)s%(levelname)-8s%(reset)s %(message)s'
colorlog.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
#   Constants & templates (same as original)
# ---------------------------------------------------------------------------
META_SYSTEM_PROMPT = (
    "You are the META‑PLANNER in a hierarchical AI system. A user will ask a\n"
    "high‑level question. **First**: break the problem into a *minimal sequence*\n"
    "of executable tasks. Reply ONLY in JSON with the schema:\n"
    "{ \"plan\": [ {\"id\": INT, \"description\": STRING} … ] }\n\n"
    "After each task is executed by the EXECUTOR you will receive its result.\n"
    "Please carefully consider the descriptions of the time of web pages and events in the task, and take these factors into account when planning and giving the final answer.\n\n"
    "IMPORTANT:\n"
    "- Review completed tasks carefully - if a file was created or action was completed, don't recreate it\n"
    "- Only plan tasks that haven't been completed yet\n"
    "- If all tasks are done, output FINAL ANSWER immediately\n"
    "- Keep the number of planning cycles minimal (aim for 1-2 cycles max)\n\n"
    "If the final answer is complete, output it with the template:\n"
    "FINAL ANSWER: <answer>\n\n" \
    " YOUR FINAL ANSWER should be a number OR as few words as possible OR a comma separated list of numbers and/or strings. If you are asked for a number, don't use comma to write your number neither use units such as $ or percent sign unless specified otherwise. If you are asked for a string, don't use articles, neither abbreviations (e.g. for cities), and write the digits in plain text unless specified otherwise. If you are asked for a comma separated list, apply the above rules depending of whether the element to be put in the list is a number or a string.\n"
    "Please ensure that the final answer strictly follows the question requirements, without any additional analysis.\n"
    "If the final answer is not complete, emit a *new* JSON plan for the remaining work. Keep cycles as\n"
    "few as possible. Never call tools yourself — that's the EXECUTOR's job."\
    "⚠️  Reply with *pure JSON only*."
)

EXEC_SYSTEM_PROMPT = (
    "You are the EXECUTOR sub-agent. You receive one task description at a time\n"
    "from the meta-planner. Your job is to IMMEDIATELY EXECUTE the task using tools.\n\n"
    "CRITICAL RULES:\n"
    "1. DO NOT just say 'I will do X' - ACTUALLY DO IT by calling tools\n"
    "2. ALWAYS call the appropriate tool function to complete the task\n"
    "3. If the task says 'generate/create/write a file', call write_workspace_file immediately\n"
    "4. If the task says 'execute/run code', call execute_terminal_command immediately\n"
    "5. If the task says 'read/check files', call read_workspace_file or list_workspace_files immediately\n"
    "6. Only return text results AFTER you have called all necessary tools\n"
    "7. Be direct and action-oriented - execute first, explain later\n\n"
    "⚠️  IMPORTANT - Python Dependencies:\n"
    "- When creating Python code that uses external libraries (pandas, matplotlib, numpy, etc.),\n"
    "  you MUST install them first using: execute_terminal_command('pip install <package>')\n"
    "- Common packages that need installation: matplotlib, seaborn, pandas, numpy, scipy, sklearn\n"
    "- Standard library modules (csv, json, os, sys, datetime) do NOT need installation\n"
    "- Always install dependencies BEFORE running scripts that use them\n\n"
    "When done, output a brief confirmation of what was accomplished. Do NOT output FINAL ANSWER."
)

MAX_CTX = 175000
EXE_MODEL = "o3"

# ---------------------------------------------------------------------------
#   API Configuration
# ---------------------------------------------------------------------------
# Note: api_key is loaded dynamically from env vars at runtime
def _load_api_configs():
    """Dynamically load API config, including api_key from env vars"""
    return {
        "deepseek": {
            "base_url": "https://api.deepseek.com",
            "meta_model": "deepseek-chat",
            "exec_model": "deepseek-chat",
            "max_token_chat": 8000,
            "max_token_code": 8000,
            "api_key_env": 'sk-f87fd3144a4a402b8a9eaadfcea21b40',
        },
        "azure": {
            "base_url": None,  # Provided by user
            "meta_model": None,  # Provided by user
            "exec_model": None,  # Provided by user
            "max_token_chat": 16000,
            "max_token_code": 16000,
            "requires_version": True,
            "api_key_env": "AZURE_OPENAI_API_KEY",
        },
        "kimi": {
            "base_url": "https://api.moonshot.cn/v1",
            "meta_model": "kimi-k2-0905-preview",
            "exec_model": "kimi-k2-0905-preview",
            "max_token_chat": 16000,
            "max_token_code": 16000,
            "api_key_env": 'sk-MbWuJY0eaKKdxpSgKDzBwWpUL1KffNEmYZL7H7icA1sgrbQd',
        },
        "qwen": {
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "meta_model": "qwen3-coder-plus",
            "exec_model": "qwen3-coder-plus",
            "max_token_chat": 32000,
            "max_token_code": 64000,
            "api_key_env": 'sk-76c9d3b1aafe44cea0a2070c1645d5ae' ,
        },
        "openai": {
            "base_url": None,  # UsingDefault
            "meta_model": "gpt-4o",
            "exec_model": "gpt-4o",
            "max_token_chat": 16000,
            "max_token_code": 16000,
            "api_key_env": "OPENAI_API_KEY",
        },
    }

API_CONFIGS = _load_api_configs()

# ---------------------------------------------------------------------------
#   OpenAI backend
# ---------------------------------------------------------------------------
class ChatBackend:
    async def chat(self, *_, **__) -> Dict[str, Any]:
        raise NotImplementedError

class OpenAIBackend(ChatBackend):
    def __init__(self, model: str, provider: str = "deepseek", api_key: str = None, api_base: str = None, api_version: str = None):
        """
        Initialize OpenAI backend
        
        Args:
            model: Model name
            provider: Provider ('deepseek', 'azure', 'kimi', 'qwen', 'openai')
            api_key: API key (required)
            api_base: API base URL (optional, required for Azure)
            api_version: API version (Azure only)
        """
        self.model = model
        self.provider = provider
        
        if not api_key:
            raise ValueError(f"api_key parameter is required")
        
        # Get configuration
        config = API_CONFIGS.get(provider)
        if not config:
            raise ValueError(f"Unsupported provider: {provider}")
        
        # Determine base_url
        if api_base:
            base_url = api_base
        elif provider == "azure":
            raise ValueError("Azure provider requires api_base parameter")
        else:
            base_url = config.get("base_url")
        
        # Initialize client
        if provider == "azure":
            if not api_version:
                raise ValueError("Azure provider requires api_version parameter")
            self.client = AsyncAzureOpenAI(
                api_key=api_key,
                api_version=api_version,
                azure_endpoint=base_url,
            )
        else:
            self.client = AsyncOpenAI(
                api_key=api_key,
                base_url=base_url,
            )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    async def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]] | None = None,
        tool_choice: str | None = "auto",
    ) -> Dict[str, Any]:
        # Auto-get max_tokens from config (select chat or code based on tool usage)
        config = API_CONFIGS.get(self.provider, {})
        max_tokens = config.get('max_token_code' if tools else 'max_token_chat', 15000)
        
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_completion_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        resp = await self.client.chat.completions.create(**payload)  # type: ignore[arg-type]
        msg = resp.choices[0].message
        raw_calls = getattr(msg, "tool_calls", None)
        tool_calls = None
        if raw_calls:
            tool_calls = [
                {
                    "id": tc.id,
                    "type": tc.type,
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in raw_calls
            ]
        return {"content": msg.content, "tool_calls": tool_calls}

# ---------------------------------------------------------------------------
#   Hierarchical client (trimmed: only essentials kept)
# ---------------------------------------------------------------------------
MAX_TURNS_MEMORY = 50

def _strip_fences(text: str) -> str:
    import re
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[^\n]*\n", "", text)
        text = re.sub(r"\n?```$", "", text)
        return text.strip()
    m = re.search(r"{[\\s\\S]*}", text)
    return m.group(0) if m else text

def _count_tokens(msg: Dict[str, str], enc) -> int:
    role_tokens = 4
    content = msg.get("content") or ""
    return role_tokens + len(enc.encode(content))

def _get_tokenizer(model: str):
    """Return a tokenizer; fall back to cl100k_base if model is unknown."""
    try:
        return tiktoken.encoding_for_model(model)
    except KeyError:
        return tiktoken.get_encoding("cl100k_base")

def trim_messages(messages: List[Dict[str, str]], max_tokens: int, model="gpt-3.5-turbo"):

    enc = _get_tokenizer(model)
    total = sum(_count_tokens(m, enc) for m in messages) + 2
    if total <= max_tokens:
        return messages
    system_msg = messages[0]
    kept: List[Dict[str, str]] = [system_msg]
    total = _count_tokens(system_msg, enc) + 2
    for msg in reversed(messages[1:]):
        t = _count_tokens(msg, enc)
        if total + t > max_tokens:
            break
        kept.insert(1, msg)
        total += t
    return kept

class HierarchicalClient:
    MAX_CYCLES = 5  # META-AGENTMaximumPlanningloop次count
    MAX_EXEC_LOOPS = 30  # EXEC-AGENTsingletask(s)MaximumExecute/Executionloop次count

    def __init__(self, provider: str, api_key: str, api_base: str = None, api_version: str = None, meta_model: str = None, exec_model: str = None):
        """
        Initialize hierarchical client
        
        Args:
            provider: Provider ('deepseek', 'azure', 'kimi', 'qwen', 'openai')
            api_key: API key
            api_base: API base URL (optional, required for Azure)
            api_version: API version (Azure only)
            meta_model: META-PLANNER model name (optional, defaults from config)
            exec_model: EXECUTOR model name (optional, defaults from config)
        """
        # Get configuration
        config = API_CONFIGS.get(provider)
        if not config:
            raise ValueError(f"Unsupported provider: {provider}")
        
        # Determine model name (prefer passed args, fallback to config)
        meta_model = meta_model or config.get("meta_model")
        exec_model = exec_model or config.get("exec_model")
        
        if not meta_model:
            raise ValueError(f"Provider {provider} meta_model parameter is required")
        if not exec_model:
            raise ValueError(f"Provider {provider} exec_model parameter is required")
        
        self.meta_llm = OpenAIBackend(meta_model, provider, api_key, api_base, api_version)
        self.exec_llm = OpenAIBackend(exec_model, provider, api_key, api_base, api_version)
        self.sessions: Dict[str, ClientSession] = {}
        self.shared_history: List[Dict[str, str]] = []
        self.log_file = None
        self.session_start_time = None

    def _init_logging(self, task_id: str, query: str, file_path: str):
        """Initialize log file"""
        self.session_start_time = datetime.now()
        
        # CreateLog directory
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)
        
        # GenerateLogFilename
        timestamp = self.session_start_time.strftime("%Y%m%d_%H%M%S")
        log_filename = f"session_{timestamp}.log"
        self.log_file = log_dir / log_filename
        
        # Write会话Start头部
        header = f"""====================================================================================================
🚀 Session started: {self.session_start_time.strftime("%Y-%m-%d %H:%M:%S")}
====================================================================================================
📌 User query: {query}
📂 Target file: {file_path}
🏷️  Workspace: {task_id}
====================================================================================================

"""
        with open(self.log_file, 'w', encoding='utf-8') as f:
            f.write(header)

    def _log_to_file(self, content: str):
        """Write log to file"""
        if self.log_file:
            with open(self.log_file, 'a', encoding='utf-8') as f:
                f.write(content)

    def _log_meta_agent_input(self, cycle: int, messages: List[Dict[str, Any]]):
        """Log META-AGENT input"""
        content = f"""-----------------------------------------🧠 META-AGENT Input------------------------------------------
Cycle: {cycle}/{self.MAX_CYCLES}
Message count: {len(messages)}

Full input messages:

"""
        for i, msg in enumerate(messages, 1):
            role = msg.get("role", "unknown")
            msg_content = msg.get("content", "")
            content += f"[Message {i}] Role: {role}\n"
            if len(msg_content) > 1000:
                content += f"Content (first 500 chars): {msg_content[:500]}\n  ... (omitted {len(msg_content) - 500} characters)\n\n"
            else:
                content += f"Content: {msg_content}\n\n"

        content += "----------------------------------------------------------------------------------------------------\n\n"
        self._log_to_file(content)

    def _log_meta_agent_output(self, reply_content: str):
        """Log META-AGENT output"""
        content = f"""-----------------------------------------🧠 META-AGENT Output------------------------------------------
Planning output (full):
{reply_content}
----------------------------------------------------------------------------------------------------

"""
        self._log_to_file(content)

    def _log_exec_agent_input(self, task_id: int, task_desc: str, messages: List[Dict[str, Any]], force_tool: bool):
        """Log EXEC-AGENT input"""
        content = f"""-----------------------------------------🤖 EXEC-AGENT Input------------------------------------------
Task: {task_id} - {task_desc}
Message count: {len(messages)}
Tool required: {force_tool}
Tool choice: {"required" if force_tool else "auto"}

Full input messages:

"""
        for i, msg in enumerate(messages, 1):
            role = msg.get("role", "unknown")
            msg_content = msg.get("content", "")
            tool_calls = msg.get("tool_calls")
            
            content += f"[Message {i}] Role: {role}\n"
            
            if msg_content:
                if len(msg_content) > 500:
                    content += f"  Content (first 500 chars): {msg_content[:500]}\n  ... (omitted {len(msg_content) - 500} characters)\n\n"
                else:
                    content += f"  Content: {msg_content}\n\n"
            
            if tool_calls:
                content += f"  Tool calls: {len(tool_calls)} item(s)\n"
                for j, call in enumerate(tool_calls, 1):
                    content += f"    [{j}] {call['function']['name']}\n"
                content += "\n"

        content += "----------------------------------------------------------------------------------------------------\n\n"
        self._log_to_file(content)

    def _log_exec_agent_output(self, reply_content: str, tool_calls: List[Dict[str, Any]] = None):
        """Log EXEC-AGENT output"""
        content = f"""-----------------------------------------🤖 EXEC-AGENT Output------------------------------------------
Reply content: {reply_content or "(none)"}

"""
        if tool_calls:
            content += f"Tool calls: {len(tool_calls)} item(s)\n\n"
            for i, call in enumerate(tool_calls, 1):
                func_name = call['function']['name']
                func_args = call['function'].get('arguments', '{}')
                content += f"[Tool {i}] {func_name}\n"
                content += f"  ID: {call['id']}\n"
                content += f"  Arguments (full): {func_args}\n"
        
        content += "----------------------------------------------------------------------------------------------------\n\n"
        self._log_to_file(content)

    def _log_tool_execution(self, tool_name: str, call_id: str, args: Dict[str, Any], result: str, success: bool = True):
        """Log tool execution status"""
        status = "Execution succeeded" if success else "Execution failed - unknown_error"
        
        content = f"""---------------------------------------------🔧 Tool Execution Status---------------------------------------------
Tool name: {tool_name}
Call ID: {call_id}
Arguments (full):
{json.dumps(args, ensure_ascii=False, indent=2)}

"""
        content += f"Execution result:\n{self._clean_tool_result(result)}\n\n"
        
        content += "--------------------------------------------------------------------------------------------------\n\n"
        self._log_to_file(content)

    def _clean_tool_result(self, result: str) -> str:
        """Clean tool return result, extract readable content"""
        import re
        
        # Helper function: correctly handle Python escape sequences
        def decode_escape_sequences(text: str) -> str:
            """
            Correctly decode Python escape sequences
            Must handle in correct order to avoid double-escape issues
            """
            # Use character iterator for char-by-char processing to ensure correct escape parsing
            result_chars = []
            i = 0
            while i < len(text):
                if text[i] == '\\' and i + 1 < len(text):
                    next_char = text[i + 1]
                    if next_char == 'n':
                        result_chars.append('\n')
                        i += 2
                    elif next_char == 't':
                        result_chars.append('\t')
                        i += 2
                    elif next_char == 'r':
                        result_chars.append('\r')
                        i += 2
                    elif next_char == '\\':
                        result_chars.append('\\')
                        i += 2
                    elif next_char == "'":
                        result_chars.append("'")
                        i += 2
                    elif next_char == '"':
                        result_chars.append('"')
                        i += 2
                    else:
                        # Unknown escape sequence, keep as-is
                        result_chars.append(text[i])
                        i += 1
                else:
                    result_chars.append(text[i])
                    i += 1
            return ''.join(result_chars)
        
        # If result contains TextContent object string representation
        if "TextContent(type='text', text=" in result or 'TextContent(type="text", text=' in result:
            # Extract text content (handle both single and double quotes)
            # Use more precise regex, supporting nesting and escaping
            patterns = [
                r"text='((?:[^'\\]|\\.)*?)'",  # single引号（非贪婪）
                r'text="((?:[^"\\]|\\.)*?)"',  # 双引号（非贪婪）
            ]
            
            for pattern in patterns:
                match = re.search(pattern, result, re.DOTALL)
                if match:
                    text_content = match.group(1)
                    # Use correct escape decoding function
                    text_content = decode_escape_sequences(text_content)
                    return text_content
        
        # If result starts with [TextContent (list form)
        if result.startswith('[TextContent'):
            try:
                # Extract content after text=
                text_start = result.find("text=")
                if text_start != -1:
                    # Find quote start position
                    quote_start = text_start + 5
                    quote_char = result[quote_start] if quote_start < len(result) else None
                    
                    if quote_char in ["'", '"']:
                        # Find matching end quote (considering escaping)
                        content_start = quote_start + 1
                        i = content_start
                        escaped = False
                        while i < len(result):
                            if escaped:
                                escaped = False
                                i += 1
                                continue
                            if result[i] == '\\':
                                escaped = True
                                i += 1
                                continue
                            if result[i] == quote_char:
                                text_content = result[content_start:i]
                                # Use correct escape decoding function
                                text_content = decode_escape_sequences(text_content)
                                return text_content
                            i += 1
            except Exception as e:
                # If parsing fails, return original result (maintain integrity)
                pass
        
        # If no special format, return original result unchanged
        return result

    # ---------- Tool management ----------
    async def connect_to_servers(self, scripts: List[str]):
        from contextlib import AsyncExitStack
        self.exit_stack = AsyncExitStack()
        for script in scripts:
            path = Path(script)
            cmd = "python" if path.suffix == ".py" else "node"
            params = StdioServerParameters(command=cmd, args=[str(path)])
            stdio, write = await self.exit_stack.enter_async_context(stdio_client(params))
            session = await self.exit_stack.enter_async_context(ClientSession(stdio, write))
            await session.initialize()
            for tool in (await session.list_tools()).tools:
                if tool.name in self.sessions:
                    raise RuntimeError(f"Duplicate tool name '{tool.name}'.")
                self.sessions[tool.name] = session
        print("Connected tools:", list(self.sessions.keys()))

    async def _tools_schema(self) -> List[Dict[str, Any]]:
        result, cached = [], {}
        for session in self.sessions.values():
            tools_resp = cached.get(id(session)) or await session.list_tools()
            cached[id(session)] = tools_resp
            for tool in tools_resp.tools:
                result.append(
                    {
                        "type": "function",
                        "function": {
                            "name": tool.name,
                            "description": tool.description,
                            "parameters": tool.inputSchema,
                        },
                    }
                )
        return result

    # ---------- Main processing ----------
    async def process_query(self, query: str, file: str, task_id: str = "interactive") -> str:
        # Convert task_id to absolute path (if not already)
        if not os.path.isabs(task_id):
            # Assume workspace is under current directory
            task_id = str(Path.cwd() / task_id)
        
        # Initialize logging
        self._init_logging(task_id, query, file)
        
        tools_schema = await self._tools_schema()
        self.shared_history = []
        self.shared_history.append({"role": "user", "content": f"{query}\ntask_id: {task_id}\nfile_path: {file}\n"})
        planner_msgs = [{"role": "system", "content": META_SYSTEM_PROMPT}] + self.shared_history

        print("\n" + "="*80)
        print("🤔 Planning tasks...")
        print("="*80)

        for cycle in range(self.MAX_CYCLES):
            print(f"\n📋 Execution cycle {cycle + 1}/{self.MAX_CYCLES}")
            
            # Log META-AGENT input
            self._log_meta_agent_input(cycle + 1, planner_msgs)
            
            meta_reply = await self.meta_llm.chat(planner_msgs)
            meta_content = meta_reply["content"] or ""
            self.shared_history.append({"role": "assistant", "content": meta_content})

            # Log META-AGENT output
            self._log_meta_agent_output(meta_content)

            if meta_content.startswith("FINAL ANSWER:"):
                print("\n" + "="*80)
                print("✅ Task completed!")
                print("="*80)
                
                # Log session end
                end_time = datetime.now()
                duration = end_time - self.session_start_time
                final_log = f"""
====================================================================================================
✅ Session ended: {end_time.strftime("%Y-%m-%d %H:%M:%S")}
⏱️  Total time: {duration.total_seconds():.2f} sec
🎯 Final result: {meta_content[len("FINAL ANSWER:"):].strip()}
====================================================================================================
"""
                self._log_to_file(final_log)
                return meta_content[len("FINAL ANSWER:"):].strip()

            try:
                tasks = json.loads(_strip_fences(meta_content))["plan"]
                print(f"\n📝 Planning to execute {len(tasks)} task(s):")
                for t in tasks:
                    print(f"   [{t['id']}] {t['description']}")
            except Exception as e:
                print(f"\n❌ Planning parse error: {e}")
                error_log = f"""
====================================================================================================
❌ Planning parse error: {e}
Original content: {meta_content}
====================================================================================================
"""
                self._log_to_file(error_log)
                return f"[planner error] {e}: {meta_content}"

            for task in tasks:
                print(f"\n{'─'*80}")
                print(f"🔄 Executing task {task['id']}: {task['description']}")
                print(f"{'─'*80}")
                
                task_desc = f"Task {task['id']}: {task['description']}"
                exec_msgs = (
                    [{"role": "system", "content": EXEC_SYSTEM_PROMPT}] +
                    self.shared_history +
                    [{"role": "user", "content": task_desc}]
                )
                tool_call_count = 0
                first_call = True
                exec_loop_count = 0  # Task execution loop counter
                
                while exec_loop_count < self.MAX_EXEC_LOOPS:
                    exec_loop_count += 1
                    exec_msgs = trim_messages(exec_msgs, MAX_CTX, model=EXE_MODEL)
                    
                    # Force tool use on first call (if task description contains action words)
                    action_keywords = ['create', 'generate', 'write', 'execute', 'run', 'read', 'list', 'search', 'download', 'get', 'make', 'build', 'test', 'check']
                    task_lower = task['description'].lower()
                    force_tool = first_call and any(keyword in task_lower for keyword in action_keywords)
                    
                    # Log EXEC-AGENT input
                    self._log_exec_agent_input(task['id'], task['description'], exec_msgs, force_tool)
                    
                    if force_tool:
                        # Force tool use
                        exec_reply = await self.exec_llm.chat(exec_msgs, tools_schema, tool_choice="required")
                        first_call = False
                    else:
                        exec_reply = await self.exec_llm.chat(exec_msgs, tools_schema)
                    
                    # Log EXEC-AGENT output
                    self._log_exec_agent_output(exec_reply.get("content"), exec_reply.get("tool_calls"))
                    
                    if exec_reply["content"] and not force_tool:
                        result_text = str(exec_reply["content"])
                        # Truncate overly long result display
                        display_result = result_text[:500] + "..." if len(result_text) > 500 else result_text
                        print(f"   ✓ Result (loop {exec_loop_count}/{self.MAX_EXEC_LOOPS}): {display_result}")
                        self.shared_history.append({"role": "assistant", "content": f"Task {task['id']} result: {result_text}"})
                        break
                    
                    # Check if there are more tool calls
                    if not exec_reply.get("tool_calls"):
                        # No tool calls or content, possible exception
                        print(f"   ⚠️  Task execution exception: no content or tool calls returned (loop {exec_loop_count}/{self.MAX_EXEC_LOOPS})")
                        if exec_loop_count >= self.MAX_EXEC_LOOPS:
                            error_msg = f"Task execution timeout: reached max loop count {self.MAX_EXEC_LOOPS}"
                            print(f"   ✗ {error_msg}")
                            self.shared_history.append({"role": "assistant", "content": f"Task {task['id']} result: {error_msg}"})
                        break
                    
                    for call in exec_reply.get("tool_calls") or []:
                        tool_call_count += 1
                        t_name = call["function"]["name"]
                        
                        # Parse tool arguments with error handling
                        raw_args = call["function"].get("arguments") or "{}"
                        try:
                            # Try direct parsing
                            t_args = json.loads(raw_args)
                        except json.JSONDecodeError as e:
                            # If parsing fails, try cleaning and repair
                            print(f"   ⚠️  JSONParseError: {e}")
                            print(f"      originalstartArguments (before500characters): {raw_args[:500]}")
                            
                            # Try extracting first valid JSON object
                            try:
                                # Find first complete {} pair
                                brace_count = 0
                                start_idx = raw_args.find('{')
                                if start_idx >= 0:
                                    for i, char in enumerate(raw_args[start_idx:], start=start_idx):
                                        if char == '{':
                                            brace_count += 1
                                        elif char == '}':
                                            brace_count -= 1
                                            if brace_count == 0:
                                                # Found complete JSON object
                                                clean_json = raw_args[start_idx:i+1]
                                                t_args = json.loads(clean_json)
                                                print(f"      ✓ Successfully extracted valid JSON")
                                                break
                                    else:
                                        raise ValueError("Cannot find complete JSON object")
                                else:
                                    raise ValueError("JSON start marker not found")
                            except Exception as e2:
                                print(f"      ❌ JSON repair failed: {e2}")
                                # Use empty dict as fallback
                                t_args = {}
                        
                        # Auto-inject task_cache_dir parameter (if tool requires it)
                        workspace_tools = ['execute_terminal_command', 'list_workspace_files', 'read_workspace_file', 
                                         'write_workspace_file', 'get_workspace_info', 'get_workspace_structure']
                        if t_name in workspace_tools and 'task_cache_dir' not in t_args:
                            t_args['task_cache_dir'] = task_id
                        
                        print(f"   🔧 Calling tool [{tool_call_count}]: {t_name}")
                        # Display simplified arguments
                        args_str = str(t_args)[:500] + "..." if len(str(t_args)) > 500 else str(t_args)
                        print(f"      Arguments: {args_str}")
                        
                        try:
                            session = self.sessions[t_name]
                            result_msg = await session.call_tool(t_name, t_args)
                            result_text = str(result_msg.content)
                            
                            # Log successful tool execution
                            self._log_tool_execution(t_name, call["id"], t_args, result_text, success=True)
                            
                            # Display simplified result
                            result_preview = result_text[:500] + "..." if len(result_text) > 500 else result_text
                            print(f"      Return: {result_preview}")
                            
                        except Exception as e:
                            # Log failed tool execution
                            error_msg = str(e)
                            self._log_tool_execution(t_name, call["id"], t_args, error_msg, success=False)
                            result_text = f"Tool execution failed: {error_msg}"
                            print(f"      ❌ Tool execution failed: {error_msg}")
                        
                        exec_msgs.extend([
                            {"role": "assistant", "content": None, "tool_calls": [call]},
                            {"role": "tool", "tool_call_id": call["id"], "name": t_name, "content": result_text},
                        ])
                
                # If loop limit reached, log warning
                if exec_loop_count >= self.MAX_EXEC_LOOPS:
                    warning_msg = f"⚠️  Task {task['id']} Execution loop limit reached ({self.MAX_EXEC_LOOPS} iterations), forcing termination"
                    print(f"\n{warning_msg}")
                    self.shared_history.append({"role": "assistant", "content": f"Task {task['id']} warning: {warning_msg}"})
            
            planner_msgs = [{"role": "system", "content": META_SYSTEM_PROMPT}] + self.shared_history
        
        print("\n⚠️  Reached max loop count")
        
        # Log session end (timeout)
        end_time = datetime.now()
        duration = end_time - self.session_start_time
        final_log = f"""
====================================================================================================
⏰ Session ended (reached max loop count): {end_time.strftime("%Y-%m-%d %H:%M:%S")}
⏱️  Total time: {duration.total_seconds():.2f} sec
🎯 Final result: Task incomplete - max loop count limit reached
====================================================================================================
"""
        self._log_to_file(final_log)
        return meta_content.strip()

    async def cleanup(self):
        if hasattr(self, "exit_stack"):
            await self.exit_stack.aclose()

# ---------------------------------------------------------------------------
#   Command‑line & main routine
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(description="AgentFly – interactive version")
    parser.add_argument("-q", "--question", type=str, help="Your question")
    parser.add_argument("-f", "--file", type=str, default="", help="Optional file path")
    parser.add_argument("-w", "--workspace", type=str, default="", help="Workspace directory path (default: auto-generated)")
    parser.add_argument("-p", "--provider", type=str, default="deepseek", 
                       choices=["deepseek", "azure", "kimi", "qwen", "openai"],
                       help="LLM provider (default: deepseek)")
    parser.add_argument("-k", "--api_key", type=str, help="API key for the provider")
    parser.add_argument("-b", "--api_base", type=str, help="API base URL (required for Azure)")
    parser.add_argument("-v", "--api_version", type=str, help="API version (required for Azure)")
    parser.add_argument("-m", "--meta_model", type=str, help="Meta‑planner model (optional, uses provider default)")
    parser.add_argument("-e", "--exec_model", type=str, help="Executor model (optional, uses provider default)")
    # Get the project root directory (parent of client/)
    default_server_dir = Path(__file__).parent.parent / "server"
    parser.add_argument("-s", "--servers", type=str, nargs="*", default=[
        str(default_server_dir / "code_agent.py"),
        str(default_server_dir / "craw_page.py"),
        str(default_server_dir / "documents_tool.py"),
        str(default_server_dir / "excel_tool.py"),
        str(default_server_dir / "image_tool.py"),
        str(default_server_dir / "math_tool.py"),
        str(default_server_dir / "search_tool.py"),
        str(default_server_dir / "video_tool.py"),
    ], help="Paths of tool server scripts")
    return parser.parse_args()

async def run_single_query(client: HierarchicalClient, question: str, file_path: str, workspace: str = ""):
    # If workspace specified, use given path; otherwise generate new UUID
    task_id = workspace if workspace else str(uuid.uuid4())
    answer = await client.process_query(question, file_path, task_id)
    print("\nFINAL ANSWER:", answer)

async def main_async(args):
    # Get API key (priority: CLI args > API_CONFIGS env vars)
    load_dotenv()
    
    # Get provider config
    config = API_CONFIGS.get(args.provider)
    if not config:
        raise ValueError(f"Unsupported provider: {args.provider}")
    
    # Prefer CLI args, otherwise get from env vars
    api_key = args.api_key
    if not api_key:
        env_key = config.get("api_key_env")
        if env_key:
            api_key = os.getenv(env_key)
    
    if not api_key:
        env_key_name = config.get("api_key_env", "API_KEY")
        raise ValueError(
            f"API key is required:\n"
            f"  Option 1: Use CLI argument --api_key\n"
            f"  Option 2: Set environment variable {env_key_name}"
        )
    
    # Create client
    client = HierarchicalClient(
        provider=args.provider,
        api_key=api_key,
        api_base=args.api_base,
        api_version=args.api_version,
        meta_model=args.meta_model,  # Optional, uses config defaults
        exec_model=args.exec_model,  # Optional, uses config defaults
    )
    await client.connect_to_servers(args.servers)

    try:
        if args.question:
            await run_single_query(client, args.question, args.file, args.workspace)
        else:
            print("Enter 'exit' to quit.")
            while True:
                q = input("\nQuestion: ").strip()
                if q.lower() in {"exit", "quit", "q"}:
                    break
                f = input("File path (optional): ").strip()
                w = input("Workspace path (optional): ").strip()
                await run_single_query(client, q, f, w)
    finally:
        await client.cleanup()

if __name__ == "__main__":
    arg_ns = parse_args()
    asyncio.run(main_async(arg_ns))
