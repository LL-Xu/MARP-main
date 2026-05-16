"""
Enhanced Assistant Agent
Handles project coordination, dialogue management, code generation and execution
"""

# ==================== Standard library imports ====================
import os
import re
import json
from datetime import datetime
from typing import List, Dict, Any
import pandas as pd


# ==================== Modular component imports ====================
from .api_client import APIClient
from .code_gen_executor import CodeGenerator
from .tool_builder import ToolBuilder
from .logger import Logger
from .file_manager import FileManager
from .tool_manager import ToolManager
from .materials_scientist_agent import EnhancedMaterialsScienceAgent


class EnhancedAssistantAgent:
    """Enhanced Assistant Agent - Project coordinator and executor"""

    def __init__(self, 
                 api_key: str, 
                 workspace: str = "./workspace",
                 mature_tools_paths: List[str] = None,
                 provider: str = 'qwen',
                 api_base: str = None):
        """
        Initializeassistant agent

        Args:
            api_key: API key
            workspace: WorkspacePath（For storing generated tools and code）
            mature_tools_paths: List of mature tool paths，Defaultis ['func_tools/Materials', 'func_tools/Modelling']
            log_dir: Log directory
            provider: LLMProvider ('deepseek', 'kimi', 'qwen', 'azure')，Defaultisqwen
            api_base: API base URL (optional, for custom endpoints like Azure)
        """
        # Session ID（initialize first, used later）
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Workspace setup
        self.workspace = os.path.abspath(workspace)
        os.makedirs(self.workspace, exist_ok=True)
        
        # Create workspace subdirectory structure (flat, no session subdirs)
        # 1. logsDirectory - Store dialogue content and logs
        self.logs_dir = os.path.join(self.workspace, "logs")
        os.makedirs(self.logs_dir, exist_ok=True)
        
        # 2. toolsDirectory - Store tool-related code, reports, logs, execution outputs
        self.tools_dir = os.path.join(self.workspace, "tools")
        os.makedirs(self.tools_dir, exist_ok=True)
        
        # 3. workspace root directory - Store other code files, execution, tests, etc. (directly under workspace)
        self.code_dir = self.workspace
        
        # Set mature tool paths
        if mature_tools_paths is None:
            # Default paths (relative to project root)
            self.mature_tools_paths = [
                'func_tools/Materials',
                'func_tools/Modelling'
            ]
        else:
            self.mature_tools_paths = mature_tools_paths
        
        # Validate mature tool paths (relative to project root)
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        print(f"\nWorkspaceDirectory structure (session: {self.session_id}):")
        print(f"  {self.workspace}/")
        print(f"  ├── logs/ (Dialogue and logs)")
        print(f"  ├── tools/ (ToolCode, reports, outputs)")
        print(f"  └── *.py, *.json (Execution code and tests)")
        
        print(f"\nMature tool paths (relative to project root):")
        for path in self.mature_tools_paths:
            full_path = os.path.join(project_root, path)
            if os.path.exists(full_path):
                print(f"  ✓ {path}")
            else:
                print(f"  ⚠ {path} (Does not exist, full path: {full_path})")
        
        # Maintain backward compatibility (some old code may use these vars)
        self.log_dir = self.logs_dir
        self.session_dir = self.logs_dir
        self.tools_path = self.tools_dir

        # Store API config (for testing and access)
        self.api_key = api_key
        self.provider = provider
        # If no api_base provided, set default based on provider
        if api_base is None:
            if provider == 'deepseek':
                self.api_base = "https://api.deepseek.com/v1"
            elif provider == 'kimi':
                self.api_base = "https://api.moonshot.cn/v1"
            elif provider == 'qwen':
                self.api_base = "https://dashscope.aliyuncs.com/compatible-mode/v1"
            else:
                self.api_base = None  # AzureRequires custom value
        else:
            self.api_base = api_base

        # InitializeModular components
        self.api_client = APIClient(
            api_key=api_key,
            api_base=self.api_base,
            provider=self.provider
        )
        
        self.logger = Logger(
            log_dir=self.logs_dir,  # Use logs directory
            session_id=self.session_id,
            api_client=self.api_client
        )
        
        self.code_generator = CodeGenerator(
            provider=self.provider,
            api_key=api_key,
            api_client=self.api_client
        )
        
        self.tool_builder = ToolBuilder(
            api_key=api_key,
            provider=self.provider,
            api_client=self.api_client,
            code_generator=self.code_generator,
            output_dir=self.tools_dir  # ToolOutput toworkspace/tools
        )
        
        self.file_manager = FileManager(self.logs_dir)  # File manager uses logs directory
        
        # InitializeTool manager
        self.tool_manager = ToolManager(
            api_client=self.api_client,
            provider=self.provider
        )

        # Project status
        self.project_goal = ""
        self.current_phase = "planning"  # planning, computation, review, experimental_design, completed
        self.dialogue_rounds = []
        self.generated_code_files = []
        self.execution_results = []
        
        # Execution statistics
        self.executions_completed = 0
        self.successful_executions = 0
        self.code_files_generated = 0

        # Dialogue history
        self.round_number = 0
        self.conversation_history = []
        
        # Initialize scientist agent (logs also stored in workspace/logs)
        self.scientist_agent = EnhancedMaterialsScienceAgent(
            api_key=api_key,
            log_dir=self.logs_dir,  # Scientist also uses the sameitem(s)logsDirectory
            provider=self.provider  # Use the sameprovider
        )

        # System prompt - fixed assistant role definition
        # Get available tool descriptions (mature tools only)
        available_tools_desc = self._get_available_tools_description(update_all=False)
        
        self.system_prompt = f"""You are an advanced project coordination assistant managing the full workflow of materials science research projects.

Your responsibilities:
1. Understand project goals and collaborate with scientists to formulate executable plans
2. Conduct multi-round discussions with materials science experts on technical approaches, focusing on feasibility
3. Determine when to stop the planning phase and enter execution
4. You are highly proficient in programming; generate executable Python code based on available tools and discussions
5. Execute code and collect results
6. Report results to the scientist and solicit feedback
7. Decide whether to continue computation, revise the plan, or enter the experimental phase
8. Discuss experimental design with the scientist during the experimental phase

Decision principles:
- Dialogue rounds: 3-5 rounds of technical discussion with the scientist to ensure a complete, clear plan
- Stop dialogue: when all key details are clear and the scientist has no objections
- Code generation: produce complete executable Python scripts based on discussions and tools
- Result review: report to scientist after execution, decide next steps based on their judgment
- Experimental phase: 2-3 rounds discussing experimental design details with the scientist

You need to:
- Maintain a professional, efficient project management style
- Generate clear, executable Python code with comments
- Accurately record all dialogue, decisions and execution results
- Flexibly adjust plans based on scientist feedback

currentavailableTool：
{available_tools_desc}"""

        self.logger.log("assistant agentInitializeComplete", "SYSTEM")
        self.logger.log(f"Scientist agentalreadyInitialize: {self.scientist_agent.session_dir}", "SYSTEM")

   
    # ==================== Collaborative workflow - main entry ====================
    
    def run_collaborative_workflow(self, initial_prompt: str):
        """
        Run the complete collaborative workflow
        
        Args:
            initial_prompt: Initial project goal
        """
        self.log_message("=" * 80, "WORKFLOW")
        self.log_message("Collaborative materials development workflow started", "WORKFLOW")
        self.log_message("=" * 80, "WORKFLOW")
        self.log_message(f"Assistant session ID: {self.session_id}", "WORKFLOW")
        self.log_message(f"ScientistSession ID: {self.scientist_agent.session_id}", "WORKFLOW")
        self.log_message(f"Workspace: {self.workspace}", "WORKFLOW")
        self.log_message(f"  ├─ logs/ (Log)", "WORKFLOW")
        self.log_message(f"  ├─ tools/ (Tool)", "WORKFLOW")
        self.log_message(f"  └─ *.py (Code)", "WORKFLOW")
        
        # Phase 1: Project initialization
        self.log_message("\n" + "=" * 80, "WORKFLOW")
        self.log_message("Phase 1: Project initialization", "WORKFLOW")
        self.log_message("=" * 80, "WORKFLOW")
        self.set_project_goal(initial_prompt)
        self.log_message(f"✓ Project goal has been set", "WORKFLOW")
        self.log_message(f"  Goal: {initial_prompt}", "WORKFLOW")
        
        # Phase 2: Planning and discussion
        self.log_message("\n" + "=" * 80, "WORKFLOW")
        self.log_message("Phase 2: Technical plan discussion and planning", "WORKFLOW")
        self.log_message("=" * 80, "WORKFLOW")
        plan_approved = self._workflow_phase_planning_and_discussion()
        
        if not plan_approved:
            self.log_message("\n❌ Plan not approved by scientist, workflow terminated.", "WORKFLOW")
            self.log_message(f"Session files saved at: {self.workspace}", "WORKFLOW")
            return {"success": False, "reason": "Plan not approved"}
        
        self.log_message("✓ Technical plan discussion complete and approved", "WORKFLOW")
        
        # Phase 3: Generate final executable plan
        self.log_message("\n" + "=" * 80, "WORKFLOW")
        self.log_message("Phase 3: Generate final executable plan", "WORKFLOW")
        self.log_message("=" * 80, "WORKFLOW")
        final_plan = self._workflow_phase_finalize_plan()
        
        if not final_plan:
            self.log_message("\n❌ Final plan generation failed, workflow terminated.", "ERROR")
            return {"success": False, "reason": "PlanGeneration failed"}
        
        self.log_message("✓ Final executable plan generated", "WORKFLOW")
        
        # Phase 4: Tool construction and testing
        self.log_message("\n" + "=" * 80, "WORKFLOW")
        self.log_message("Phase 4: Tool construction and testing", "WORKFLOW")
        self.log_message("=" * 80, "WORKFLOW")
        tools_ready = self._workflow_phase_tool_construction(final_plan)
        
        if not tools_ready:
            self.log_message("\n❌ Tool construction failed or not approved, workflow terminated.", "ERROR")
            return {"success": False, "reason": "Tool construction failed"}
        
        self.log_message("✓ Tool construction and testing complete", "WORKFLOW")
        
        # Phase 5: Code generation and execution
        self.log_message("\n" + "=" * 80, "WORKFLOW")
        self.log_message("Phase 5: Code generation and execution", "WORKFLOW")
        self.log_message("=" * 80, "WORKFLOW")
        execution_result = self._workflow_phase_code_execution(final_plan, tools_ready)
        
        if execution_result.get('saved_outputs'):
            self.log_message(f"✓ Detected {len(execution_result['saved_outputs'])} item(s)SaveOutput file", "WORKFLOW")
            for output in execution_result['saved_outputs'][:3]:  # Show first 3 items
                self.log_message(f"  • {output.get('description', 'N/A')}: {output.get('path', 'N/A')}", "WORKFLOW")
        
        self.log_message("✓ CodeGenerateandExecute/ExecutionComplete", "WORKFLOW")
        
        # Phase 6: Result review and decision
        self.log_message("\n" + "=" * 80, "WORKFLOW")
        self.log_message("Phase 6: Result review and decision", "WORKFLOW")
        self.log_message("=" * 80, "WORKFLOW")
        decision = self._workflow_phase_result_review(final_plan, execution_result)
        
        self.log_message(f"✓ Scientist decision: {decision}", "WORKFLOW")
        
        # Proceed based on decision
        if decision == "proceed_to_experiment":
            self.log_message("\n" + "=" * 80, "WORKFLOW")
            self.log_message("Phase 7: Experimental design", "WORKFLOW")
            self.log_message("=" * 80, "WORKFLOW")
            self._workflow_phase_experimental_design()
            self.log_message("✓ Experimental design complete", "WORKFLOW")
            workflow_status = "completed_with_experiment"
        
        elif decision == "refine_approach":
            self.log_message("\n⚠️  Scientist requested plan revision, starting new workflow round...", "WORKFLOW")
            refined_prompt = f"{initial_prompt}\n\nBased on previous calculation results, plan revision needed."
            return self.run_collaborative_workflow(refined_prompt)
        
        else:  # continue_computation
            self.log_message("\n⚠️  Scientist recommends additional calculations", "WORKFLOW")
            workflow_status = "needs_continuation"
        
        # Phase 8: Generate final comprehensive report
        self.log_message("\n" + "=" * 80, "WORKFLOW")
        self.log_message("Phase 8: Generate final comprehensive report", "WORKFLOW")
        self.log_message("=" * 80, "WORKFLOW")
        self._workflow_generate_final_report(final_plan)
        self.log_message("✓ Final report generated", "WORKFLOW")
        
        # Workflow completion summary
        self.log_message("\n" + "=" * 80, "WORKFLOW")
        self.log_message("Workflow fully completed", "WORKFLOW")
        self.log_message("=" * 80, "WORKFLOW")
        
        summary = self.get_summary()
        self.log_message(f"✓ Completed dialogue rounds: {summary['dialogue_rounds']}", "WORKFLOW")
        self.log_message(f"✓ GenerateCodeFile: {summary['code_files_generated']}", "WORKFLOW")
        self.log_message(f"✓ Execution count: {summary['executions_completed']} (Success: {summary['successful_executions']})", "WORKFLOW")
        self.log_message(f"✓ All files saved to workspace: {self.workspace}", "WORKFLOW")
        self.log_message(f"  ├─ logs/ (LogandDialogue)", "WORKFLOW")
        self.log_message(f"  ├─ tools/ (ToolCodeandReport)", "WORKFLOW")
        self.log_message(f"  └─ *.py, *.json (Execute/ExecutionCodeandResult)", "WORKFLOW")
        self.log_message("=" * 80, "WORKFLOW")
        
        return {
            "success": True,
            "status": workflow_status,
            "workspace": self.workspace,
            "logs_dir": self.logs_dir,
            "tools_dir": self.tools_dir,
            "code_dir": self.code_dir,
            "session_id": self.session_id,
            "summary": summary
        }
    
    # ==================== Collaborative workflow ====================
    
    def _workflow_phase_planning_and_discussion(self) -> bool:
        """Workflow phase 1: Planning and discussion"""
        self.log_message("Starting planning and discussion phase", "PLANNING")
        
        max_rounds = 10
        
        while self.round_number <= max_rounds:
            self.round_number += 1
            self.log_message(f"\n--- Dialogue round {self.round_number} round(s) ---", "PLANNING")

            # Conduct one round of dialogue
            self.conduct_dialogue_round(
                round_number=self.round_number,
            )

            # Check if dialogue should stop
            if self.round_number >= 3:
                should_stop = self.should_stop_dialogue()
                self.log_message(f"\nisnoStopDialogue: {should_stop}", "PLANNING")
                
                if should_stop:
                    self.log_message("\nDiscussion complete, plan confirmed.", "PLANNING")
                    self.log_message(f"Discussion complete, total{self.round_number}round(s)", "PLANNING")

                    return should_stop
            
        
        self.log_message(f"\nAlready reached max dialogue rounds({max_rounds})，Forcing stop.", "PLANNING")
        return True
    
    def _run_async_tool_tests(self, tool_files: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Run async tool test (handle event loop compatibility)
        
        Args:
            tool_files: ToolFileList
            
        Returns:
            TestResultList
        """
        import asyncio
        
        # DetectionisnoalreadyhasRunEvent loop（JupyterEnvironment）
        try:
            loop = asyncio.get_running_loop()
            # Already has event loop
            self.log_message("Detected running event loop, using compatibility mode", "TOOL_CONSTRUCTION")
            try:
                import nest_asyncio
                nest_asyncio.apply()
                return asyncio.run(
                    self.tool_builder.tool_tests(
                        tool_files=tool_files,
                        workspace=self.tools_dir,
                        provider=self.provider,
                        api_key=self.api_key
                    )
                )
            except ImportError:
                return loop.run_until_complete(
                    self.tool_builder.tool_tests(
                        tool_files=tool_files,
                        workspace=self.tools_dir,
                        provider=self.provider,
                        api_key=self.api_key
                    )
                )
        except RuntimeError:
            # No running event loop, using asyncio.run normally
            return asyncio.run(
                self.tool_builder.tool_tests(
                    tool_files=tool_files,
                    workspace=self.tools_dir,
                    provider=self.provider,
                    api_key=self.api_key
                )
            )
    
    def _workflow_phase_finalize_plan(self) -> str:

        """
        Generate final detailed executable plan summary
        
        Returns:
            Plan summary string
        """
        self.log_message("Generate final executable plan summary", "PLANNING")
        compressed_dialogues = self.logger.compress_dialogue_history(self.conversation_history.copy(), max_tokens=120000)

        # GetavailableToolDescription

        prompt = f"""Based on the first{self.round_number}rounds of discussion with the scientist, please generate a detailed executable final plan. I will use this plan for new tool construction, tool chain formation and code generation, so the plan must be scientifically rigorous and executable.

Please include:
1. A concise plan summary (goals, main methods, key assumptions)
2. Step-by-step executable workflow (with commands, arguments, data paths, model/method selections as concrete as possible)
3. Required tools/functions list (if new tools are needed, specify input/output and behavior)
4. Possible failure modes and corresponding detection/repair suggestions
5. Resource estimates (computation resources, time, key dependencies)

Currently available tools; if tools are insufficient, propose new tool generation based on actual plan needs:
{self._get_available_tools_description()}

The following discussion records are used for generating the plan (compressed to fit length limits):

{compressed_dialogues}

Please directly return the final detailed executable plan, listing steps in clear sections and numbered items for subsequent automated execution and code generation."""

        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt}
        ]

        try:
            # Use unified API client call_llm method
            response = self.api_client.call_llm(
                messages=messages,
                temperature=0.2,
            )
            plan = response["choices"][0]["message"]["content"]

            # SaveFinalPlantoFile（SaveatlogsDirectory）
            plan_file = os.path.join(self.logs_dir, f"final_plan_{self.session_id}.md")
            with open(plan_file, "w", encoding="utf-8") as f:
                f.write("# FinalCanExecute/ExecutionPlan\n\n")
                f.write(f"**Generatetime**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                f.write(plan)

            self.log_message(f"Final executable plan generatedandSave: {plan_file}", "PLANNING")
            return plan

        except Exception as e:
            self.log_message(f"GenerateFinalCanExecute/ExecutionPlanFailed: {str(e)}", "ERROR")
            return f"GenerateFinalCanExecute/ExecutionPlanFailed: {str(e)}"
        

    
    def _workflow_phase_tool_construction(self, final_plan: str) -> dict:
        """
        ToolBuild、TestandenhancedPhase
        
        completeWorkflow：
        1. Based onfinal_planGeneratetool_prompts
        2. Based ontool_promptsGenerateToolCode
        3. TestTool
        4. GenerateTestReport
        5. Analysis/AnalyzeReport，fornotreachtoproduction-gradeToolPerformenhanced
        6. loopenhanced直tohasToolreachtoproduction-grade（最multi3次）
        """
        self.log_message("StartToolBuildandTestPhase", "TOOL_CONSTRUCTION")
        self.log_message("="*80, "TOOL_CONSTRUCTION")
        
        # InitializeenhancedRounds计count（避免Variableworkuse域issue）
        enhancement_rounds = 0
        
        # ===== Steps1: GenerateToolprompts =====
        self.log_message("\n[Steps1/6] Analysis/Analyzeneedrequirement，GenerateToolDescription...", "TOOL_CONSTRUCTION")
        tool_prompts = self.tool_builder.generate_tool_prompts(
            plan=final_plan,
            project_goal=self.project_goal,
            available_tools_description=self._get_available_tools_description()
        )
        
        if not tool_prompts:
            self.log_message("✓ noneneedBuildnewTool，presenthasToolalreadysufficient够", "TOOL_CONSTRUCTION")
            return {
                'success': True,
                'tools': [],
                'no_new_tools_needed': True
            }
        
        self.log_message(f"✓ NeedBuild {len(tool_prompts)} item(s)newTool:", "TOOL_CONSTRUCTION")
        for i, prompt in enumerate(tool_prompts, 1):
            self.log_message(f"  {i}. {prompt['name']}: {prompt['description']}", "TOOL_CONSTRUCTION")
        
        # ===== Steps2: GenerateToolCode =====
        self.log_message("\n[Steps2/6] GenerateToolCode...", "TOOL_CONSTRUCTION")
        tool_files = self.tool_builder.tool_construction(tool_prompts)
        
        if not tool_files:
            self.log_message("✗ ToolCodeGeneration failed", "ERROR")
            return {'success': False, 'error': 'ToolCodeGeneration failed'}
        
        self.log_message(f"✓ SuccessGenerate {len(tool_files)} item(s)ToolFile", "TOOL_CONSTRUCTION")
        
        # ===== Steps3: 首次TesthasTool =====
        self.log_message(f"\n[Steps3/6] TesthasGenerateTool...", "TOOL_CONSTRUCTION")
        
        try:
            test_results = self._run_async_tool_tests(tool_files)
        except Exception as e:
            self.log_message(f"✗ ToolTestFailed: {str(e)}", "ERROR")
            import traceback
            self.log_message(f"Error详情:\n{traceback.format_exc()}", "ERROR")
            return {'success': False, 'error': f'ToolTestFailed: {str(e)}'}
        
        if not test_results:
            self.log_message("✗ TestResultisempty", "ERROR")
            return {'success': False, 'error': 'TestResultisempty'}
        
        passed_count = sum(1 for r in test_results if r.get('success', False))
        self.log_message(f"✓ TestComplete: {passed_count}/{len(test_results)} Through", "TOOL_CONSTRUCTION")
        
        # ===== Steps4: GenerateTestReportandEvaluationproduction-readyproperty =====
        self.log_message(f"\n[Steps4/6] GenerateTestReportandEvaluationproduction-readyproperty...", "TOOL_CONSTRUCTION")
        report_result = self.tool_builder.tools_test_report(
            test_results=test_results,
            tool_prompts=tool_prompts
        )
        
        if not report_result:
            self.log_message("✗ TestReportGeneration failed", "ERROR")
            return {'success': False, 'error': 'TestReportGeneration failed'}
        
        # Analysis/AnalyzeReport
        summary = report_result.get('summary', {})
        total_tools = summary.get('total_tools', 0)
        production_ready_count = summary.get('production_ready_count', 0)
        all_production_ready = summary.get('all_production_ready', False)
        
        self.log_message(f"✓ 初startReportGenerateComplete", "TOOL_CONSTRUCTION")
        self.log_message(f"  - totalToolcount: {total_tools}", "TOOL_CONSTRUCTION")
        self.log_message(f"  - TestThrough: {summary.get('passed', 0)}", "TOOL_CONSTRUCTION")
        self.log_message(f"  - production-ready: {production_ready_count}/{total_tools}", "TOOL_CONSTRUCTION")
        self.log_message(f"  - ReportFile: {report_result.get('summary_report_path', 'N/A')}", "TOOL_CONSTRUCTION")
        
        # ===== Steps5: JudgmentisnoNeedenhanced =====
        if all_production_ready:
            self.log_message(f"\n🎉 hasTool首次Testi.e.reachtoproduction-grade！", "TOOL_CONSTRUCTION")
            self.log_message(f"\n{'='*80}", "TOOL_CONSTRUCTION")
            self.log_message("ToolBuildandTestPhaseComplete", "TOOL_CONSTRUCTION")
            self.log_message(f"{'='*80}", "TOOL_CONSTRUCTION")
            
            return {
                'success': True,
                'tools': tool_files,
                'tool_prompts': tool_prompts,
                'final_report': report_result,
                'all_production_ready': True,
                'enhancement_rounds': 0
            }
        
        # ===== Steps6: 收集NeedenhancedTool =====
        self.log_message(f"\n[Steps5/6] 识别NeedenhancedTool...", "TOOL_CONSTRUCTION")
        
        # 收集NeedenhancedToolInfo
        tools_to_enhance = []
        prompts_to_enhance = []
        code_paths_to_enhance = []
        report_paths_to_enhance = []
        
        tools_info = report_result.get('tools', [])
        for tool_info in tools_info:
            if not tool_info.get('production_ready', False):
                tool_name = tool_info['name']
                
                # findtoCorrespondingprompt
                matching_prompt = next((p for p in tool_prompts if p['name'] == tool_name), None)
                if not matching_prompt:
                    self.log_message(f"  ⚠️  Skip {tool_name}: notfindtooriginalstartprompt", "TOOL_CONSTRUCTION")
                    continue
                
                tools_to_enhance.append(tool_name)
                prompts_to_enhance.append(matching_prompt)
                code_paths_to_enhance.append(tool_info['tool_path'])
                report_paths_to_enhance.append(tool_info['report_path'])
        
        if not tools_to_enhance:
            self.log_message("  ℹ️  nohasNeedenhancedTool", "TOOL_CONSTRUCTION")
            self.log_message(f"\n{'='*80}", "TOOL_CONSTRUCTION")
            self.log_message("ToolBuildandTestPhaseComplete", "TOOL_CONSTRUCTION")
            self.log_message(f"{'='*80}", "TOOL_CONSTRUCTION")
            
            return {
                'success': True,
                'tools': tool_files,
                'tool_prompts': tool_prompts,
                'final_report': report_result,
                'all_production_ready': True,
                'enhancement_rounds': 0
            }
        
        self.log_message(f"  识别to {len(tools_to_enhance)} item(s)ToolNeedenhanced:", "TOOL_CONSTRUCTION")
        for i, name in enumerate(tools_to_enhance, 1):
            self.log_message(f"    {i}. {name}", "TOOL_CONSTRUCTION")
        
        # ===== Startenhancedloop（仅针fornotmeets standardTool） =====
        self.log_message(f"\n[Steps6/6] Startenhancedloop（仅enhancednotmeets standardTool）...", "TOOL_CONSTRUCTION")
        max_enhancement_rounds = 3
        
        for round_num in range(1, max_enhancement_rounds + 1):
            self.log_message(f"\n{'='*80}", "TOOL_CONSTRUCTION")
            self.log_message(f"[enhancedRounds {round_num}/{max_enhancement_rounds}] - enhanced {len(tools_to_enhance)} item(s)Tool", "TOOL_CONSTRUCTION")
            self.log_message(f"{'='*80}", "TOOL_CONSTRUCTION")
            
            # Execute/Executionenhanced
            self.log_message(f"\n[6.{round_num}.1] enhancedCodeGenerate...", "TOOL_CONSTRUCTION")
            enhance_results = self.tool_builder.tools_enhance(
                original_prompts=prompts_to_enhance,
                tool_code_paths=code_paths_to_enhance,
                test_report_paths=report_paths_to_enhance
            )
            
            success_enhance_count = sum(1 for r in enhance_results if r.get('success', False))
            self.log_message(f"✓ ToolenhancedComplete: {success_enhance_count}/{len(enhance_results)} Success", "TOOL_CONSTRUCTION")
            
            if success_enhance_count == 0:
                self.log_message("✗ hasToolenhancedFailed，Stopenhancedloop", "ERROR")
                break
            
            # re-newTestalreadyenhancedTool
            self.log_message(f"\n[6.{round_num}.2] re-newTestalreadyenhancedTool...", "TOOL_CONSTRUCTION")
            
            # BuildNeedre-newTestToolFileList
            tools_to_retest = []
            for enhance_result in enhance_results:
                if enhance_result.get('success', False):
                    tool_name = enhance_result['name']
                    # findtoCorrespondingtool_fileandUpdate其FilePath（enhancedCancan改变）
                    matching_tool = next((t for t in tool_files if t.get('name') == tool_name), None)
                    if matching_tool:
                        # UpdateToolFilePathisenhancedPath
                        if 'enhanced_path' in enhance_result:
                            matching_tool['filepath'] = enhance_result['enhanced_path']
                        tools_to_retest.append(matching_tool)
            
            if not tools_to_retest:
                self.log_message("✗ nohasSuccessenhancedToolNeedre-newTest", "ERROR")
                break
            
            try:
                retest_results = self._run_async_tool_tests(tools_to_retest)
            except Exception as e:
                self.log_message(f"✗ re-newTestFailed: {str(e)}", "ERROR")
                import traceback
                self.log_message(f"Error详情:\n{traceback.format_exc()}", "ERROR")
                break
            
            if not retest_results:
                self.log_message("✗ re-newTestResultisempty", "ERROR")
                break
            
            passed_count = sum(1 for r in retest_results if r.get('success', False))
            self.log_message(f"✓ re-newTestComplete: {passed_count}/{len(retest_results)} Through", "TOOL_CONSTRUCTION")
            
            # GeneratenewTestReport（仅针forre-newTestTool）
            self.log_message(f"\n[6.{round_num}.3] GenerateenhancedTestReport...", "TOOL_CONSTRUCTION")
            
            # onlyforre-newTestToolGenerateReport
            retest_prompts = [p for p in prompts_to_enhance if any(r.get('success') for r in enhance_results if r['name'] == p['name'])]
            
            retest_report = self.tool_builder.tools_test_report(
                test_results=retest_results,
                tool_prompts=retest_prompts
            )
            
            if not retest_report:
                self.log_message("✗ re-newTestReportGeneration failed", "ERROR")
                break
            
            # Analysis/Analyzere-newTestReport
            retest_summary = retest_report.get('summary', {})
            retest_production_ready = retest_summary.get('production_ready_count', 0)
            retest_total = retest_summary.get('total_tools', 0)
            
            self.log_message(f"✓ enhancedReportGenerateComplete", "TOOL_CONSTRUCTION")
            self.log_message(f"  - re-newTestToolcount: {retest_total}", "TOOL_CONSTRUCTION")
            self.log_message(f"  - TestThrough: {retest_summary.get('passed', 0)}", "TOOL_CONSTRUCTION")
            self.log_message(f"  - production-ready: {retest_production_ready}/{retest_total}", "TOOL_CONSTRUCTION")
            
            # UpdateNeedContinueenhancedToolList
            new_tools_to_enhance = []
            new_prompts_to_enhance = []
            new_code_paths_to_enhance = []
            new_report_paths_to_enhance = []
            
            retest_tools_info = retest_report.get('tools', [])
            for tool_info in retest_tools_info:
                if not tool_info.get('production_ready', False):
                    tool_name = tool_info['name']
                    
                    # findtoCorrespondingprompt
                    matching_prompt = next((p for p in prompts_to_enhance if p['name'] == tool_name), None)
                    if not matching_prompt:
                        continue
                    
                    new_tools_to_enhance.append(tool_name)
                    new_prompts_to_enhance.append(matching_prompt)
                    new_code_paths_to_enhance.append(tool_info['tool_path'])
                    new_report_paths_to_enhance.append(tool_info['report_path'])
            
            # CheckisnohasTool都alreadymeets standard
            if not new_tools_to_enhance:
                self.log_message(f"\n🎉 hasTool均alreadyreachtoproduction-grade！", "TOOL_CONSTRUCTION")
                all_production_ready = True
                enhancement_rounds = round_num
                
                # UpdateFinalReport（MergeoriginalstartReportandre-newTestReport）
                report_result = retest_report
                break
            
            # If这isLastoneround(s)
            if round_num >= max_enhancement_rounds:
                self.log_message(f"\n⚠️  alreadyreachtoMaximumenhancedRounds({max_enhancement_rounds})，Stopenhanced", "TOOL_CONSTRUCTION")
                self.log_message(f"  仍has {len(new_tools_to_enhance)} item(s)Toolnotreachtoproduction-grade: {', '.join(new_tools_to_enhance)}", "TOOL_CONSTRUCTION")
                all_production_ready = False
                enhancement_rounds = round_num
                report_result = retest_report
                break
            
            # 准备underoneround(s)enhanced
            self.log_message(f"\n  仍has {len(new_tools_to_enhance)} item(s)Toolnotmeets standard: {', '.join(new_tools_to_enhance)}", "TOOL_CONSTRUCTION")
            self.log_message(f"  准备Enterunderoneround(s)enhanced...", "TOOL_CONSTRUCTION")
            
            # UpdateListuseunderoneround(s)
            tools_to_enhance = new_tools_to_enhance
            prompts_to_enhance = new_prompts_to_enhance
            code_paths_to_enhance = new_code_paths_to_enhance
            report_paths_to_enhance = new_report_paths_to_enhance
        
        # ===== FinalSummary =====
        self.log_message(f"\n{'='*80}", "TOOL_CONSTRUCTION")
        self.log_message("ToolBuildandTestPhaseComplete", "TOOL_CONSTRUCTION")
        self.log_message(f"{'='*80}", "TOOL_CONSTRUCTION")
        self.log_message(f"  - totalToolcount: {len(tool_files)}", "TOOL_CONSTRUCTION")
        self.log_message(f"  - enhancedRounds: {enhancement_rounds}", "TOOL_CONSTRUCTION")
        self.log_message(f"  - allmeets standard: {all_production_ready}", "TOOL_CONSTRUCTION")
        
        # ReturnFinal result
        return {
            'success': True,
            'tools': tool_files,
            'tool_prompts': tool_prompts,
            'final_report': report_result,
            'all_production_ready': all_production_ready,
            'enhancement_rounds': enhancement_rounds
        }

      
    def _workflow_phase_code_execution(self, final_plan: str) -> dict:
        """
        WorkflowPhase5：CodeGenerateandintelligentExecute/Execution
        
        completeWorkflow：
        1. Based onfinal_planandpresenthasToolGenerateExecute/ExecutionCode
        2. Usingcode_smart_executeintelligentExecute/ExecutionCode（autoDebugRepair）
        3. ParseExecution resultandReturn
        """
        self.log_message("StartCodeGenerateandExecute/ExecutionPhase", "EXECUTION")
        self.log_message("="*80, "EXECUTION")
        
        # ===== Steps1: GenerateExecute/ExecutionCode =====
        self.log_message("\n[Steps1/2] GenerateCanExecute/ExecutionCode...", "CODEGEN")
        
        
        # BuildToolDescription（Contains成熟ToolandnewGenerateTool）
        tools_description = self._get_available_tools_description(include_new_tools=True)
        
        # from tools_description inExtractToolPathList
        # tools_description Structure: {'/path/to/tool.py': {'tool_path': '/path/to/tool.py', 'tool_description': {...}, ...}}
        # Dictionary键就iscompleteToolPath
        tool_paths = []
        if isinstance(tools_description, dict):
            for tool_key in tools_description.keys():
                # Dictionary键就isToolPath
                if tool_key:
                    tool_paths.append(tool_key)

        try:
            # callcode_generatorGenerateCode
            generated_code = self.code_generator.generate_code_by_your_tools(
                task_name='final_plan',
                plan=final_plan,
                tools_description=tools_description,
                tool_paths=tool_paths,
                workspace=self.code_dir,
            )
            
            # CheckCodeGenerateisnoSuccess
            if not generated_code.get('success'):
                raise Exception(generated_code.get('error', 'not知Error'))
            
            # ExtractCodeFilePath
            code_filepath = generated_code.get('code_path')
            if not code_filepath:
                raise Exception('CodeGenerateSuccess但notReturnFilePath')
            
            # 显GenerateCodepreview
            self.log_message("\n--- GenerateCodepreview ---", "CODEGEN")
            code_lines = generated_code['code'].split('\n')
            for i, line in enumerate(code_lines[:30], 1):
                self.log_message(f"{i:3d}: {line}", "CODEGEN")
            if len(code_lines) > 30:
                self.log_message(f"... (共{len(code_lines)}line)", "CODEGEN")
            self.log_message("--- Codepreviewend ---\n", "CODEGEN")
            
        except Exception as e:
            self.log_message(f"✗ CodeGeneration failed: {str(e)}", "ERROR")
            return {
                'success': False,
                'error': f'CodeGeneration failed: {str(e)}',
                'code_path': None,
                'output': None
            }
        
        # ===== Steps2: intelligentExecute/ExecutionCode =====
        self.log_message("\n[Steps2/2] intelligentExecute/ExecutionCode（autoDebugRepair）...", "EXECUTION")
        self.log_message("="*80, "EXECUTION")
        
        try:
            # UsingasyncioRunasynccode_smart_execute
            import asyncio
            
            # CheckisnoalreadyhasRunEvent loop（JupyterEnvironment）
            try:
                loop = asyncio.get_running_loop()
                # IfAlready has event loop，Using nest_asyncio orDirectlyawait
                try:
                    import nest_asyncio
                    nest_asyncio.apply()
                    execution_result = asyncio.run(
                        self.code_generator.code_smart_execute(
                            code_path=code_filepath,
                            workspace=self.code_dir,
                            provider=self.provider,
                            api_key=self.api_key
                        )
                    )
                except ImportError:
                    # Ifnohasnest_asyncio，CreateTaskandetc.待
                    execution_result = loop.run_until_complete(
                        self.code_generator.code_smart_execute(
                            code_path=code_filepath,
                            workspace=self.code_dir,
                            provider=self.provider,
                            api_key=self.api_key
                        )
                    )
            except RuntimeError:
                # nohasRunEvent loop，Usingasyncio.run
                execution_result = asyncio.run(
                    self.code_generator.code_smart_execute(
                        code_path=code_filepath,
                        workspace=self.code_dir,
                        provider=self.provider,
                        api_key=self.api_key
                    )
                )
            
        except Exception as e:
            self.log_message(f"✗ CodeExecute/ExecutionFailed: {str(e)}", "ERROR")
            import traceback
            traceback.print_exc()
            return {
                'success': False,
                'error': f'CodeExecute/ExecutionException: {str(e)}',
                'code_path': code_filepath,
                'output': None
            }
        
        self.log_message("="*80, "EXECUTION")
        
        # ===== Steps3: ProcessExecution result =====
        if execution_result.get('success'):
            self.log_message("✓ CodeExecution succeeded", "EXECUTION")
            
            output = execution_result.get('output', '')
            self.log_message(f"\nExecute/ExecutionOutput（before500characters）:\n{output[:500]}", "EXECUTION")
            if len(output) > 500:
                self.log_message("...(Outputalreadytruncate)", "EXECUTION")
            
            # tryParsesaved_outputs
            saved_outputs = []
            try:
                import json
                import re
                
                # FindJSONFormatsaved_outputs
                json_match = re.search(r'\{["\']saved_outputs["\']\s*:\s*\[.*?\]\}', output, re.DOTALL)
                if json_match:
                    output_data = json.loads(json_match.group(0))
                    saved_outputs = output_data.get('saved_outputs', [])
                    self.log_message(f"\n✓ Detected {len(saved_outputs)} item(s)SaveOutput file:", "EXECUTION")
                    for i, file_info in enumerate(saved_outputs, 1):
                        self.log_message(f"  {i}. {file_info.get('path', 'N/A')}: {file_info.get('description', 'N/A')}", "EXECUTION")
            except Exception as e:
                self.log_message(f"⚠️  Parsesaved_outputsFailed: {str(e)}", "EXECUTION")
            
            # BuildReturnResult
            result = {
                'success': True,
                'code_path': code_filepath,
                'workspace': execution_result.get('workspace', self.code_dir),
                'output': output,
                'saved_outputs': saved_outputs,
                'error': None
            }
            
            # UpdateStatistics
            self.executions_completed += 1
            self.successful_executions += 1
            self.code_files_generated += 1
            
        else:
            self.log_message("✗ CodeExecute/ExecutionFailed（intelligentExecute/ExecutionagentalreadytryautoDebug）", "ERROR")
            
            error_msg = execution_result.get('error', '')
            self.log_message(f"\nErrorInfo:\n{error_msg[:500]}", "ERROR")
            if len(error_msg) > 500:
                self.log_message("...(ErrorInfoalreadytruncate)", "ERROR")
            
            result = {
                'success': False,
                'code_path': code_filepath,
                'workspace': execution_result.get('workspace', self.code_dir),
                'output': execution_result.get('output'),
                'saved_outputs': [],
                'error': error_msg
            }
            
            # UpdateStatistics
            self.executions_completed += 1
            self.code_files_generated += 1
        
        self.log_message("\nCodeGenerateandExecute/ExecutionPhaseComplete", "EXECUTION")
        self.log_message("="*80, "EXECUTION")
        
        # SaveExecution resultto历史
        self.execution_results.append(result)
        
        return result

    
    def _workflow_phase_result_review(self, final_plan: str, execution_result: dict) -> str:
        """
        WorkflowPhase6：ResultReviewanddecision
        
        willExecution result提交toScientistReview，Scientisttodecision：
        - proceed_to_experiment: EnterExperimentPhase
        - refine_approach: Revise planre-newCalculate/Calculation
        - continue_computation: ContinueSupplementCalculate/Calculation
        
        Args:
            final_plan: FinalPlan
            execution_result: Execution resultDictionary
        
        Returns:
            Scientistdecision (proceed_to_experiment/refine_approach/continue_computation)
        """
        self.log_message("StartResultReviewanddecisionPhase", "REVIEW")
        self.log_message("="*80, "REVIEW")
        
        # 准备提交toScientistResultneed
        results_summary = {
            "execution_status": "Success" if execution_result.get('success') else "Failed",
            "code_path": execution_result.get('code_path'),
            "workspace": execution_result.get('workspace'),
            "saved_outputs": execution_result.get('saved_outputs', []),
            "output_preview": execution_result.get('output', '')[:2000],  # before2000characters
            "error": execution_result.get('error')
        }
        
        self.log_message("\n准备提交ResulttoScientistReview...", "REVIEW")
        self.log_message(f"Execute/ExecutionStatus: {results_summary['execution_status']}", "REVIEW")
        
        if results_summary['saved_outputs']:
            self.log_message(f"SaveOutput filecount: {len(results_summary['saved_outputs'])}", "REVIEW")
            for i, output in enumerate(results_summary['saved_outputs'][:5], 1):
                self.log_message(f"  {i}. {output.get('path', 'N/A')}", "REVIEW")
        
        # callScientistreview_results_and_decideMethod
        self.log_message("\nCurrentlycallScientistReviewResult...", "REVIEW")
        
        try:
            decision_result = self.scientist_agent.review_results_and_decide(results_summary)
            
            decision = decision_result.get('decision', 'continue_computation')
            reason = decision_result.get('reason', 'noneconcreteby')
            
            self.log_message(f"\n✓ ScientistReviewComplete", "REVIEW")
            self.log_message(f"decision: {decision}", "REVIEW")
            self.log_message(f"by: {reason[:500]}", "REVIEW")
            if len(reason) > 500:
                self.log_message("...(byalreadytruncate)", "REVIEW")
            
            # SavedecisionRecord
            decision_file = os.path.join(self.logs_dir, f"result_review_decision_{self.session_id}.json")
            with open(decision_file, 'w', encoding='utf-8') as f:
                json.dump({
                    'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    'decision': decision,
                    'reason': reason,
                    'results_summary': results_summary,
                    'raw_response': decision_result.get('raw_response', '')
                }, f, ensure_ascii=False, indent=2)
            
            self.log_message(f"\ndecisionRecordalreadySave: {decision_file}", "REVIEW")
            
        except Exception as e:
            self.log_message(f"\n✗ ScientistReviewFailed: {str(e)}", "ERROR")
            self.log_message("Defaultdecision: continue_computation", "REVIEW")
            decision = "continue_computation"
        
        self.log_message("\nResultReviewanddecisionPhaseComplete", "REVIEW")
        self.log_message("="*80, "REVIEW")
        
        return decision
    
    def _workflow_phase_experimental_design(self):
        """
        WorkflowPhase7：ExperimentDesign（Optional）
        
        andScientistDiscussionExperimentDesignPlan
        """
        self.log_message("StartExperimentDesignPhase", "EXPERIMENT")
        self.log_message("="*80, "EXPERIMENT")
        
        self.log_message("\n准备andScientistDiscussionExperimentDesign...", "EXPERIMENT")
        
        # BuildExperimentDesignDiscussion初startMessage
        experiment_prompt = """based onbeforeCalculate/CalculationResult，presentatNeedDesignExperimentValidatePlan。

pleasefromFollowingconsiderExperimentDesign：
1. Candidatematerials备Method（成路线、工艺entry件）
2. materials表征Plan（Need哪some表征手segment）
3. propertycanTestPlan（ifValidateCalculate/CalculationPredict）
4. ExperimentCanlinepropertyand成估算
5. CancanExperiment风险andshouldfor措施

pleaseprovideconcrete、CanworkExperimentDesignSuggestions。"""
        
        try:
            # andScientistDiscussionExperimentDesign
            response = self.scientist_agent.respond_to_assistant(
                assistant_message=experiment_prompt,
                context={
                    "phase": "experimental_design",
                    "project_goal": self.project_goal
                }
            )
            
            self.log_message(f"\n✓ ScientistExperimentDesignSuggestions:", "EXPERIMENT")
            self.log_message(f"{response[:1000]}", "EXPERIMENT")
            if len(response) > 1000:
                self.log_message("...(Suggestionsalreadytruncate)", "EXPERIMENT")
            
            # SaveExperimentDesignPlan
            experiment_file = os.path.join(self.logs_dir, f"experimental_design_{self.session_id}.md")
            with open(experiment_file, 'w', encoding='utf-8') as f:
                f.write("# ExperimentDesignPlan\n\n")
                f.write(f"**Generatetime**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                f.write("## Calculate/CalculationResultSummary\n\n")
                f.write("(based onbefore期Calculate/CalculationResult)\n\n")
                f.write("## ExperimentDesignSuggestions\n\n")
                f.write(response)
            
            self.log_message(f"\nExperimentDesignPlanalreadySave: {experiment_file}", "EXPERIMENT")
            
        except Exception as e:
            self.log_message(f"\n✗ ExperimentDesignDiscussionFailed: {str(e)}", "ERROR")
        
        self.log_message("\nExperimentDesignPhaseComplete", "EXPERIMENT")
        self.log_message("="*80, "EXPERIMENT")
    
    def _workflow_generate_final_report(self, final_plan: str):
        """
        WorkflowPhase8：GenerateFinalComprehensiveReport
        
        integratehasPhaseInfo，GeneratecompleteProjectReport
        
        Args:
            final_plan: FinalExecute/ExecutionPlan
        """
        self.log_message("StartGenerateFinalComprehensiveReport", "REPORT")
        self.log_message("="*80, "REPORT")
        
        # 收集hasKeyInfo
        report_content = []
        
        # 1. Project概述
        report_content.append("# ProjectComprehensiveReport\n")
        report_content.append(f"**Generatetime**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        report_content.append(f"**Session ID**: {self.session_id}\n")
        report_content.append(f"**Workspace**: {self.workspace}\n\n")
        
        # 2. ProjectGoal
        report_content.append("## 1. ProjectGoal\n\n")
        report_content.append(f"{self.project_goal}\n\n")
        
        # 3. DialogueStatistics
        report_content.append("## 2. WorkflowStatistics\n\n")
        report_content.append(f"- DialogueRounds: {self.round_number}\n")
        report_content.append(f"- GenerateCodeFilecount: {len(self.generated_code_files)}\n")
        report_content.append(f"- Execution resultcount: {len(self.execution_results)}\n\n")
        
        # 4. FinalPlan
        report_content.append("## 3. FinalExecute/ExecutionPlan\n\n")
        report_content.append(f"{final_plan}\n\n")
        
        # 5. ToolBuildcase
        report_content.append("## 4. ToolBuildcase\n\n")
        report_content.append(f"ToolOutputDirectory: {self.tools_dir}\n\n")
        
        # ChecktoolsDirectoryunderFile
        try:
            if os.path.exists(self.tools_dir):
                tool_files = [f for f in os.listdir(self.tools_dir) if f.endswith('.py')]
                report_content.append(f"GenerateToolcount: {len(tool_files)}\n\n")
                if tool_files:
                    report_content.append("ToolList:\n")
                    for tool_file in tool_files:
                        report_content.append(f"- {tool_file}\n")
                    report_content.append("\n")
        except Exception as e:
            report_content.append(f"noneReadingToolDirectory: {str(e)}\n\n")
        
        # 6. Execution result
        report_content.append("## 5. Execution result\n\n")
        if self.execution_results:
            for i, result in enumerate(self.execution_results, 1):
                report_content.append(f"### Execute/Execution {i}\n\n")
                report_content.append(f"- Status: {'Success' if result.get('success') else 'Failed'}\n")
                if result.get('code_path'):
                    report_content.append(f"- CodeFile: {result['code_path']}\n")
                if result.get('saved_outputs'):
                    report_content.append(f"- Output filecount: {len(result['saved_outputs'])}\n")
                report_content.append("\n")
        else:
            report_content.append("None availableExecution result\n\n")
        
        # 7. Scientist decision
        report_content.append("## 6. Scientist decisionRecord\n\n")
        scientist_summary = self.scientist_agent.get_summary()
        report_content.append(f"- totalDialoguecount: {scientist_summary.get('total_conversations', 0)}\n")
        report_content.append(f"- totaldecisioncount: {scientist_summary.get('total_decisions', 0)}\n")
        report_content.append(f"- decisionRecordFile: {self.logs_dir}/scientist_decisions_{self.scientist_agent.session_id}.json\n\n")
        
        # 8. FileList
        report_content.append("## 7. GenerateFileList\n\n")
        report_content.append("### LogFile (logs/)\n")
        try:
            if os.path.exists(self.logs_dir):
                log_files = os.listdir(self.logs_dir)
                for log_file in sorted(log_files):
                    report_content.append(f"- {log_file}\n")
                report_content.append("\n")
        except Exception as e:
            report_content.append(f"noneReadingLog directory: {str(e)}\n\n")
        
        report_content.append("### ToolFile (tools/)\n")
        try:
            if os.path.exists(self.tools_dir):
                tool_files = os.listdir(self.tools_dir)
                for tool_file in sorted(tool_files):
                    report_content.append(f"- {tool_file}\n")
                report_content.append("\n")
        except Exception as e:
            report_content.append(f"noneReadingToolDirectory: {str(e)}\n\n")
        
        report_content.append("### CodeandResultFile (workspace root directory)\n")
        try:
            workspace_files = [f for f in os.listdir(self.workspace) 
                             if os.path.isfile(os.path.join(self.workspace, f))]
            for wf in sorted(workspace_files):
                report_content.append(f"- {wf}\n")
            report_content.append("\n")
        except Exception as e:
            report_content.append(f"noneReadingWorkspaceDirectory: {str(e)}\n\n")
        
        # SaveReport
        report_file = os.path.join(self.logs_dir, f"final_report_{self.session_id}.md")
        try:
            with open(report_file, 'w', encoding='utf-8') as f:
                f.write(''.join(report_content))
            
            self.log_message(f"✓ FinalComprehensiveReportalreadyGenerate: {report_file}", "REPORT")
            
            # 显Reportpreview
            self.log_message("\n--- Reportpreview (before50line) ---", "REPORT")
            preview_lines = ''.join(report_content).split('\n')[:50]
            for line in preview_lines:
                self.log_message(line, "REPORT")
            if len(''.join(report_content).split('\n')) > 50:
                self.log_message("...(Reportalreadytruncate)", "REPORT")
            self.log_message("--- Reportpreviewend ---\n", "REPORT")
            
        except Exception as e:
            self.log_message(f"✗ ReportSave failed: {str(e)}", "ERROR")
        
        self.log_message("\nFinalComprehensiveReportGenerateComplete", "REPORT")
        self.log_message("="*80, "REPORT")
    
    # ==================== ToolandStatusManagement ====================
    
    def set_project_goal(self, goal: str):
        """SetProjectGoal"""
        self.project_goal = goal
        self.logger.log(f"Project goal has been set: {goal}", "SYSTEM")
    
    def get_summary(self) -> Dict[str, Any]:
        """GetProjectneed"""
        successful_executions = sum(
            1 for result in self.execution_results 
            if result.get('success', False)
        )
        
        return {
            "session_id": self.session_id,
            "workspace": self.workspace,
            "logs_dir": self.logs_dir,
            "tools_dir": self.tools_dir,
            "code_dir": self.code_dir,
            "project_goal": self.project_goal,
            "dialogue_rounds": self.round_number,
            "code_files_generated": len(self.generated_code_files),
            "executions_completed": len(self.execution_results),
            "successful_executions": successful_executions,
            "current_phase": self.current_phase
        }


    # ==================== Collaborative workflow - mustneed辅助Function ====================

    def log_message(self, message: str, msg_type: str = "INFO"):
        """RecordMessage"""
        self.logger.log(message, msg_type)


    def conduct_dialogue_round(self, round_number: int,) -> Dict[str, Any]:
        """
        Performoneround(s)andScientistDialogue

        Args:
            round_number: DialogueRounds

        Returns:
            DialogueRecord
        """
        self.logger.log(f"Start第{round_number}round(s)Dialogue", "DIALOGUE")
        
        # Buildassistant询问
        if round_number == 1:
            self.conversation_history.append({
                "role": "user",
                "content": self.project_goal
            })

            prompt_for_assistant = f"""ProjectGoal：{self.project_goal}

第{round_number}round(s)Discussion：

pleasefromMaterials Scienceexpertassistant角，Based onProjectGoal，协助检索Info，Clear提问and引导Materials Science家Propose科学property，CanExecute/ExecutionPlan，pleaseDirectlyReturnforScientistInputContent，noteforScientist礼貌，andContent引导property"""
        else:
            # Usingloggercompress_dialogue_historyMethodCompressed历史Dialogue
            compressed_history = self.logger.compress_dialogue_history(
                self.conversation_history.copy(), 
                max_tokens=120000
            )
            
            prompt_for_assistant = f"""第{round_number}round(s)DiscussionStart：

首先pleasebased onbefore{round_number-1}round(s)DiscussionPerformSummary，beforeDiscussionContentifunder：
{compressed_history}

currentavailableTool：
{self._get_available_tools_description()}

atSummarybefore述DialogueContent基础on，please进one步Clear：
1. ononeround(s)Discussioninisno还hasnot解决Technicalissue？
2. Calculate/CalculationPlanconcreteArguments（ifData划、ModelSelectionetc.）
3. Execute/Executionlayerissueand困难
4. CurrentlyavailableToolisnoSufficient，isnoNeed引入newTool？
5. isnoCanwithStartExecute/ExecutionCalculate/Calculation？

您workisassistant，ReturnContentwillDirectlyworkisMaterials Science家InputContent，引导ScientistimproveCanExecute/ExecutionplanPlan"""
        
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt_for_assistant}
        ]

        # Use unified API client call_llm method
        response = self.api_client.call_llm(
            messages=messages,
            temperature=0.7,
        )
        assistant_message_to_scientist = response["choices"][0]["message"]["content"]
        
        self.conversation_history.append({
            "role": "assistant",
            "content": assistant_message_to_scientist
        })
        
        self.log_message(f"assistant询问: {assistant_message_to_scientist}", "ASSISTANT")
        
        # Scientistreturnshould
        scientist_response = self.scientist_agent.respond_to_assistant(
            assistant_message_to_scientist,
            context={
                "round": round_number,
                "project_goal": self.project_goal,
                "available_tools": self._get_available_tools_description()
            }
        )
        
        self.log_message(f"Scientistreturnshould: {scientist_response}", "SCIENTIST")
        
        self.conversation_history.append({
            "role": "scientist",
            "content": scientist_response
        })

        self.save_conversation(self.conversation_history)
        


    def save_conversation(self, conversation_history: List[Dict[str, Any]]):
        """
        SaveDialogue history

        Args:
            conversation_history: Dialogue historyList
        """
        # SaveatlogsDirectory
        conv_file = os.path.join(self.logs_dir, f"conversation_history.json")
        try:
            with open(conv_file, 'w', encoding='utf-8') as f:
                json.dump(conversation_history, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Dialogue historySave failed: {e}")

    
    def should_stop_dialogue(self) -> bool:
        """
        JudgmentisnoShouldStopDialogue，EnterunderonePhase
        
        Returns:
            isnoStopDialogue
        """
        if self.round_number < 3:
            return False  # 至few3round(s)Dialogue
        
        # Usingloggercompress_dialogue_historyMethodCompressedDialogue history
        compressed_dialogues = self.logger.compress_dialogue_history(
            self.conversation_history.copy(), 
            max_tokens=120000
        )
        
        prompt = f"""based onandScientist{self.round_number}round(s)Discussion：

{compressed_dialogues}

pleaseJudgmentisnoMeanwhilefullsufficientFollowing三item(s)standard：
1. Calculate/CalculationPlanhasKeyDetailsalreadyClear
2. ScientistforPlan表Can
3. CanwithStartGenerateExecute/ExecutionCode

pleasereturn答"is，pleaseExecute/ExecutionunderonePhaseTask"or"no，pleaseContinue进one步深入Discussion"，andDescriptionby。"""
        
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt}
        ]
        
        # Use unified API client call_llm method
        response = self.api_client.call_llm(
            messages=messages,
            temperature=0.3,
        )
        decision = response["choices"][0]["message"]["content"]
        
        self.log_message(f"StopDialogueJudgment: {decision}", "PLANNING")
        
        should_stop = "is" in decision[:10] or "yes" in decision[:20].lower()
        
        return should_stop
    
    def _get_available_tools_description(self, include_new_tools: bool = False, update_all: bool = False) -> str:
        """
        GetcurrentavailableToolDescription
        
        Args:
            include_new_tools: isnoContainsnewGenerateTool（self.tools_dir）
        
        Returns:
            ToolDescriptioncharactersstring
        """
        # BuildToolPathList（ConvertisforPath）
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        tool_paths = []
        
        # will成熟ToolforPathConvertisforPath
        for path in self.mature_tools_paths:
            if os.path.isabs(path):
                tool_paths.append(path)
            else:
                tool_paths.append(os.path.join(project_root, path))
        
        # IfNeedContainsnewGenerateTool（already经isforPath）
        if include_new_tools:
            tool_paths.append(self.tools_dir)

        self.tool_manager.descriptions_update(tool_box_paths=tool_paths,update_all=update_all)
        
        # Using tool_manager GethasToolDescription
        all_descriptions = self.tool_manager.get_all_tool_description(tool_paths)
        
        # Format化Descriptionischaractersstring
        if not all_descriptions:
            return "None availableavailableTool"

        
        return all_descriptions