"""
ToolBuildandTestModule
Responsible forToolAnalysis/Analyze、Generate、Test
"""

import os
import uuid
import json
import re
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
from dotenv import load_dotenv

from .code_gen_executor import CodeGenerator
from .api_client import APIClient
from .code_execuagent import HierarchicalClient


class ToolBuilder:
    """ToolBuildandTestToolClass"""

    def __init__(self, 
                 api_key: str = None,
                 provider: str = 'deepseek',
                 api_client: Optional[APIClient] = None,
                 code_generator: Optional[CodeGenerator] = None,
                 output_dir: str = "./generated_tools"):
        """
        InitializeToolBuild

        Args:
            api_key: API key
            provider: LLMProvider ('deepseek', 'kimi', 'qwen', 'azure', 'auto')
            api_client: API clientinstance（Optional，notprovidethenautoCreate）
            code_generator: CodeGenerateinstance（Optional，notprovidethenautoCreate）
            output_dir: GenerateToolOutputDirectory
        """
        self.provider = provider
        self.api_key = api_key
        self.output_dir = output_dir
        
        # CreateOutputDirectory
        os.makedirs(output_dir, exist_ok=True)
        
        # InitializeorUsingprovideapi_client
        if api_client is None:
            if api_key is None:
                raise ValueError("Requiredprovideapi_keyorapi_client")
            self.api_client = APIClient(api_key=api_key, provider=provider)
        else:
            self.api_client = api_client
        
        # InitializeorUsingprovidecode_generator
        if code_generator is None:
            self.code_generator = CodeGenerator(
                provider=provider,
                api_key=api_key,
                api_client=self.api_client
            )
        else:
            self.code_generator = code_generator

    def generate_tool_prompts(self, 
                             plan: str, 
                             project_goal: str, 
                             available_tools_description: str) -> List[Dict[str, str]]:
        """
        Based ondetailedPlanandalreadyhastoolsCorrespondingDescription，Generate还missingtoolCorrespondingDescriptionpromptContent
        这someContentwill会workiscode_generatorInputprompt，引导其GenerateToolFile，notenotcanandalreadyhasToolre-复

        Args:
            plan: detailedPlan
            project_goal: ProjectGoal
            available_tools_description: alreadyhasToolDescription

        Returns:
            ToolpromptList [{'name': '...', 'description': '...', 'prompt': '...'}, ...]
        """
        print("StartAnalysis/AnalyzeNeedBuildTool...")

        analysis_prompt = f"""presenthasavailableTool：
{available_tools_description}

ProjectGoal：
{project_goal}

detailedPlan：
{plan}

pleaseworkisprofessionalToolPlanningexpert，Analysis/Analyzeon述Plan，JudgmentisnoNeedBuildnewproduction-gradeToolFunction。

# Analysis/Analyzeneedrequirement

⚠️ **re-needoriginalthen**：
1. **避免re-复**：notneedre-复alreadyhasToolFunctionality，充利usepresenthasTool
2. **mustneedpropertyJudgment**：onlyPlanningPlaninClearNeed但presenthasToolnonefullsufficientnewTool
3. **production-gradestandard**：PlanningToolRequired符productionEnvironmentneedrequirement

IfpresenthasToolalready经sufficient够，pleaseReply"noneneedBuildnewTool"。

# OutputFormat

IfNeedBuildnewTool，pleasewithJSONFormatcolumneachitem(s)NeedBuildTool：

```json
[
    {{
        "name": "ToolFunction名称（Usingsnake_case命名）",
        "description": "ToolFunctionality简needDescription（1-2句话）",
        "prompt": "detailedFunctionalityneedrequirementDescription，这willworkisCodeGenerateprompt，RequiredContainsFollowingContent：\\n\\n1. **Core functionality**：ClearDescriptionToolneedpresentCore functionality\\n2. **Input parameters**：detailedcolumnhasInput parameters、Type、Defaultvalue、must选/Optional\\n3. **Return value**：ClearReturn valueStructure，RequiredReturnstandardinfoDictionary{{\\n   'result': 'MainResult',\\n   'process_log': ['Steps1', 'Steps2'],\\n   'saved_files': [{{'path': 'FilePath', 'description': 'FileDescription'}}],\\n   'status': 'success'/'failed',\\n   'error': None/'ErrorInfo'\\n}}\\n4. **Use case**：DescriptionTool典型Use caseandshoulduse范围\\n5. **Edge case handling**：DescriptionNeedProcessExceptioncaseandedgeentry件\\n6. **Dependencies**：columnNeedThird库（ifpandas, numpyetc.）\\n7. **Performance requirements**：DescriptionpropertycanMetrics（ifProcesstime、Data量Limit）\\n8. **Test requirements**：DescriptionNeedContainsTestuseexample（Normal、edge、Exception）"
    }},
    ...
]
```

# production-gradeToolPlanningstandard

eachitem(s)ToolpromptRequiredsufficient够detailed，ContainsFollowingneed素：

✅ **FunctionalityClearproperty**：
   - ClearDescriptionToolneed解决concreteissue
   - ClearTool职责范围andedge
   - DescriptionToolInputOutputFormat

✅ **Technical规格**：
   - RequiredReturnstandardinfoDictionaryFormat
   - SpecifyNeedTypeprompt（typingModule）
   - DescriptionErrorProcess策略

✅ **qualityneedrequirement**：
   - RequiredContainscompletedocstring
   - RequiredhasLogging（loggingModule）
   - RequiredhasTestCode（atif __name__ == "__main__"in）

✅ **Canmaintainability**：
   - CodeRequired符PEP 8standard
   - Functionsingleone职责originalthen
   - ClearCommentandDocumentation

# example

```json
[
    {{
        "name": "data_processor",
        "description": "ProcessCSVData file，Perform清洗、ConvertandStatisticsAnalysis/Analyze",
        "prompt": "# Core functionality\\npresentoneitem(s)CSVDataProcessTool，can够ReadingCSVFile，PerformData清洗、TypeConvertandStatisticsAnalysis/Analyze。\\n\\n# Input parameters\\n- file_path (str, must选): CSVFileforPath\\n- encoding (str, Optional, Default'utf-8'): File编码\\n- skip_rows (int, Optional, Default0): Skiplinecount\\n- columns (List[str], Optional): NeedProcesscolumn nameList，None表Processhascolumn\\n\\n# Return value\\nRequiredReturnstandardinfoDictionary：\\n{{\\n    'result': {{\\n        'total_rows': int,\\n        'valid_rows': int,\\n        'statistics': dict,\\n        'output_file': str\\n    }},\\n    'process_log': ['Steps1: ReadingFile', 'Steps2: Data清洗', ...],\\n    'saved_files': [\\n        {{'path': '/absolute/path/to/cleaned_data.csv', 'description': '清洗afterData'}},\\n        {{'path': '/absolute/path/to/statistics.json', 'description': 'StatisticsResult'}}\\n    ],\\n    'status': 'success',\\n    'error': None\\n}}\\n\\n# Use case\\n- batchProcessExperimentData\\n- DataqualityCheck\\n- GenerateDataStatisticsReport\\n\\n# Edge case handling\\n- Filenotstoreat：ReturnErrorInfo\\n- emptyFile：ReturnemptyResult但status='success'\\n- 编码Error：try常见编码autoDetection\\n- 缺失value：UsingpandasfillnaProcess\\n\\n# Dependencies\\nimport pandas as pd\\nimport json\\nimport logging\\nfrom typing import Dict, Any, List, Optional\\nfrom pathlib import Path\\n\\n# Performance requirements\\n- SupportProcess10MBwithwithinCSVFile\\n- Processtimenot超过30sec\\n- withinstore占use（UsingchunkReadinglargeFile）\\n\\n# Test requirements\\nTestCodeRequiredContains：\\n1. Normalcase：standardCSVFileProcess\\n2. edge case：emptyFile、singlelineFile\\n3. Exceptioncase：Filenotstoreat、FormatError\\n\\nLog output totest_data_processor.logFile"
    }}
]
```

onlyReturnJSONContent，notneedhasothertext。"""

        try:
            print("callAPIAnalysis/AnalyzeToolneedrequirement...")
            response = self.api_client.call_llm(
                messages=[
                    {"role": "system", "content": "youisoneitem(s)professionalToolAnalysis/Analyzeexpert，longAnalysis/AnalyzeProjectneedrequirementandDesign适ToolFunction。避免re-复alreadyhasTool。"},
                    {"role": "user", "content": analysis_prompt}
                ],
                temperature=0.3,
            )
            
            content = response["choices"][0]["message"]["content"].strip()
            print(f"APIReturnContentlong: {len(content)} characters")

            # CheckisnononeneedBuildnewTool
            if "noneneedBuildnewTool" in content or "no new tools needed" in content.lower():
                print("Analysis/AnalyzeResult: noneneedBuildnewTool")
                return []

            # ExtractJSON
            json_match = re.search(r'\[.*\]', content, re.DOTALL)
            if json_match:
                tool_specs = json.loads(json_match.group(0))
                print(f"SuccessParse {len(tool_specs)} item(s)ToolDefinition")
                return tool_specs
            else:
                print("Warning: noneParseToolAnalysis/AnalyzeResult，notfindtoJSONFormat")
                return []

        except Exception as e:
            print(f"Error: ToolAnalysis/AnalyzeFailed - {str(e)}")
            import traceback
            traceback.print_exc()
            return []

    def tool_construction(self, tool_prompts: List[Dict[str, str]]) -> List[Dict[str, Any]]:
        """
        Based ongenerate_tool_promptsGenerateprompts，callcode_generator.pyGenerateCorrespondingToolFile

        Args:
            tool_prompts: generate_tool_promptsReturnToolpromptList

        Returns:
            GenerateToolInfoList [{'name': '...', 'filepath': '...', 'success': True/False, ...}, ...]
        """
        if not tool_prompts:
            print("nohasNeedBuildTool")
            return []

        print(f"StartBuild {len(tool_prompts)} item(s)Tool...")
        
        try:
            # callcode_generatorgenerate_tools_by_your_promptsMethod（sync）
            results = self.code_generator.generate_tools_by_your_prompts(
                tool_prompts=tool_prompts,
                path=self.output_dir
            )
            
            print(f"ToolBuildComplete，SuccessGenerate {len(results)} item(s)ToolFile")
            
            # standard化ResultFormat:willfile_pathConvertisfilepath
            for result in results:
                if result.get('success'):
                    # code_generatorReturnisfile_path，Here统one改isfilepath
                    filepath = result.get('file_path')
                    result['filepath'] = filepath
                    result['filename'] = os.path.basename(filepath) if filepath else None
                    
                    # AddnewReturnfield
                    result['attempts'] = result.get('attempts', 0)
                    result['duration'] = result.get('duration', 0.0)
                    result['log_file'] = result.get('log_file', '')
                    
                    print(f"  ✓ {result['name']}: {filepath}")
                    print(f"    try次count: {result['attempts']}, 耗when: {result['duration']:.2f}sec")
                else:
                    print(f"  ✗ {result['name']}: Generation failed - {result.get('error', 'not知Error')}")
            
            return results
            
        except Exception as e:
            print(f"Error: Tool construction failed - {str(e)}")
            import traceback
            traceback.print_exc()
            return []

    async def tool_tests(self, 
                        tool_files: List[Dict[str, Any]], 
                        workspace: str,
                        provider: str = None,
                        api_key: str = None) -> List[Dict[str, Any]]:
        """
        callcode_execuagent.pyPerformToolExecute/ExecutionTest（asyncMethod）

        Args:
            tool_files: tool_constructionReturnToolFileInfoList
            workspace: WorkspacePath（RequiredSpecify，hasFileSaveat此Directory）
            provider: LLMProvider（Optional，DefaultUsingInitializewhenprovider）
            api_key: API key（Optional，DefaultUsingInitializewhenapi_key）

        Returns:
            TestResultList [{'name': '...', 'success': True/False, 'output': '...', ...}, ...]
        """
        
        if not tool_files:
            print("nohasNeedTestTool")
            return []
        
        # EnsureworkspaceDirectorystoreat
        os.makedirs(workspace, exist_ok=True)

        # APIConfiguration
        API_CONFIGS = {
            'deepseek': {
                'base_url': 'https://api.deepseek.com',
                'chat_model': 'deepseek-chat',
                'code_model': 'deepseek-coder'
            },
            'azure': {
                'base_url': None,  # Provided by user
                'chat_model': None,  # Provided by user
                'code_model': None   # Provided by user
            },
            'kimi': {
                'base_url': 'https://api.moonshot.cn/v1',
                'chat_model': 'kimi-k2-0905-preview',
                'code_model': 'kimi-k2-0905-preview'
            },
            'qwen': {
                'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
                'chat_model': 'qwen3-max',
                'code_model': 'qwen3-coder-plus'
            }
        }

        # LoadEnvironmentVariable
        load_dotenv()
        
        # determineproviderandapi_key
        provider = provider or self.provider
        api_key = api_key or self.api_key
        
        # Processprovider='auto'case
        if provider == "auto":
            provider = "qwen"  # DefaultUsingqwen
        
        # CreateHierarchicalClient (newArguments签名: provider, api_key, api_base, api_version, meta_model, exec_model)
        client = HierarchicalClient(
            provider=provider,
            api_key=api_key,
        )

        # determineProjectrootDirectory（更健壮识别logic）
        current_dir = Path(os.getcwd())
        
        # towardonFindContains 'server' Directory父Directory
        project_root = current_dir
        max_depth = 3  # 最multitowardonFind3layer
        for _ in range(max_depth):
            if (project_root / "server").exists():
                break
            if project_root.parent == project_root:  # alreadytoreachrootDirectory
                break
            project_root = project_root.parent
        
        # If仍notfindto，UsingcurrentDirectory父Directory（return退Plan）
        if not (project_root / "server").exists():
            project_root = current_dir.parent if current_dir.name in ['tests', 'tests0'] else current_dir

        print(f"current工workDirectory: {current_dir}")
        print(f"ProjectrootDirectory: {project_root}")

        # ConnecttoserverTool
        default_server_dir = project_root / "server"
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

        print(f"ServerDirectory: {default_server_dir}")
        print(f"ServerDirectorystoreat: {default_server_dir.exists()}")

        try:
            await client.connect_to_servers(servers_path)
            print(f"alreadyConnectto {len(servers_path)} item(s)serverTool")
            
            test_results = []
            
            # Testeachitem(s)ToolFile
            for i, tool_info in enumerate(tool_files, 1):
                if not tool_info.get('success'):
                    print(f"SkipFailedTool: {tool_info.get('name', 'unknown')}")
                    test_results.append({
                        'name': tool_info.get('name', 'unknown'),
                        'success': False,
                        'error': 'ToolGeneration failed，SkipTest'
                    })
                    continue
                
                tool_name = tool_info.get('name', f'tool_{i}')
                file_path = tool_info.get('filepath', '')
                
                if not file_path or not os.path.exists(file_path):
                    print(f"ToolFilenotstoreat: {file_path}")
                    test_results.append({
                        'name': tool_name,
                        'success': False,
                        'error': f'ToolFilenotstoreat: {file_path}'
                    })
                    continue
                
                print(f"\nTestTool {i}/{len(tool_files)}: {tool_name}")
                print(f"FilePath: {file_path}")
                
                # ConstructionTestissue
                question = f"please帮我Execute/Execution{os.path.basename(file_path)}，该CodeinContainsTestContent，Ifwrongplease纠正Codeandre-newExecute/Execution，直toSuccessis止。notenotneed额outsidesingle独new建TestscriptPerformTest， hasmodifyandTestNeedat该scriptwithinPerform。"
                
                # Usingworkspaceworkis工workDirectoryandTaskID
                task_id = workspace
                
                try:
                    # Execute/ExecutionTest
                    execution_result = await client.process_query(question, file_path, task_id)
                    
                    # process_query Returncharactersstring，NeedJudgmentExecute/ExecutionisnoSuccess
                    if isinstance(execution_result, str):
                        # charactersstringFormat:DirectlyAnalysis/AnalyzeContentJudgmentSuccess/Failed
                        output_message = execution_result
                        is_success = "Execution succeeded" in execution_result or "Success" in execution_result or "✓" in execution_result
                        modified_files = []
                        target_file = None
                    else:
                        # DictionaryFormat（towardafter兼容）
                        is_success = execution_result.get('success', False)
                        output_message = execution_result.get('message', '')
                        modified_files = execution_result.get('modified_files', [])
                        target_file = execution_result.get('target_file')
                    
                    if is_success:
                        print(f"✓ TestThrough: {tool_name}")
                        print(f"Execution result: {output_message[:200]}..." if len(output_message) > 200 else f"Execution result: {output_message}")
                        
                        # IfhasmodifyFile，willLastoneitem(s)modifyFileoverrideTarget file
                        if modified_files and target_file:
                            last_modified_file = modified_files[-1]
                            print(f"  📝 DetectedCodemodify，willUpdateTarget file:")
                            print(f"    源File: {last_modified_file}")
                            print(f"    Target file: {target_file}")
                            
                            try:
                                # copymodifyafterFiletoGoal位置
                                import shutil
                                shutil.copy2(last_modified_file, target_file)
                                print(f"  ✓ alreadywillmodifyafterCodeoverrideto: {target_file}")
                            except Exception as copy_error:
                                print(f"  ⚠️  FileoverrideFailed: {str(copy_error)}")
                        
                        test_results.append({
                            'name': tool_name,
                            'filepath': file_path,
                            'success': True,
                            'output': output_message,
                            'modified_files': modified_files,
                            'target_file': target_file
                        })
                    else:
                        print(f"✗ TestnotSuccess: {tool_name}")
                        print(f"Execute/ExecutionInfo: {output_message[:200]}..." if len(output_message) > 200 else f"Execute/ExecutionInfo: {output_message}")
                        
                        test_results.append({
                            'name': tool_name,
                            'filepath': file_path,
                            'success': False,
                            'output': output_message,
                            'error': 'Execute/ExecutionnotreachtoSuccessStatus',
                            'modified_files': modified_files,
                            'target_file': target_file
                        })
                    
                except Exception as e:
                    print(f"✗ TestFailed: {tool_name} - {str(e)}")
                    test_results.append({
                        'name': tool_name,
                        'filepath': file_path,
                        'success': False,
                        'error': str(e)
                    })
            
            return test_results
            
        except Exception as e:
            print(f"Error: ToolTestFailed - {str(e)}")
            import traceback
            traceback.print_exc()
            return []
            
        finally:
            # CleanclientConnect
            try:
                await client.cleanup()
                print("alreadyCleanclientConnect")
            except:
                pass

    def tools_enhance(self, 
                     original_prompts: List[Dict[str, str]], 
                     tool_code_paths: List[str], 
                     test_report_paths: List[str]) -> List[Dict[str, Any]]:
        """
        enhancedmultiitem(s)notreachtoproduction-gradeTool

        Args:
            original_prompts: originalstartToolpromptList
            tool_code_paths: ToolCodeFilePathList
            test_report_paths: TestReportFilePathList

        Returns:
            enhancedResultList，eachitem(s)元素Contains:
                - name: Tool name
                - success: isnoSuccess
                - file_path: enhancedFilePath
                - error: ErrorInfo（Ifhas）
        """
        if not original_prompts or not tool_code_paths or not test_report_paths:
            print("Warning: enhancedArgumentsisempty")
            return []
        
        if len(original_prompts) != len(tool_code_paths) or len(original_prompts) != len(test_report_paths):
            print(f"Error: ArgumentslongnotMatch - prompts:{len(original_prompts)}, codes:{len(tool_code_paths)}, reports:{len(test_report_paths)}")
            return []
        
        print(f"\n{'='*80}")
        print(f"Startenhanced {len(original_prompts)} item(s)Tool...")
        print(f"{'='*80}\n")
        
        results = []
        
        for i, (prompt, code_path, report_path) in enumerate(zip(original_prompts, tool_code_paths, test_report_paths), 1):
            tool_name = prompt.get('name', f'tool_{i}')
            print(f"\n[{i}/{len(original_prompts)}] enhancedTool: {tool_name}")
            print(f"  CodePath: {code_path}")
            print(f"  ReportPath: {report_path}")
            
            try:
                # callcode_generatortool_enhanceMethod
                enhance_result = self.code_generator.tool_enhance(
                    original_prompt=prompt,
                    tool_code_path=code_path,
                    test_report_path=report_path
                )
                
                results.append({
                    'name': tool_name,
                    'success': enhance_result['success'],
                    'file_path': enhance_result.get('file_path'),
                    'error': enhance_result.get('error')
                })
                
                if enhance_result['success']:
                    print(f"  ✓ {tool_name} enhancedSuccess")
                else:
                    print(f"  ✗ {tool_name} enhancedFailed: {enhance_result.get('error', 'not知Error')}")
                    
            except Exception as e:
                print(f"  ✗ {tool_name} enhancedException: {str(e)}")
                results.append({
                    'name': tool_name,
                    'success': False,
                    'file_path': None,
                    'error': str(e)
                })
        
        success_count = sum(1 for r in results if r['success'])
        print(f"\n{'='*80}")
        print(f"ToolenhancedComplete: {success_count}/{len(results)} Success")
        print(f"{'='*80}\n")
        
        return results

    def tools_test_report(self, test_results: List[Dict[str, Any]], tool_prompts: List[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        calllargeModel，Analysis/AnalyzeTestResult，GenerateToolTestReport，andJudgmentisnoCanwithEnterproductionEnvironment

        Args:
            test_results: tool_testsReturnTestResultList
            tool_prompts: generate_tool_promptsReturnToolpromptList（Optional）

        Returns:
            ReportInfoDictionary，Contains：
            {
                'summary': {
                    'total': int,
                    'passed': int,
                    'failed': int,
                    'production_ready': int
                },
                'tools': [
                    {
                        'name': str,
                        'tool_path': str,
                        'report_path': str,
                        'production_ready': bool,
                        'production_ready_reason': str,
                        'test_status': 'passed'/'failed',
                        'code_quality_score': int (1-5),
                        'test_coverage_score': int (1-5)
                    },
                    ...
                ],
                'summary_report_path': str
            }
        """
        if not test_results:
            print("nohasTestResultCanwithAnalysis/Analyze")
            return {
                'summary': {'total': 0, 'passed': 0, 'failed': 0, 'production_ready': 0},
                'tools': [],
                'summary_report_path': None
            }

        print(f"\n{'='*80}")
        print("StartGenerateToolTestReport...")
        print(f"{'='*80}\n")

        # Createtool_promptsDictionarymapping（ConvenientFind）
        tool_prompts_dict = {}
        if tool_prompts:
            for prompt in tool_prompts:
                tool_prompts_dict[prompt['name']] = prompt

        # 收集hasToolCodeandTestLog
        tools_data = []
        
        for result in test_results:
            tool_name = result.get('name', 'unknown')
            filepath = result.get('filepath', '')
            success = result.get('success', False)
            output = result.get('output', '')
            
            # GetCorrespondingtool_prompt
            tool_prompt = tool_prompts_dict.get(tool_name, {})
            
            # ReadingToolCode
            tool_code = ""
            if filepath and os.path.exists(filepath):
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        tool_code = f.read()
                    print(f"✓ alreadyReadingToolCode: {tool_name} ({len(tool_code)} characters)")
                except Exception as e:
                    print(f"✗ ReadingToolCodeFailed: {tool_name} - {str(e)}")
                    tool_code = f"[noneReadingCodeFile: {str(e)}]"
            else:
                tool_code = "[ToolFilenotstoreat]"
                print(f"⚠ ToolFilenotstoreat: {filepath}")

            # FindCorrespondingTestLogFile
            test_log = ""
            if filepath:
                # LogFile命名规then：test_<tool_name>.log
                log_dir = Path(filepath).parent
                log_filename = f"test_{tool_name}.log"
                log_path = log_dir / log_filename
                
                if log_path.exists():
                    try:
                        with open(log_path, 'r', encoding='utf-8') as f:
                            test_log = f.read()
                        print(f"✓ alreadyReadingTestLog: {log_path.name} ({len(test_log)} characters)")
                    except Exception as e:
                        print(f"✗ ReadingTestLogFailed: {log_path} - {str(e)}")
                        test_log = f"[noneReadingLogFile: {str(e)}]"
                else:
                    print(f"⚠ notfindtoTestLog: {log_filename}")
                    test_log = "[notfindtoTestLogFile]"

            tools_data.append({
                'name': tool_name,
                'code': tool_code,
                'log': test_log,
                'filepath': filepath,
                'success': success,
                'output': output,
                'tool_prompt': tool_prompt,  # store储wholeitem(s)tool_promptDictionary
                'tool_description': tool_prompt.get('description', '') if tool_prompt else ''
            })

        # iseachitem(s)ToolGeneratestandaloneReportandGetproduction-readyEvaluation
        all_reports = []
        tools_info = []
        
        print(f"\ncalllargeModeliseachitem(s)ToolGeneratestandaloneTestReport...")
        
        for i, tool_data in enumerate(tools_data, 1):
            tool_name = tool_data['name']
            print(f"\n[{i}/{len(tools_data)}] Analysis/Analyze {tool_name}...")
            
            try:
                # issingleitem(s)ToolBuildAnalysis/Analyzeprompt（needrequirementJSONFormatReturn）
                single_tool_prompt = self._build_single_tool_json_prompt(tool_data)
                
                # calllargeModelGenerateStructure化Analysis/AnalyzeResult
                response = self.api_client.call_llm(
                    messages=[
                        {"role": "system", "content": "youisoneitem(s)professionalCodeTestAnalysis/Analyzeexpert。please严格by照JSONFormatReturnAnalysis/AnalyzeResult，notneedContains任othertextDescription。"},
                        {"role": "user", "content": single_tool_prompt}
                    ],
                    temperature=0.3,
                )
                
                content = response["choices"][0]["message"]["content"].strip()
                
                # ExtractJSONContent
                json_match = re.search(r'\{.*\}', content, re.DOTALL)
                if json_match:
                    analysis_result = json.loads(json_match.group(0))
                    print(f"  ✓ Analysis/AnalyzeComplete")
                else:
                    raise ValueError("noneParseJSONFormatAnalysis/AnalyzeResult")
                
                # GenerateMarkdownReport
                markdown_report = self._generate_markdown_report(tool_name, tool_data, analysis_result)
                
                # SaveMarkdownReport
                report_filename = f"test_report_{tool_name}.md"
                report_path = Path(self.output_dir) / report_filename
                
                try:
                    with open(report_path, 'w', encoding='utf-8') as f:
                        f.write(markdown_report)
                    print(f"  ✓ ReportalreadySave: {report_filename}")
                    
                    # RecordToolInfo
                    tool_info = {
                        'name': tool_name,
                        'tool_path': str(tool_data['filepath']),
                        'report_path': str(report_path),
                        'production_ready': analysis_result.get('production_ready', False),
                        'production_ready_reason': analysis_result.get('production_ready_reason', ''),
                        'test_status': 'passed' if tool_data['success'] else 'failed',
                        'code_quality_score': analysis_result.get('code_quality_score', 0),
                        'test_coverage_score': analysis_result.get('test_coverage_score', 0),
                        'summary': analysis_result.get('summary', '')
                    }
                    tools_info.append(tool_info)
                    
                    print(f"  {'✅' if tool_info['production_ready'] else '❌'} production-ready: {tool_info['production_ready']}")
                    print(f"  📊 Codequality: {tool_info['code_quality_score']}/5")
                    print(f"  🧪 Testoverride: {tool_info['test_coverage_score']}/5")
                    
                except Exception as e:
                    print(f"  ⚠ SaveReportFailed: {str(e)}")
                    tools_info.append({
                        'name': tool_name,
                        'tool_path': str(tool_data['filepath']),
                        'report_path': None,
                        'production_ready': False,
                        'production_ready_reason': f'SaveReportFailed: {str(e)}',
                        'test_status': 'failed',
                        'code_quality_score': 0,
                        'test_coverage_score': 0,
                        'summary': ''
                    })
                
                all_reports.append({
                    'tool_name': tool_name,
                    'report': markdown_report,
                    'file': report_filename,
                    'analysis': analysis_result
                })
                
            except Exception as e:
                error_msg = f"Analysis/AnalyzeFailed: {str(e)}"
                print(f"  ✗ {error_msg}")
                
                tools_info.append({
                    'name': tool_name,
                    'tool_path': str(tool_data['filepath']),
                    'report_path': None,
                    'production_ready': False,
                    'production_ready_reason': error_msg,
                    'test_status': 'failed',
                    'code_quality_score': 0,
                    'test_coverage_score': 0,
                    'summary': error_msg
                })
                
                all_reports.append({
                    'tool_name': tool_name,
                    'report': f"# {tool_name} TestReport\n\n❌ {error_msg}",
                    'file': None,
                    'analysis': {}
                })

        # GeneratesummaryReport
        print(f"\nGeneratesummaryReport...")
        
        # Calculate/CalculationStatisticsData
        total_tools = len(tools_info)
        passed_count = sum(1 for t in tools_info if t['test_status'] == 'passed')
        failed_count = total_tools - passed_count
        production_ready_count = sum(1 for t in tools_info if t['production_ready'])
        all_production_ready = production_ready_count == total_tools and passed_count == total_tools
        
        summary_parts = []
        
        # basicStatistics
        summary_parts.append(f"# ToolTestReportsummary\n")
        summary_parts.append(f"\n## TestStatistics\n")
        summary_parts.append(f"- totalToolcount: {total_tools}")
        summary_parts.append(f"- TestThrough: {passed_count}")
        summary_parts.append(f"- TestFailed: {failed_count}")
        summary_parts.append(f"- Success率: {(passed_count/total_tools*100):.1f}%\n")
        summary_parts.append(f"\n## production-readyEvaluation\n")
        summary_parts.append(f"- production-readyTool: {production_ready_count}/{total_tools}")
        summary_parts.append(f"- overallEvaluation: {'✅ CanEnterproduction' if all_production_ready else '❌ Need进one步improve'}\n")
        
        # ToolList
        summary_parts.append(f"\n## ToolList\n")
        for tool_info in tools_info:
            status_icon = "✅" if tool_info['production_ready'] else "❌"
            summary_parts.append(f"- {status_icon} **{tool_info['name']}** - quality:{tool_info['code_quality_score']}/5, override:{tool_info['test_coverage_score']}/5")
            if tool_info['report_path']:
                summary_parts.append(f"  - Report: `{Path(tool_info['report_path']).name}`")
        
        # AddhasstandaloneReportContent
        summary_parts.append(f"\n---\n")
        
        for report_data in all_reports:
            summary_parts.append(f"\n## {report_data['tool_name']} detailedReport\n")
            summary_parts.append(report_data['report'])
            summary_parts.append("\n\n---\n")
        
        # SavesummaryReport
        summary_report = "\n".join(summary_parts)
        summary_path = Path(self.output_dir) / "test_summary_report.md"
        
        try:
            with open(summary_path, 'w', encoding='utf-8') as f:
                f.write(summary_report)
            print(f"✓ summaryReportalreadySave: {summary_path}")
        except Exception as e:
            print(f"⚠ SavesummaryReportFailed: {str(e)}")
            summary_path = None

        # 打印Reportneed
        print(f"\n{'='*80}")
        print("TestReportGenerateComplete")
        print(f"{'='*80}")
        print(f"✓ standaloneReportcount: {len(tools_info)}")
        for tool_info in tools_info:
            if tool_info['report_path']:
                print(f"  - {Path(tool_info['report_path']).name}")
        print(f"✓ summaryReport: {Path(summary_path).name if summary_path else 'N/A'}")
        print(f"✓ production-ready: {production_ready_count}/{total_tools}")
        print(f"{'='*80}\n")

        # ReturnStructure化Data
        return {
            'summary': {
                'total_tools': total_tools,
                'passed': passed_count,
                'failed': failed_count,
                'success_rate': round(passed_count/total_tools*100, 1) if total_tools > 0 else 0,
                'production_ready_count': production_ready_count,
                'all_production_ready': all_production_ready
            },
            'tools': tools_info,
            'summary_report_path': str(summary_path) if summary_path else None
        }

    def _build_single_tool_report_prompt(self, tool_data: Dict[str, Any]) -> str:
        """
        Buildsingleitem(s)ToolTestReportAnalysis/Analyzeprompt

        Args:
            tool_data: singleitem(s)ToolData（ContainsCode、Logetc.Info）

        Returns:
            Analysis/Analyzepromptcharactersstring
        """
        prompt = f"""pleaseworkisprofessionalCodeTestAnalysis/Analyzeexpert，Analysis/AnalyzeFollowingToolTestResult，GeneratedetailedTestReport。

# ToolInfo

**Tool name**: {tool_data['name']}
**FilePath**: `{tool_data['filepath']}`

# Analysis/Analyzeneedrequirement

1. **CodequalityEvaluation**：
   - CodeStructureisnoClear
   - isnofollowPythonBest践
   - isnohas明显bugorpotentialatissue
   - CodeCan读propertyandCanmaintainability

2. **TestResult Analysis**：
   - TestisnoThrough
   - IfFailed，Analysis/AnalyzeFailedreason
   - isnohasErrororException
   - Execute/ExecutionprocessisnoNormal

3. **FunctionalitypresentEvaluation**：
   - Toolisnopresent预期Functionality
   - InputOutputisno符预期
   - isnohas遗漏edge case

4. **improvementSuggestions**：
   - ifoptimizeCode
   - ifimprovementTest
   - potentialatimprovementtoward

# ReportFormatneedrequirement

pleaseUsingMarkdownFormatGenerateReport，ContainsFollowingpartial：

```markdown
# {tool_data['name']} - TestReport

## 📊 Test概览

- **Tool name**: {tool_data['name']}
- **FilePath**: `{tool_data['filepath']}`
- **TestStatus**: ✅ Through / ❌ Failed
- **Codelinecount**: <linecount>
- **Test日期**: <currenttime>

## 📝 CodequalityAnalysis/Analyze

**whole体评**: ⭐⭐⭐⭐⭐ (1-5星)

**CodeStructure**:
- <evaluationCodegroup织Structure>

**Best践follow**:
- <evaluationisnofollowPythonstandard>

**potentialatissue**:
- <columnFoundissue>

## 🧪 TestResult Analysis

**Execute/ExecutionStatus**: <detailedDescription>

**Testoverride**:
- <EvaluationTestoverridecase>

**ErrorAnalysis/Analyze** (Ifhas):
- <detailedAnalysis/AnalyzeErrorreason>

## ⚙️ FunctionalitypresentEvaluation

**Core functionality**:
- <columnandEvaluationCore functionality>

**InputOutput**:
- <EvaluationInputOutput正确property>

**Edge case handling**:
- <Evaluationedge caseProcess>

## 💡 improvementSuggestions

### Codeoptimize
- <concreteCodeimprovementSuggestions>

### Testimprovement
- <TestRelatedimprovementSuggestions>

### Functionalityenhanced
- <Functionality扩展Suggestions>

## 📋 Summary

<overallevaluationand结论>
```

# 待Analysis/AnalyzeToolData

## ToolCode

```python
{tool_data['code'][:3000]}{'...(Codetoo longalreadytruncate)' if len(tool_data['code']) > 3000 else ''}
```

## TestLog

```
{tool_data['log'][:2000]}{'...(Logtoo longalreadytruncate)' if len(tool_data['log']) > 2000 else ''}
```

{'='*80}

pleasebased onwithonInfo，GeneratecompleteTestReport。note：
- need客观公正地EvaluationToolquality
- 指concreteissueandimprovementtoward
- IfTestFailed，needAnalysis/Analyzerootreason
- provideCanworkimprovementSuggestions
- Reportneeddetailed且has针forproperty
"""
        return prompt

    def _build_summary_report(self, tools_data: List[Dict[str, Any]], all_reports: List[Dict[str, Any]]) -> str:
        """
        BuildsummaryTestReport

        Args:
            tools_data: hasToolData
            all_reports: hasToolstandaloneReport

        Returns:
            summaryReportContent
        """
        from datetime import datetime
        
        # StatisticsData
        total_tools = len(tools_data)
        passed_tools = sum(1 for tool in tools_data if tool.get('success', False))
        failed_tools = total_tools - passed_tools
        pass_rate = (passed_tools / total_tools * 100) if total_tools > 0 else 0
        
        # GenerateReport
        report = f"""# ToolTestsummaryReport

## 📊 Test概览

- **Testtime**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
- **TestToolcount**: {total_tools}
- **✅ Throughcount**: {passed_tools}
- **❌ Failedcount**: {failed_tools}
- **Through率**: {pass_rate:.1f}%

## 📁 standaloneReportFile

"""
        
        # columnhasstandaloneReportFile
        for i, report_info in enumerate(all_reports, 1):
            status_icon = "✅" if any(t['name'] == report_info['tool_name'] and t.get('success', False) for t in tools_data) else "❌"
            report_file = report_info.get('file', 'notGenerate')
            report += f"{i}. {status_icon} **{report_info['tool_name']}**: [{report_file}](./{report_file})\n"
        
        report += f"""
## 📝 ToolList

| # | Tool name | Status | ReportFile |
|---|---------|------|---------|
"""
        
        for i, report_info in enumerate(all_reports, 1):
            tool_name = report_info['tool_name']
            tool_success = any(t['name'] == tool_name and t.get('success', False) for t in tools_data)
            status = "✅ Through" if tool_success else "❌ Failed"
            report_file = report_info.get('file', 'notGenerate')
            report += f"| {i} | `{tool_name}` | {status} | [{report_file}](./{report_file}) |\n"
        
        report += f"""
## 🎯 overallEvaluation

"""
        
        if pass_rate == 100:
            report += "🎉 **优秀！** hasToolTestallThrough，Codequality良good。\n\n"
        elif pass_rate >= 80:
            report += "👍 **良good！** largepartialToolTestThrough，fewcountNeedoptimize。\n\n"
        elif pass_rate >= 60:
            report += "⚠️ **one。** partialToolstoreatissue，Needre-点improvement。\n\n"
        else:
            report += "❌ **needimprovement！** multicountToolTestFailed，Need全CheckandRepair。\n\n"
        
        # AddSuccessandFailedToolList
        if passed_tools > 0:
            report += "### ✅ ThroughTool\n\n"
            for tool in tools_data:
                if tool.get('success', False):
                    report += f"- `{tool['name']}`\n"
            report += "\n"
        
        if failed_tools > 0:
            report += "### ❌ FailedTool\n\n"
            for tool in tools_data:
                if not tool.get('success', False):
                    report += f"- `{tool['name']}`\n"
            report += "\n"
        
        report += f"""
## 💡 Next stepSuggestions

1. **查看standaloneReport**: 点击onChain接查看eachitem(s)TooldetailedTestReport
2. **优先Repair**: 先Processing failedTool，查看concreteErrorreason
3. **CodeReview**: forThroughToolalsoneedCheckCodequalityandpotentialatissue
4. **持续improvement**: Based onReportinSuggestionsoptimizeCodepresent

## 📖 UsingDescription

- eachitem(s)Tool都hasstandalonedetailedTestReportFile：`test_report_<Tool名>.md`
- 点击on表格inChain接Canwith查看CorrespondingdetailedReport
- detailedReportContainsCodequalityAnalysis/Analyze、TestResult、FunctionalityEvaluationandimprovementSuggestions

---

*ReportGeneratetime: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""
        
        return report

    def _build_test_report_prompt(self, tools_data: List[Dict[str, Any]]) -> str:
        """
        BuildTestReportAnalysis/Analyzeprompt

        Args:
            tools_data: ToolDataList，ContainsCode、Logetc.Info

        Returns:
            Analysis/Analyzepromptcharactersstring
        """
        prompt = """pleaseworkisprofessionalCodeTestAnalysis/Analyzeexpert，Analysis/AnalyzeFollowingToolTestResult，GeneratedetailedTestReport。

# Analysis/Analyzeneedrequirement

1. **CodequalityEvaluation**：
   - CodeStructureisnoClear
   - isnofollowPythonBest践
   - isnohas明显bugorpotentialatissue
   - CodeCan读propertyandCanmaintainability

2. **TestResult Analysis**：
   - TestisnoThrough
   - IfFailed，Analysis/AnalyzeFailedreason
   - isnohasErrororException
   - Execute/ExecutionprocessisnoNormal

3. **FunctionalitypresentEvaluation**：
   - Toolisnopresent预期Functionality
   - InputOutputisno符预期
   - isnohas遗漏edge case

4. **improvementSuggestions**：
   - ifoptimizeCode
   - ifimprovementTest
   - potentialatimprovementtoward

# ReportFormatneedrequirement

pleaseUsingMarkdownFormatGenerateReport，ContainsFollowingpartial：

```markdown
# ToolTestReport

## 📊 Test概览

- **Testtime**: <currenttime>
- **TestToolcount**: <count>
- **Throughcount**: <Throughcount>
- **Failedcount**: <Failedcount>
- **Through率**: <百比>

## 📝 detailedAnalysis/Analyze

### Tool1: <Tool name>

**TestStatus**: ✅ Through / ❌ Failed

**Codequality**: ⭐⭐⭐⭐⭐ (1-5星)

**FunctionalityEvaluation**:
- <Functionality点1>
- <Functionality点2>

**issueFound**:
- <issue1>（Ifhas）
- <issue2>（Ifhas）

**improvementSuggestions**:
- <Suggestions1>
- <Suggestions2>

---

### Tool2: ...

...

## 🎯 overallEvaluation

<overallevaluation>

## 💡 optimizeSuggestions

<whole体optimizeSuggestions>

## ⚠️ note事项

<Neednoteissue>
```

# 待Analysis/AnalyzeToolData

"""

        # Addeachitem(s)ToolData
        for i, tool in enumerate(tools_data, 1):
            prompt += f"""
{'='*80}
## Tool {i}: {tool['name']}
{'='*80}

**FilePath**: `{tool['filepath']}`
**TestStatus**: {'✅ Through' if tool['success'] else '❌ Failed'}

### ToolCode:

```python
{tool['code'][:2000]}{'...(Codetoo longalreadytruncate)' if len(tool['code']) > 2000 else ''}
```

### TestLog:

```
{tool['log'][:1500]}{'...(Logtoo longalreadytruncate)' if len(tool['log']) > 1500 else ''}
```

### Execute/ExecutionOutput:

```
{tool['output'][:1000]}{'...(Outputtoo longalreadytruncate)' if len(tool['output']) > 1000 else ''}
```

"""

        prompt += """
{'='*80}

pleasebased onwithonInfo，GeneratecompleteTestReport。note：
- need客观公正地Evaluationeachitem(s)Tool
- 指concreteissueandimprovementtoward
- IfTestFailed，needAnalysis/Analyzerootreason
- provideCanworkimprovementSuggestions
"""

        return prompt

    def _build_single_tool_json_prompt(self, tool_data: Dict[str, Any]) -> str:
        """
        Buildsingleitem(s)ToolJSONFormatAnalysis/Analyzeprompt
        
        Args:
            tool_data: singleitem(s)ToolData
            
        Returns:
            JSONFormatAnalysis/Analyzeprompt
        """
        tool_prompt_info = tool_data.get('tool_prompt', {})
        tool_description = tool_prompt_info.get('description', 'noneDescription')
        
        prompt = f"""pleaseworkisprofessionalCodeTestAnalysis/Analyzeexpert，Analysis/AnalyzeFollowingToolTestResult。

# Toolneedrequirement
{tool_description}

# ToolCode
```python
{tool_data.get('code', '')}
```

# TestLog
```
{tool_data.get('log', '')}
```

# Execute/ExecutionOutput
```
{tool_data.get('output', '')}
```

# Analysis/Analyzeneedrequirement

pleasefromFollowing维PerformEvaluation：
1. **Codequality** (1-5): CodeStructure、Best践、Can读property、Canmaintainability
2. **Testoverride** (1-5): Testcompleteproperty、edge caseProcess
3. **needrequirementpresent**: isnocompletepresentToolneedrequirementinhasFunctionality
4. **production-ready**: ComprehensiveJudgmentisnoCanwithEnterproductionUsing

# OutputFormat

please严格by照FollowingJSONFormatReturnAnalysis/AnalyzeResult（notneedContains任othertext）：

{{
  "production_ready": true/false,
  "production_ready_reason": "detailedDescriptionisCanwith/notCanwithEnterproduction",
  "code_quality_score": 1-5,
  "test_coverage_score": 1-5,
  "summary": "简needSummary（1-2句话）",
  "code_quality_analysis": "CodequalitydetailedAnalysis/Analyze",
  "test_result_analysis": "TestResultdetailedAnalysis/Analyze",
  "requirement_implementation": "needrequirementpresentcaseEvaluation",
  "issues_found": ["issue1", "issue2", ...],
  "improvement_suggestions": ["Suggestions1", "Suggestions2", ...]
}}

Evaluationstandard：
- production_ready = true needfullsufficient：Codequality≥4 且 Testoverride≥4 且 completepresentneedrequirement 且 TestallThrough
- nothen production_ready = false
"""
        return prompt

    def _generate_markdown_report(self, tool_name: str, tool_data: Dict[str, Any], analysis: Dict[str, Any]) -> str:
        """
        Based onAnalysis/AnalyzeResultGenerateMarkdownReport
        
        Args:
            tool_name: Tool name
            tool_data: ToolData
            analysis: LLMAnalysis/AnalyzeResult
            
        Returns:
            MarkdownFormatReport
        """
        production_status = "✅ CanEnterproduction" if analysis.get('production_ready', False) else "❌ 暂notSuggestionsproductionUsing"
        test_status = "✅ Through" if tool_data.get('success', False) else "❌ Failed"
        
        report = f"""# {tool_name} - TestReport

## 📊 Test概览

| Project | Result |
|------|------|
| **Tool name** | `{tool_name}` |
| **TestStatus** | {test_status} |
| **Codequality评** | {analysis.get('code_quality_score', 0)}/5 ⭐ |
| **Testoverride评** | {analysis.get('test_coverage_score', 0)}/5 ⭐ |
| **production-ready** | {production_status} |

## 🎯 overallEvaluation

{analysis.get('summary', 'noneEvaluation')}

### production-readypropertyEvaluation

{analysis.get('production_ready_reason', 'noneDescription')}

## 📝 detailedAnalysis/Analyze

### CodequalityAnalysis/Analyze

{analysis.get('code_quality_analysis', 'noneAnalysis/Analyze')}

### TestResult Analysis

{analysis.get('test_result_analysis', 'noneAnalysis/Analyze')}

### needrequirementpresentEvaluation

{analysis.get('requirement_implementation', 'noneEvaluation')}

## ⚠️ Foundissue

"""
        issues = analysis.get('issues_found', [])
        if issues:
            for i, issue in enumerate(issues, 1):
                report += f"{i}. {issue}\n"
        else:
            report += "✅ notFound明显issue\n"
        
        report += f"""
## 💡 improvementSuggestions

"""
        suggestions = analysis.get('improvement_suggestions', [])
        if suggestions:
            for i, suggestion in enumerate(suggestions, 1):
                report += f"{i}. {suggestion}\n"
        else:
            report += "✅ currentpresent良good，noneneed特别improvement\n"
        
        report += f"""

---

*ReportGeneratetime: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""
        return report

