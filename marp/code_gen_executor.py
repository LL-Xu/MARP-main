"""
Code Generation Module
Generates executable Python code based on descriptions and tools.
"""

import os
import re
import uuid
import traceback
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv
from .api_client import APIClient

class CodeGenerator:
    """Code generation utility class."""

    def __init__(self, 
                 provider: str = 'deepseek', 
                 api_key: str = None,
                 api_client: Optional[APIClient] = None):
        """
        Initialize code generator.

        Args:
            provider: LLM provider ('auto', 'azure', 'deepseek', 'kimi', 'qwen')
            api_key: API key (optional if api_client is provided)
            api_client: API client instance (optional, auto-created if not provided)
        """
        self.provider = provider
        self.api_key = api_key
        
        # If no api_client provided, auto-create one
        if api_client is None:
            if api_key is None:
                raise ValueError("Must provide either api_key or api_client")
            self.api_client = APIClient(api_key=api_key)
        else:
            self.api_client = api_client

    def _extract_clean_python_code(self, content: str) -> str:
        """
        Extract clean Python code from API response.

        Args:
            content: Raw API response content

        Returns:
            Clean Python code string
        """
        # First try to extract ```python code block
        python_block_pattern = r'```python\s*(.*?)\s*```'
        match = re.search(python_block_pattern, content, re.DOTALL)
        if match:
            return match.group(1).strip()

        # Try to extract a generic code block
        general_block_pattern = r'```\s*(.*?)\s*```'
        match = re.search(general_block_pattern, content, re.DOTALL)
        if match:
            return match.group(1).strip()

        # If no code block markers, return content directly
        return content.strip()

    def generate_tools_by_your_prompts(self, 
                                       tool_prompts: List[Dict[str, str]], 
                                       path: str,
                                       provider: str = None,
                                       api_key: str = None) -> List[Dict[str, Any]]:
        """
        Generate tool code files based on tool descriptions.

        Args:
            tool_prompts: Tool description list, each element is a dict containing:
                - name: Tool name
                - description: Tool description
                - prompt: Detailed generation prompt (optional)
            path: Directory to save generated tool files
            provider: LLM provider (optional, defaults to init provider)
            api_key: API key (optional, defaults to init api_key)

        Returns:
            Generation result list, each element contains:
                - name: Tool name
                - file_path: Generated file path
                - success: Whether successful
                - code: Generated code
                - error: Error info (if any)
        """
        # Ensure directory exists
        os.makedirs(path, exist_ok=True)
        
        # Determine provider and api_key
        provider = provider or self.provider
        api_key = api_key or self.api_key
        
        print(f"\n[Tool Generation Configuration]")
        print(f"  Provider: {provider}")
        print(f"  Save Path: {path}")
        
        results = []
        
        for tool_prompt in tool_prompts:
            tool_name = tool_prompt.get('name', 'unnamed_tool')
            description = tool_prompt.get('description', '')
            detailed_prompt = tool_prompt.get('prompt', '')
            
            print(f"\n{'='*80}")
            print(f"🔧 Starting tool generation: {tool_name}")
            print(f"{'='*80}")
            
            # Build detailed requirements section
            detailed_section = f"\nDetailed requirements:\n{detailed_prompt}" if detailed_prompt else ""
            
            # Build code generation prompt
            generation_prompt = f"""Please generate a complete, production-grade Python tool code file (single file, must not be split into multiple files):

Tool name: {tool_name}
Functionality description: {description}{detailed_section}

## Code structure requirements (all must be in a single .py file):

### 1. Import section
- Import all necessary modules (including logging, json, pathlib, typing, etc.)
- Prefer Python standard library

### 2. Tool function (production-grade quality)
Function signature example:
```python
def {tool_name}(...) -> Dict[str, Any]:
    \"\"\"
    Detailed tool function documentation string.
    
    Args:
        Parameter descriptions (with type hints)
    
    Returns:
        Dict[str, Any]: Info dictionary containing:
            - 'result': Main tool execution result
            - 'process_log': Detailed execution process log (list or str)
            - 'saved_files': Saved files list [{{
                'path': 'file path',
                'description': 'file description'
            }}, ...]
            - 'status': 'success' or 'failed'
            - 'error': Error info (if any)
    
    Raises:
        Exception descriptions
    \"\"\"
```

Requirements:
- Complete type hints (using typing module)
- Detailed docstring (including args, returns, exceptions)
- Robust error handling (try-except)
- Process logging into a list
- **Must return info dictionary** containing: result, process_log, saved_files, status, error
- Code must be clear, maintainable, PEP 8 compliant

### 3. Test code (production-grade tests, in if __name__ == "__main__": block)

Requirements:
- **Use logging module to record all test output**
- **Log file named as test_{tool_name}.log**
- Configure log format: include timestamp, log level, message
- Test multiple scenarios: normal cases, edge cases, exception cases
- Validate return info dictionary structure completeness
- Validate that files in saved_files actually exist
- Clear test step descriptions and result validation
- Output "Test complete" or "All tests passed" at test end

Test code template:
```python
if __name__ == "__main__":
    import logging
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('test_{tool_name}.log', encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    
    logging.info("="*60)
    logging.info("Starting test: {tool_name}")
    logging.info("="*60)
    
    # Test case 1: Normal case
    logging.info("\\nTest case 1: Normal case")
    try:
        result = {tool_name}(...)
        logging.info(f"Return result: {{result}}")
        assert 'result' in result, "Missing result field"
        assert 'process_log' in result, "Missing process_log field"
        assert 'saved_files' in result, "Missing saved_files field"
        assert 'status' in result, "Missing status field"
        logging.info("✓ Test case 1 passed")
    except Exception as e:
        logging.error(f"✗ Test case 1 failed: {{e}}")
    
    # Test case 2: Edge case
    # ...
    
    # Test case 3: Exception handling
    # ...
    
    logging.info("\\n" + "="*60)
    logging.info("All tests complete")
    logging.info("="*60)
```

## Key requirements (must be strictly followed):
1. ⚠️ **Entire code must be in a single .py file, cannot be split into multiple files**
2. ⚠️ **Tool function must return info dictionary containing: result, process_log, saved_files, status, error**
3. ⚠️ **Test code must use logging module, output to test_{tool_name}.log file**
4. ⚠️ **Tests must cover normal, edge, and exception cases**
5. ⚠️ **Code must be production-grade quality: complete comments, error handling, type hints**
6. ⚠️ **Avoid using try-except to silently swallow errors**

Important notes:
1. Tool function internals should NOT use logging! Only test code should use logging!
2. Please directly output complete Python code, do not include markdown markers or extra descriptions."""

            try:
                # Use api_client to call LLM for code generation
                messages = [
                    {"role": "system", "content": "You are a professional Python code generation assistant, skilled at generating high-quality, complete, executable tool code based on requirements."},
                    {"role": "user", "content": generation_prompt}
                ]
                
                response = self.api_client.call_codellm(
                    messages=messages,
                    provider=provider,
                    api_key=api_key,
                    temperature=0.3,
                )
                
                # Extract generated code
                generated_code = response["choices"][0]["message"]["content"]
                clean_code = self._extract_clean_python_code(generated_code)
                
                # Save to file
                tool_file_path = os.path.join(path, f"{tool_name}.py")
                with open(tool_file_path, 'w', encoding='utf-8') as f:
                    f.write(clean_code)
                
                print(f"✓ Tool {tool_name} generated successfully")
                print(f"  File path: {tool_file_path}")
                print(f"  Code length: {len(clean_code)} characters")
                
                results.append({
                    'name': tool_name,
                    'file_path': tool_file_path,
                    'success': True,
                    'code': clean_code,
                    'error': None
                })
                
            except Exception as e:
                print(f"✗ Tool {tool_name} generation failed: {str(e)}")
                traceback.print_exc()
                
                results.append({
                    'name': tool_name,
                    'file_path': None,
                    'success': False,
                    'code': None,
                    'error': str(e)
                })
        
        return results


    def generate_code_by_your_tools(self, 
                                    task_name: str,
                                    plan: str, 
                                    tools_description: str, 
                                    tool_paths: List[str],
                                    workspace: str,
                                    provider: str = None,
                                    api_key: str = None) -> Dict[str, Any]:
        """
        Generate executable code based on plan, tool descriptions, and tool file paths.

        Args:
            task_name: Name for this task
            plan: Text description of functionality to implement
            tools_description: All tool descriptions
            tool_paths: List of all tool .py file paths
            workspace: Workspace path (required, all files saved here)
            provider: LLM provider (optional, defaults to init provider)
            api_key: API key (optional, defaults to init api_key)

        Returns:
            Execution result dictionary {
                'success': True/False, 
                'code': 'Generated code',
                'code_path': 'Code file path',
                'error': 'Error info'
            }
        """
        
        # Ensure workspace directory exists
        os.makedirs(workspace, exist_ok=True)
        
        # Determine provider and api_key
        provider = provider or self.provider
        api_key = api_key or self.api_key
        
        print(f"\n[Code Generation Configuration]")
        print(f"  Provider: {provider}")
        print(f"  Workspace: {workspace}")
        
        # Build tool path info list
        tool_imports_info = []
        for tool_path in tool_paths:
            if os.path.exists(tool_path):
                tool_name = os.path.splitext(os.path.basename(tool_path))[0]
                tool_dir = os.path.dirname(tool_path)
                tool_imports_info.append({
                    'name': tool_name,
                    'path': tool_path,
                    'dir': tool_dir
                })
            else:
                print(f"Warning: Tool file does not exist: {tool_path}")
        
        # Build tool import info text
        tools_import_text = "## Available tool file paths and imports\n"
        for info in tool_imports_info:
            tools_import_text += f"""
Tool: {info['name']}
File path: {info['path']}
Import examples: 
  Method 1: import sys; sys.path.insert(0, '{info['dir']}'); from {info['name']} import *
  Method 2: import importlib.util; spec = importlib.util.spec_from_file_location('{info['name']}', '{info['path']}'); module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
"""
        
        # Build detailed code generation prompt
        generation_prompt = f"""Please generate a complete, production-grade Python execution script (single file) based on the following plan and available tools:

## Implementation plan
{plan}

## Available tool descriptions (note: you don't have to use these tools, they are just a reference)
{tools_description}

{tools_import_text}

## Code structure requirements (all must be in a single .py file)

### 1. Import section
```python
import sys
import os
import json
import logging
import importlib.util
from pathlib import Path
from typing import Dict, Any, List
```

### 2. Tool import section
Use importlib to import tool modules (recommended):
```python
# Import tool module
spec = importlib.util.spec_from_file_location("tool_name", "/path/to/tool_name.py")
tool_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool_module)
```

### 3. Main execution function (production-grade quality)

**Must define a main function with a name that reflects its functionality** (e.g., `process_data_pipeline()`, `analyze_statistics()`, `generate_report()`, etc.)

Function signature example:
```python
def main_function_name() -> Dict[str, Any]:
    \"\"\"
    Detailed main execution function documentation.
    
    Calls various tools to complete the full workflow based on the plan.
    
    Returns:
        Dict[str, Any]: Info dictionary containing:
            - 'result': Main execution result (description of completed task)
            - 'process_log': Detailed execution process log list
            - 'saved_files': Saved files list [{{
                'path': 'absolute file path',
                'description': 'File description'
            }}, ...]
            - 'status': 'success' or 'failed'
            - 'error': Error info (if any)
    
    Raises:
        Exception: Exceptions during execution
    \"\"\"
    
    process_log = []
    saved_files = []
    
    try:
        process_log.append("Starting task execution...")
        
        # Step 1: Call first tool
        process_log.append("Step 1: ...")
        result1 = tool_module1.tool_function1(...)
        if result1['status'] == 'success':
            process_log.extend(result1['process_log'])
            saved_files.extend(result1['saved_files'])
        else:
            raise Exception(f"Tool 1 execution failed: {{result1['error']}}")
        
        # Step 2: Call second tool
        process_log.append("Step 2: ...")
        result2 = tool_module2.tool_function2(...)
        if result2['status'] == 'success':
            process_log.extend(result2['process_log'])
            saved_files.extend(result2['saved_files'])
        else:
            raise Exception(f"Tool 2 execution failed: {{result2['error']}}")
        
        # ... more steps ...
        
        process_log.append("All tasks executed successfully")
        
        return {{
            'result': 'Task execution success description',
            'process_log': process_log,
            'saved_files': saved_files,
            'status': 'success',
            'error': None
        }}
        
    except Exception as e:
        process_log.append(f"Execution failed: {{str(e)}}")
        return {{
            'result': None,
            'process_log': process_log,
            'saved_files': saved_files,
            'status': 'failed',
            'error': str(e)
        }}
```

**Code quality requirements**:
- Complete type hints
- Detailed docstring
- Robust error handling
- Detailed process logging
- Each step must have a clear description

### 4. Program entry point (if __name__ == "__main__":)

**Must call the defined main function**:
```python
if __name__ == "__main__":
    import logging
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('execution.log', encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    
    logging.info("="*80)
    logging.info("Starting task workflow execution")
    logging.info("="*80)
    
    # Call main function
    result = main_function_name()
    
    # Output results
    logging.info("\\n" + "="*60)
    logging.info("Execution results")
    logging.info("="*60)
    logging.info(f"Status: {{result['status']}}")
    logging.info(f"Result: {{result['result']}}")
    logging.info(f"\\nProcess log:")
    for log in result['process_log']:
        logging.info(f"  - {{log}}")
    
    logging.info(f"\\nSaved files ({{len(result['saved_files'])}} items):")
    for file_info in result['saved_files']:
        logging.info(f"  ✓ {{file_info['path']}} - {{file_info['description']}}")
    
    # JSON format output (for serialized parsing)
    output_json = {{
        'status': result['status'],
        'saved_outputs': result['saved_files']
    }}
    print("\\n" + "="*60)
    print("JSON Output:")
    print(json.dumps(output_json, ensure_ascii=False, indent=2))
    
    if result['status'] == 'success':
        logging.info("\\n✓ Task executed successfully")
    else:
        logging.error(f"\\n✗ Task execution failed: {{result['error']}}")
    
    logging.info("="*80)
    logging.info("Program execution complete")
    logging.info("="*80)
```

## Key requirements (must be 100% followed)

1. ⚠️ **Single Python file, cannot be split into multiple files**
2. ⚠️ **Must define a main function (name related to functionality)**
3. ⚠️ **Main function must return info dictionary (result, process_log, saved_files, status, error)**
4. ⚠️ **Call main function in if __name__ == "__main__":**
5. ⚠️ **Use importlib to import tool modules, do not copy tool code**
6. ⚠️ **Complete type hints and docstring**
7. ⚠️ **Detailed process logging for each step**
8. ⚠️ **JSON format saved_outputs output at the end**
9. ⚠️ **Use logging module to output to file and console**
10. ⚠️ **Production-grade code quality: clear, robust, maintainable**

## Code template summary

```python
# 1. Imports
import ...

# 2. Load tool modules
tool_module = importlib.util...

# 3. Define main function (with functionality-related name)
def main_function_name() -> Dict[str, Any]:
    \"\"\"Detailed documentation\"\"\"
    # Implement workflow
    return {{
        'result': ...,
        'process_log': [...],
        'saved_files': [...],
        'status': 'success/failed',
        'error': None/str
    }}

# 4. Program entry point
if __name__ == "__main__":
    # Configure logging
    # Call main function
    result = main_function_name()
    # Output results and JSON
```

Please directly output complete Python code, do not include markdown markers or extra descriptions."""

        try:
            # Use api_client to call LLM for code generation
            messages = [
                {"role": "system", "content": "You are a professional Python code generation assistant, skilled at generating complete, executable script code based on plans and available tools."},
                {"role": "user", "content": generation_prompt}
            ]
            
            response = self.api_client.call_codellm(
                messages=messages,
                provider=provider,
                api_key=api_key,
                temperature=0.3,
            )
            
            # Extract generated code
            generated_code = response["choices"][0]["message"]["content"]
            clean_code = self._extract_clean_python_code(generated_code)
            
            # Generate code save path (under workspace directory)
            output_path = os.path.join(workspace, f"{task_name}_{uuid.uuid4().hex[:8]}.py")
            
            # Save to file
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(clean_code)
            
            print(f"✓ Code generated successfully")
            print(f"  File path: {output_path}")
            print(f"  Code length: {len(clean_code)} characters")
            
            return {
                'success': True,
                'code': clean_code,
                'code_path': output_path,
                'workspace': workspace,
                'error': None
            }
            
        except Exception as e:
            print(f"✗ Code generation failed: {str(e)}")
            traceback.print_exc()
            return {
                'success': False,
                'code': None,
                'code_path': None,
                'workspace': workspace,
                'error': str(e)
            }

    def tool_enhance(self, 
                     original_prompt: Dict[str, str], 
                     tool_code_path: str, 
                     test_report_path: str) -> Dict[str, Any]:
        """
        Enhance tool code based on original prompt, existing code, and test report.

        Args:
            original_prompt: Original tool prompt dictionary containing name, description, prompt
            tool_code_path: Existing tool code file path
            test_report_path: Test report file path

        Returns:
            Enhancement result dictionary containing:
                - success: Whether successful
                - enhanced_code: Enhanced code
                - file_path: Saved file path
                - error: Error info (if any)
        """
        try:
            # Read existing code
            with open(tool_code_path, 'r', encoding='utf-8') as f:
                existing_code = f.read()
            
            # Read test report
            with open(test_report_path, 'r', encoding='utf-8') as f:
                test_report = f.read()
            
            tool_name = original_prompt.get('name', 'unnamed_tool')
            description = original_prompt.get('description', '')
            detailed_prompt = original_prompt.get('prompt', '')
            
            # Build enhancement prompt
            enhance_prompt = f"""Please perform a full enhancement and optimization of the following tool code to bring it to production-grade quality.

# Original requirements

**Tool name**: {tool_name}
**Functionality description**: {description}
**Detailed requirements**: {detailed_prompt}

# Existing code

```python
{existing_code}
```

# Test report analysis

{test_report}

# Enhancement requirements (production-grade standard)

## Must fix issues
Fix all issues identified in the test report.

## Code structure (single file, cannot be split into multiple files)

### 1. Import section
- Complete necessary imports (logging, json, pathlib, typing, etc.)
- Use Python standard library

### 2. Tool function (production-grade quality)
**Must strictly follow return value standard**:
```python
def {tool_name}(...) -> Dict[str, Any]:
    \"\"\"Detailed documentation string\"\"\"
    
    # Return info dictionary, must contain the following fields:
    return {{
        'result': ...,          # Main tool execution result (required)
        'process_log': [...],   # Execution process log list (required)
        'saved_files': [        # Saved file list (required)
            {{
                'path': 'absolute path',
                'description': 'File description'
            }}
        ],
        'status': 'success',    # 'success' or 'failed' (required)
        'error': None           # Error info or None (required)
    }}
```

**Code quality requirements**:
- Complete type hints (using typing module)
- Detailed docstring (args, returns, exceptions, examples)
- Robust error handling (try-except-finally)
- Input validation and parameter checking
- Detailed process logging for each step
- Follow PEP 8 standards
- Code must be clear, readable, maintainable

### 3. Test code (production-grade tests)

**Must strictly follow**:
```python
if __name__ == "__main__":
    import logging
    from pathlib import Path
    
    # Configure logging (output to both file and console)
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('test_{tool_name}.log', encoding='utf-8', mode='w'),
            logging.StreamHandler()
        ]
    )
    
    logging.info("="*80)
    logging.info(f"Starting tool test: {tool_name}")
    logging.info("="*80)
    
    test_passed = 0
    test_failed = 0
    
    # Test case 1: Normal case
    logging.info("\\n" + "="*60)
    logging.info("Test case 1: Normal case")
    logging.info("="*60)
    try:
        result = {tool_name}(...)
        
        # Validate return value structure
        assert isinstance(result, dict), "Return value must be a dictionary"
        assert 'result' in result, "Missing result field"
        assert 'process_log' in result, "Missing process_log field"
        assert 'saved_files' in result, "Missing saved_files field"
        assert 'status' in result, "Missing status field"
        assert 'error' in result, "Missing error field"
        
        logging.info(f"Status: {{result['status']}}")
        logging.info(f"Result: {{result['result']}}")
        logging.info(f"Process log: {{len(result['process_log'])}} entries")
        logging.info(f"Saved files: {{len(result['saved_files'])}} items")
        
        # Validate files actually exist
        for file_info in result['saved_files']:
            file_path = Path(file_info['path'])
            assert file_path.exists(), f"File does not exist: {{file_path}}"
            logging.info(f"  ✓ File created: {{file_info['path']}} - {{file_info['description']}}")
        
        assert result['status'] == 'success', "Execution status should be success"
        logging.info("✓ Test case 1: Passed")
        test_passed += 1
    except AssertionError as e:
        logging.error(f"✗ Test case 1: Failed - {{e}}")
        test_failed += 1
    except Exception as e:
        logging.error(f"✗ Test case 1: Exception - {{e}}")
        test_failed += 1
    
    # Test case 2: Edge case
    logging.info("\\n" + "="*60)
    logging.info("Test case 2: Edge case")
    logging.info("="*60)
    try:
        # Test edge input
        result = {tool_name}(...)
        assert result['status'] == 'success', "Edge case should be handled normally"
        logging.info("✓ Test case 2: Passed")
        test_passed += 1
    except Exception as e:
        logging.error(f"✗ Test case 2: Failed - {{e}}")
        test_failed += 1
    
    # Test case 3: Exception handling
    logging.info("\\n" + "="*60)
    logging.info("Test case 3: Exception handling")
    logging.info("="*60)
    try:
        # Test exception input
        result = {tool_name}(...)
        assert result['status'] == 'failed', "Exception case should return failed status"
        assert result['error'] is not None, "Should contain error info"
        logging.info(f"Error info: {{result['error']}}")
        logging.info("✓ Test case 3: Passed (correctly handled exception)")
        test_passed += 1
    except Exception as e:
        logging.error(f"✗ Test case 3: Failed - {{e}}")
        test_failed += 1
    
    # Test summary
    logging.info("\\n" + "="*80)
    logging.info("Test Summary")
    logging.info("="*80)
    logging.info(f"Passed: {{test_passed}} items")
    logging.info(f"Failed: {{test_failed}} items")
    logging.info(f"Success rate: {{test_passed/(test_passed+test_failed)*100:.1f}}%")
    
    if test_failed == 0:
        logging.info("\\n✓ All tests passed!")
    else:
        logging.warning(f"\\n⚠ {{test_failed}} test(s) failed")
    
    logging.info("="*80)
    logging.info("Test complete")
    logging.info("="*80)
```

## Key requirements (must be 100% followed)
1. ⚠️ **Single Python file, cannot be split into multiple files**
2. ⚠️ **Tool function must return complete info dictionary (result, process_log, saved_files, status, error)**
3. ⚠️ **Test code uses logging module, output to test_{tool_name}.log**
4. ⚠️ **Test coverage: normal case, edge case, exception handling**
5. ⚠️ **Test validates all fields of info dictionary**
6. ⚠️ **Test validates that files in saved_files actually exist**
7. ⚠️ **Code quality: type hints, docstring, error handling, PEP 8**
8. ⚠️ **Fix all issues from test report**

Please generate complete enhanced Python code that meets production-grade standards.
Directly output pure Python code, do not include markdown markers or description text."""

            # Call API to generate enhanced code
            messages = [
                {"role": "system", "content": "You are a professional Python code optimization expert, skilled at improving code quality based on test reports to reach production-grade standards."},
                {"role": "user", "content": enhance_prompt}
            ]
            
            response = self.api_client.call_codellm(
                messages=messages,
                provider=self.provider,
                api_key=self.api_key,
                temperature=0.3,
            )
            
            enhanced_code = response["choices"][0]["message"]["content"]
            enhanced_code = self._extract_clean_python_code(enhanced_code)
            
            # Save enhanced code (overwrite original file)
            with open(tool_code_path, 'w', encoding='utf-8') as f:
                f.write(enhanced_code)
            
            print(f"✓ Tool {tool_name} enhanced successfully: {tool_code_path}")
            
            return {
                'success': True,
                'enhanced_code': enhanced_code,
                'file_path': tool_code_path,
                'error': None
            }
            
        except Exception as e:
            print(f"✗ Tool enhancement failed: {str(e)}")
            return {
                'success': False,
                'enhanced_code': None,
                'file_path': None,
                'error': str(e)
            }

    def code_enhance(self, 
                     code_plan: str, 
                     code_path: str, 
                     test_report_path: str) -> Dict[str, Any]:
        """
        Enhance execution code based on plan, existing code, and test report.

        Args:
            code_plan: Code implementation plan (text description)
            code_path: Existing code file path
            test_report_path: Test report file path

        Returns:
            Enhancement result dictionary containing:
                - success: Whether successful
                - enhanced_code: Enhanced code
                - file_path: Saved file path
                - error: Error info (if any)
        """
        try:
            # Read existing code
            with open(code_path, 'r', encoding='utf-8') as f:
                existing_code = f.read()
            
            # Read test report
            with open(test_report_path, 'r', encoding='utf-8') as f:
                test_report = f.read()
            
            # Build enhancement prompt
            enhance_prompt = f"""Please enhance and optimize the following execution code.

# Implementation plan

{code_plan}

# Existing code

```python
{existing_code}
```

# Test/Execution report

{test_report}

# Enhancement requirements

Based on issues and suggestions in the report, optimize the code:

1. **Fix all errors**
2. **Improve code implementation**:
   - Optimize logic workflow
   - Improve error handling
   - Increase code robustness
3. **Improve functionality**:
   - Ensure all functionality in the plan is implemented
   - Add necessary intermediate result saving
   - Improve progress output
4. **Maintain output format**:
   - Output saved_outputs in JSON format at script end

Please generate complete enhanced Python code, ensuring:
- Code is complete and executable
- All issues are fixed
- All functionality requirements are met
- Code reaches production-level quality

Please directly output pure Python code, do not include markdown markers or description text."""

            # Call API to generate enhanced code
            messages = [
                {"role": "system", "content": "You are a professional Python code optimization expert, skilled at improving code performance based on execution reports to reach production-level quality."},
                {"role": "user", "content": enhance_prompt}
            ]
            
            response = self.api_client.call_codellm(
                messages=messages,
                provider=self.provider,
                api_key=self.api_key,
                temperature=0.3,
            )
            
            enhanced_code = response["choices"][0]["message"]["content"]
            enhanced_code = self._extract_clean_python_code(enhanced_code)
            
            # Save enhanced code (overwrite original file)
            with open(code_path, 'w', encoding='utf-8') as f:
                f.write(enhanced_code)
            
            print(f"✓ Code enhanced successfully: {code_path}")
            
            return {
                'success': True,
                'enhanced_code': enhanced_code,
                'file_path': code_path,
                'error': None
            }
            
        except Exception as e:
            print(f"✗ Code enhancement failed: {str(e)}")
            return {
                'success': False,
                'enhanced_code': None,
                'file_path': None,
                'error': str(e)
            }

    async def code_smart_execute(self, 
                                  code_path: str,
                                  workspace: str,
                                  provider: str = None,
                                  api_key: str = None) -> Dict[str, Any]:
        """
        Asynchronously execute specified code file (using HierarchicalClient).

        Args:
            code_path: Code file path to execute
            workspace: Workspace path (required, all files saved here)
            provider: LLM provider (optional, defaults to init provider)
            api_key: API key (optional, defaults to init api_key)

        Returns:
            Execution result dictionary
        """
        # Import HierarchicalClient (lazy import to avoid circular dependency)
        try:
            from .code_execuagent import HierarchicalClient
        except ImportError:
            return {
                'success': False,
                'code_path': code_path,
                'workspace': workspace,
                'error': 'Cannot import HierarchicalClient, please ensure code_execuagent.py exists',
                'output': None
            }
        
        if not code_path or not os.path.exists(code_path):
            print(f"Error: Code file does not exist: {code_path}")
            return {
                'success': False,
                'code_path': code_path,
                'workspace': workspace,
                'error': f'Code file does not exist: {code_path}',
                'output': None
            }
        
        # Ensure workspace directory exists
        os.makedirs(workspace, exist_ok=True)

        # Determine provider and api_key
        provider = provider or self.provider
        api_key = api_key or self.api_key
        
        load_dotenv()
        
        # Handle provider='auto' case
        if provider == "auto":
            provider = "deepseek"  # Default to deepseek
        
        print(f"\n[Code Execution Configuration]")
        print(f"  Provider: {provider}")
        print(f"  Workspace: {workspace}")

        # Create HierarchicalClient (using new argument signature)
        client = HierarchicalClient(
            provider=provider,
            api_key=api_key,
        )

        # Determine project root directory (robust method)
        current_dir = Path(os.getcwd())
        
        # Try multiple methods to find project root directory
        # Method 1: If in tests/tests0/func_tools etc. subdirectory, go up
        if current_dir.name in ['tests', 'tests0', 'func_tools', 'server', 'client', 'memory']:
            project_root = current_dir.parent
        else:
            project_root = current_dir
        
        # Method 2: Confirm server directory exists, otherwise keep going up
        max_depth = 3
        for _ in range(max_depth):
            if (project_root / "server").exists():
                break
            if project_root.parent == project_root:  # Already at filesystem root
                break
            project_root = project_root.parent
        
        # Connect to server tools
        default_server_dir = project_root / "server"
        
        # Validate server directory exists
        if not default_server_dir.exists():
            print(f"Warning: Server directory does not exist: {default_server_dir}")
            print(f"Current directory: {current_dir}")
            print(f"Inferred project root: {project_root}")
        servers_path = [
            str(default_server_dir / "code_agent.py"),
            str(default_server_dir / "craw_page.py"),
            str(default_server_dir / "documents_tool.py"),
            str(default_server_dir / "excel_tool.py"),
            str(default_server_dir / "image_tool.py"),
            str(default_server_dir / "math_tool.py"),
            str(default_server_dir / "search_tool.py"),
            str(default_server_dir / "video_tool.py"),
        ]

        try:
            await client.connect_to_servers(servers_path)
            print(f"Connected to {len(servers_path)} server tools")
            
            # Construct execution question (enhanced version)
            code_filename = os.path.basename(code_path)
            question = f"""Please intelligently execute the code file {code_filename} and ensure it runs successfully.

Execution strategy:
1. First try to directly execute the code
2. If errors occur, please analyze the error cause:
   - Missing dependency packages: Install using pip
   - Code logic errors: Fix code and re-execute
   - Missing data files: Generate test data or helper files as needed
   - Path issues: Adjust file paths or create necessary directories
3. If the code needs input files, you can:
   - Generate example input data (CSV, JSON, TXT, etc.)
   - Create configuration files
   - Prepare test datasets
4. If the code is too complex, you can:
   - Add multiple helper Python files
   - Create tool function modules
   - Generate configuration files or data files
5. Continue debugging and revising until the code runs successfully

Workspace: {workspace}
Code file: {code_path}

Please make autonomous decisions and execute all necessary work to ensure the code ultimately runs successfully."""
            
            print(f"\nStarting intelligent code execution...")
            print(f"  Code file: {code_path}")
            print(f"  Workspace: {workspace}")
            print(f"  Execution strategy: auto-debug + intelligent repair + generate helper files as needed")
            
            # Execute code
            execution_result = await client.process_query(question, code_path, workspace)
            
            # process_query returns a string (FINAL ANSWER content), need to convert to dictionary
            # Check if successful
            is_success = "Execution succeeded" in execution_result or "Success" in execution_result
            
            return {
                'success': is_success,
                'code_path': code_path,
                'workspace': workspace,
                'output': execution_result,
                'error': None if is_success else execution_result
            }
            
        except Exception as e:
            print(f"✗ Code execution failed: {str(e)}")
            traceback.print_exc()
            return {
                'success': False,
                'code_path': code_path,
                'workspace': workspace,
                'output': None,
                'error': str(e)
            }
            
        finally:
            # Clean up client connection
            try:
                await client.cleanup()
                print("Client connection cleaned up")
            except:
                pass
