"""
ToolManagementModule
Responsible forManagementToolDescriptionGenerateandUpdate
"""

import os
import json
import ast
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime


class ToolManager:
    """Tool manager - Responsible forToolDescriptionGenerateandUpdate"""

    def __init__(self, 
                 api_client: Optional[Any] = None,
                 provider: str = 'deepseek'):
        """
        InitializeTool manager

        Args:
            api_client: API clientinstance（Optional，useGenerateDescription）
            provider: LLMProvider
        """
        self.api_client = api_client
        self.provider = provider
        
        print(f"Tool managerInitializeComplete")

    def descriptions_update(self, 
                           tool_box_paths: List[str],
                           update_all: bool = False,
                           api_client: Optional[Any] = None) -> Dict[str, Any]:
        """
        Updatemultiitem(s)Toolbox pathunderToolDescriptionFile

        Args:
            tool_box_paths: List of toolbox paths
            update_all: isnoUpdatehasTool
                - False: onlyUpdatenew增Tool（jsonlinnotstoreat）
                - True: UpdatehasTool，overridealreadyhasDescription
            api_client: API client（Optional，overrideInitializewhenclient）

        Returns:
            Update result dict with statistics
        """
        print(f"\n{'='*80}")
        print(f"Starting tool description update")
        print(f"{'='*80}")
        print(f"Update mode: {'Full update' if update_all else 'Incremental update'}")
        print(f"Toolbox count: {len(tool_box_paths)}")
        
        # Use provided api_client or the one from initialization
        client = api_client or self.api_client
        if client is None:
            raise ValueError("api_client is required for generating tool descriptions")
        
        # Overall statistics
        total_stats = {
            'total_paths': len(tool_box_paths),
            'total_files': 0,
            'updated': 0,
            'skipped': 0,
            'failed': 0,
            'paths_results': {}
        }
        
        # Process each toolbox path one by one
        for path_idx, tool_box_path in enumerate(tool_box_paths, 1):
            print(f"\n{'='*80}")
            print(f"[{path_idx}/{len(tool_box_paths)}] Processing toolbox: {tool_box_path}")
            print(f"{'='*80}")
            
            try:
                path_obj = Path(tool_box_path)
                
                # Validate path
                if not path_obj.exists():
                    print(f"  ✗ Path does not exist, skipping: {tool_box_path}")
                    total_stats['paths_results'][tool_box_path] = {
                        'status': 'failed',
                        'error': 'Path does not exist'
                    }
                    continue
                
                if not path_obj.is_dir():
                    print(f"  ✗ Not a directory, skipping: {tool_box_path}")
                    total_stats['paths_results'][tool_box_path] = {
                        'status': 'failed',
                        'error': 'Not a directory'
                    }
                    continue
                
                # Generate description file path
                folder_name = path_obj.name
                descriptions_file = path_obj / f"{folder_name}_tools_descriptions.jsonl"
                
                # 1. Get all Python files
                py_files = self._get_python_files(path_obj)
                print(f"  Found {len(py_files)} Python file(s)")
                
                if not py_files:
                    print(f"  ⚠ No Python files found")
                    total_stats['paths_results'][tool_box_path] = {
                        'status': 'empty',
                        'total_files': 0
                    }
                    continue
                
                # 2. Load existing descriptions
                existing_descriptions = self._load_existing_descriptions(descriptions_file)
                print(f"  Loaded {len(existing_descriptions)} existing description(s)")
                
                # 3. Determine files that need updating
                files_to_update = []
                files_to_skip = []
                
                for py_file in py_files:
                    tool_path = str(py_file)
                    
                    if update_all:
                        files_to_update.append(py_file)
                    else:
                        # Incremental update: check if tool_path exists
                        if tool_path not in existing_descriptions:
                            files_to_update.append(py_file)
                        else:
                            files_to_skip.append(py_file)
                
                print(f"  Need to update: {len(files_to_update)} item(s)")
                print(f"  Skip update: {len(files_to_skip)} item(s)")
                
                # 4. Generate or update descriptions
                updated_count = 0
                failed_count = 0
                
                if files_to_update:
                    print(f"\n  Starting description generation...")
                    
                    for i, py_file in enumerate(files_to_update, 1):
                        print(f"\n    [{i}/{len(files_to_update)}] {py_file.name}")
                        
                        try:
                            description = self._generate_description(py_file, client)
                            existing_descriptions[str(py_file)] = description
                            updated_count += 1
                            print(f"      ✓ Description generated")
                        except Exception as e:
                            print(f"      ✗ Generation failed: {str(e)}")
                            failed_count += 1
                
                # 5. Save descriptions
                if updated_count > 0:
                    print(f"\n  Saving descriptions to: {descriptions_file}")
                    try:
                        self._save_descriptions(existing_descriptions, descriptions_file)
                        print(f"  ✓ Description file saved")
                    except Exception as e:
                        print(f"  ✗ Save failed: {str(e)}")
                        failed_count += len(files_to_update)
                        updated_count = 0
                
                # Record results
                total_stats['total_files'] += len(py_files)
                total_stats['updated'] += updated_count
                total_stats['skipped'] += len(files_to_skip)
                total_stats['failed'] += failed_count
                
                total_stats['paths_results'][tool_box_path] = {
                    'status': 'success',
                    'total_files': len(py_files),
                    'updated': updated_count,
                    'skipped': len(files_to_skip),
                    'failed': failed_count,
                    'descriptions_file': str(descriptions_file)
                }
                
            except Exception as e:
                print(f"  ✗ Processing failed: {str(e)}")
                total_stats['paths_results'][tool_box_path] = {
                    'status': 'failed',
                    'error': str(e)
                }
        
        # Print summary
        print(f"\n{'='*80}")
        print(f"Tool description update complete")
        print(f"{'='*80}")
        print(f"Paths processed: {total_stats['total_paths']}")
        print(f"Total files: {total_stats['total_files']}")
        print(f"Updated: {total_stats['updated']}")
        print(f"Skipped: {total_stats['skipped']}")
        print(f"Failed: {total_stats['failed']}")
        print(f"{'='*80}\n")
        
        total_stats['update_time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        return total_stats

    def get_all_tool_description(self, tool_box_paths: List[str]) -> Dict[str, Dict[str, Any]]:
        """
        Get all tool descriptions from multiple toolbox paths and merge

        Args:
            tool_box_paths: List of toolbox paths

        Returns:
            Merged tool description dict, key=tool_path, value=description info
        """
        print(f"\n{'='*80}")
        print(f"Get tool descriptions")
        print(f"{'='*80}")
        print(f"Toolbox count: {len(tool_box_paths)}")
        
        all_descriptions = {}
        
        for path_idx, tool_box_path in enumerate(tool_box_paths, 1):
            print(f"\n[{path_idx}/{len(tool_box_paths)}] Reading: {tool_box_path}")
            
            try:
                path_obj = Path(tool_box_path)
                
                if not path_obj.exists():
                    print(f"  ✗ Path does not exist")
                    continue
                
                if not path_obj.is_dir():
                    print(f"  ✗ Not a directory")
                    continue
                
                # Generate description file path
                folder_name = path_obj.name
                descriptions_file = path_obj / f"{folder_name}_tools_descriptions.jsonl"
                
                if not descriptions_file.exists():
                    print(f"  ⚠ Description file does not exist: {descriptions_file}")
                    continue
                
                # Load descriptions
                descriptions = self._load_existing_descriptions(descriptions_file)
                print(f"  ✓ Loaded {len(descriptions)} tool description(s)")
                
                # Merge into master dict
                all_descriptions.update(descriptions)
                
            except Exception as e:
                print(f"  ✗ Read failed: {str(e)}")
        
        print(f"\n{'='*80}")
        print(f"Merge complete, total {len(all_descriptions)} tool description(s)")
        print(f"{'='*80}\n")
        
        return all_descriptions

    def _get_python_files(self, path_obj: Path) -> List[Path]:
        """
        Get all Python files under toolbox path

        Args:
            path_obj: Toolbox path

        Returns:
            List of Python file paths
        """
        py_files = []
        
        for file_path in path_obj.iterdir():
            # Only .py files, excluding __init__.py and __pycache__
            if (file_path.is_file() and 
                file_path.suffix == '.py' and 
                file_path.name != '__init__.py' and
                not file_path.name.startswith('.')):
                py_files.append(file_path)
        
        # Sort by filename
        py_files.sort(key=lambda x: x.name)
        
        return py_files

    def _load_existing_descriptions(self, descriptions_file: Path) -> Dict[str, Dict[str, Any]]:
        """
        Load existing description file

        Args:
            descriptions_file: Description file path

        Returns:
            Mapping dict from tool_path to description
        """
        descriptions = {}
        
        if not descriptions_file.exists():
            return descriptions
        
        try:
            with open(descriptions_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        entry = json.loads(line)
                        tool_path = entry.get('tool_path')
                        if tool_path:
                            descriptions[tool_path] = entry
        except Exception as e:
            print(f"  Warning: Failed to read description file: {str(e)}")
        
        return descriptions

    def _save_descriptions(self, descriptions: Dict[str, Dict[str, Any]], descriptions_file: Path):
        """
        Save descriptions to jsonl file

        Args:
            descriptions: Mapping dict from tool_path to description
            descriptions_file: Description file path
        """
        with open(descriptions_file, 'w', encoding='utf-8') as f:
            for tool_path in sorted(descriptions.keys()):
                entry = descriptions[tool_path]
                f.write(json.dumps(entry, ensure_ascii=False) + '\n')

    def _generate_description(self, 
                             py_file: Path, 
                             api_client: Any) -> Dict[str, Any]:
        """
        Generate detailed description for a single Python file

        Args:
            py_file: Python file path
            api_client: API client

        Returns:
            Description dict
        """
        # Read file content
        try:
            with open(py_file, 'r', encoding='utf-8') as f:
                code_content = f.read()
        except Exception as e:
            raise Exception(f"Failed to read file: {str(e)}")
        
        # Extract basic info
        file_info = self._extract_file_info(code_content, py_file.name)
        
        # Use LLM to generate detailed description (JSON format)
        tool_description = self._call_llm_for_description(
            code_content, 
            file_info, 
            api_client
        )
        
        # Build complete description dict
        description = {
            'tool_path': str(py_file),
            'tool_description': tool_description,
            'file_name': py_file.name,
            'functions': file_info.get('functions', []),
            'classes': file_info.get('classes', []),
            'imports': file_info.get('imports', []),
            'docstring': file_info.get('docstring', ''),
            'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'code_length': len(code_content)
        }
        
        return description

    def _extract_file_info(self, code_content: str, file_name: str) -> Dict[str, Any]:
        """
        Extract basic info from code

        Args:
            code_content: Code content
            file_name: Filename

        Returns:
            File info dict
        """
        info = {
            'functions': [],
            'classes': [],
            'imports': [],
            'docstring': ''
        }
        
        try:
            tree = ast.parse(code_content)
            
            # Extract module-level docstring
            if (tree.body and 
                isinstance(tree.body[0], ast.Expr) and 
                isinstance(tree.body[0].value, ast.Constant)):
                info['docstring'] = tree.body[0].value.value
            
            # traverseASTnode
            for node in ast.walk(tree):
                # ExtractFunctionDefinition
                if isinstance(node, ast.FunctionDef):
                    func_info = {
                        'name': node.name,
                        'args': [arg.arg for arg in node.args.args],
                        'docstring': ast.get_docstring(node) or ''
                    }
                    info['functions'].append(func_info)
                
                # ExtractClassDefinition
                elif isinstance(node, ast.ClassDef):
                    class_info = {
                        'name': node.name,
                        'docstring': ast.get_docstring(node) or '',
                        'methods': []
                    }
                    
                    # ExtractClassMethod
                    for item in node.body:
                        if isinstance(item, ast.FunctionDef):
                            class_info['methods'].append(item.name)
                    
                    info['classes'].append(class_info)
                
                # Extractimport语句
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            info['imports'].append(alias.name)
                    else:
                        module = node.module or ''
                        for alias in node.names:
                            info['imports'].append(f"{module}.{alias.name}" if module else alias.name)
        
        except Exception as e:
            print(f"  Warning: ParseCodeStructureFailed: {str(e)}")
        
        return info

    def _call_llm_for_description(self, 
                                   code_content: str, 
                                   file_info: Dict[str, Any],
                                   api_client: Any) -> Dict[str, Any]:
        """
        callLLMGenerateToolDescription（JSONFormat）

        Args:
            code_content: Code content
            file_info: FileInfo
            api_client: API client

        Returns:
            ToolDescription dict
        """
        # ExtractFunctionInfouseprompt
        functions_info = []
        for func in file_info.get('functions', []):
            func_name = func.get('name', '')
            func_args = func.get('args', [])
            func_doc = func.get('docstring', '')
            functions_info.append({
                'name': func_name,
                'args': func_args,
                'docstring': func_doc
            })
        
        # ExtractModuleFirstlineworkisFilename
        docstring = file_info.get('docstring', '')
        first_line = docstring.split('\n')[0] if docstring else 'ToolFile'
        
        # BuildPrompt
        prompt = f"""pleaseAnalysis/AnalyzeFollowingPythonToolCode，GeneratedetailedToolDescription。

# CodeInfo

Filename: {first_line}
ModuleDescription: {file_info.get('docstring', 'none')}
ContainsClass: {', '.join([c['name'] for c in file_info.get('classes', [])]) or 'none'}
ContainsFunction: {', '.join([f['name'] for f in file_info.get('functions', [])]) or 'none'}

# Code content

```python
{code_content}
```

# Taskneedrequirement

pleaseReturnoneitem(s)JSONobject，Formatifunder：

{{
  "function_name": "MainToolFunction名称",
  "functionality": "ToolpresentCore functionalityDescription（简洁professional，150-250字）",
  "input_parameters": [
    {{
      "name": "Arguments名",
      "type": "ArgumentsType",
      "description": "ArgumentsdetailedDescription"
    }}
  ],
  "output_results": "ToolOutputResultdetailedDescription，PackageReturn valueTypeand含义"
}}

note事项：
1. function_name: Selection最MainToolFunction名称
2. functionality: DescriptionCore functionality、Use case、Key特property
3. input_parameters: columnhasre-needArguments，fromCodeanddocstringinExtract
4. output_results: detailedDescriptionReturn valueType、Formatand含义

pleaseonlyReturnJSONobject，notneedContainsothertextDescription。"""

        try:
            response = api_client.call_llm(
                messages=[
                    {"role": "system", "content": "youisoneitem(s)professionalTechnicalDocumentation编写expert。please严格by照JSONFormatReturnToolDescription，EnsureJSONFormat正确CanParse。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3
            )
            
            content = response["choices"][0]["message"]["content"].strip()
            
            # tryExtractJSON（ProcessCancanmarkdownCodeblock）
            if '```json' in content:
                # ExtractmarkdowninJSON
                start = content.find('```json') + 7
                end = content.find('```', start)
                content = content[start:end].strip()
            elif '```' in content:
                # Extract普通CodeblockinJSON
                start = content.find('```') + 3
                end = content.find('```', start)
                content = content[start:end].strip()
            
            # ParseJSON
            try:
                tool_description = json.loads(content)
            except json.JSONDecodeError as e:
                # JSONParseFailed，抛Exceptionin断
                error_msg = f"LLMReturnContentnoneParseisJSON。Error: {str(e)}\nReturnContent:\n{content[:500]}"
                raise Exception(error_msg)
            
            # Validatemustneedfieldstoreat
            required_fields = ['function_name', 'functionality', 'input_parameters', 'output_results']
            missing_fields = [field for field in required_fields if field not in tool_description]
            
            if missing_fields:
                raise Exception(f"LLMReturnJSONmissingmustneedfield: {', '.join(missing_fields)}\nReturnContent: {json.dumps(tool_description, ensure_ascii=False)}")
            
            # ValidateDataType
            if not isinstance(tool_description['input_parameters'], list):
                raise Exception(f"input_parameters RequiredisListType，currentType: {type(tool_description['input_parameters'])}")
            
            return tool_description
            
        except Exception as e:
            raise Exception(f"LLMcallFailed: {str(e)}")
