"""
Enhanced Materials Science Expert Agent
Focuses on catalyst development technical decisions and scientific judgment.
"""

import os
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from .api_client import APIClient


class EnhancedMaterialsScienceAgent:
    """Enhanced materials science expert agent - technical expert role."""
    
    def __init__(self, api_key: str, log_dir: str = "./scientist_logs", provider: str = 'qwen'):
        """
        Initialize scientist agent.
        
        Args:
            api_key: API key
            log_dir: Log directory (flat structure, no session subdirectories)
            provider: LLM provider ('deepseek', 'kimi', 'qwen', 'azure')
        """
        # Initialize API client
        self.api_client = APIClient(api_key=api_key, provider=provider)
        self.provider = provider
        
        # Session ID
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Log directory (flat, directly uses provided log_dir)
        self.log_dir = os.path.abspath(log_dir)
        os.makedirs(self.log_dir, exist_ok=True)
        
        # Backward compatibility
        self.session_dir = self.log_dir
        
        # Dialogue history
        self.conversation_history = []
        
        # System prompt - fixed scientist role definition
        self.system_prompt = """You are a materials science expert specializing in materials computation, design, and development.

Your areas of expertise:
- Density Functional Theory (DFT) calculation methods and materials design
- Materials structure-property relationship analysis
- Machine learning applications in materials screening
- Experimental synthesis strategies and validation methods

Your responsibilities:
1. Provide scientific guidance and technical decisions for materials design
2. Evaluate the scientific validity of computation plans
3. Interpret the physical meaning of calculation metrics
4. Judge the reliability of screening results
5. Decide when to enter the experimental validation phase (if applicable)
6. Design experimental preparation and characterization plans (if applicable)

Available tool packages:
- DFT Calculator Tool: Calculate materials electronic structure and properties
- Machine Learning Tool: Train predictive models and perform high-throughput screening
- Result Analysis Tool: Statistical analysis and materials ranking

You need to:
- Make decisions based on scientific principles
- Clearly identify issues in plans and suggest improvements
- Judge whether calculation results are sufficient to enter the next phase
- Provide concrete, actionable technical suggestions

Please conduct discussions and decisions with a professional, rigorous scientific attitude, forming executable plans."""
        
        # Decision records
        self.decisions = []
        
        self._log_message("Scientist agent initialization complete", "SYSTEM")
    
    def _log_message(self, message: str, msg_type: str = "INFO"):
        """Record message to log file (with timestamped filename)."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_file = os.path.join(self.log_dir, f"scientist_{self.session_id}.log")
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] [{msg_type}] {message}\n")
    
    def respond_to_assistant(self, assistant_message: str, 
                            context: Dict[str, Any] = None) -> str:
        """
        Respond to assistant inquiries or suggestions.
        
        Args:
            assistant_message: Assistant message
            context: Context information (available tools, current progress, etc.)
            
        Returns:
            Scientist reply
        """
        self._log_message(f"Received assistant message: {assistant_message}", "INPUT")
        
        # Build message
        user_content = f"Assistant message:\n{assistant_message}"
        
        if context:
            user_content += f"\n\nCurrent context:\n{json.dumps(context, ensure_ascii=False, indent=2)}"
        
        self.conversation_history.append({
            "role": "user",
            "content": user_content
        })
        
        messages = [
            {"role": "system", "content": self.system_prompt}
        ] + self.conversation_history
        
        self._log_message("Calling API...", "API")
        response = self.api_client.call_llm(messages, temperature=0.7)
        scientist_reply = response["choices"][0]["message"]["content"]
        
        self.conversation_history.append({
            "role": "assistant",
            "content": scientist_reply
        })
        
        self._log_message(f"Scientist reply: {scientist_reply}", "OUTPUT")
        
        return scientist_reply
    
    def evaluate_plan(self, plan: Dict[str, Any]) -> Dict[str, Any]:
        """
        Evaluate a computation plan.
        
        Args:
            plan: Computation plan details
            
        Returns:
            Evaluation result including approval status, suggestions, etc.
        """
        prompt = f"""Please evaluate the scientific validity of the following computation plan:

{json.dumps(plan, ensure_ascii=False, indent=2)}

Please evaluate from the following perspectives:
1. Whether the calculation metrics selection is appropriate
2. Whether the sampling strategy is sound
3. Suitability of the machine learning method
4. Potential scientific risks

Please return the evaluation result in JSON format as follows:
{{
    "decision": "approved" or "needs_modification",
    "reason": "Detailed evaluation rationale, including specific suggestions and key risk points"
}}"""
        
        self.conversation_history.append({
            "role": "user",
            "content": prompt
        })
        
        messages = [
            {"role": "system", "content": self.system_prompt}
        ] + self.conversation_history
        
        self._log_message("Calling API to evaluate plan...", "API")
        response = self.api_client.call_llm(messages, temperature=0.7)
        evaluation_text = response["choices"][0]["message"]["content"]
        
        self.conversation_history.append({
            "role": "assistant",
            "content": evaluation_text
        })
        
        # Parse JSON response
        try:
            # Extract JSON part (may contain markdown code blocks)
            if "```json" in evaluation_text:
                json_str = evaluation_text.split("```json")[1].split("```")[0].strip()
            elif "```" in evaluation_text:
                json_str = evaluation_text.split("```")[1].split("```")[0].strip()
            else:
                json_str = evaluation_text.strip()
            
            evaluation_result = json.loads(json_str)
            decision_str = evaluation_result.get("decision", "needs_modification")
            reason = evaluation_result.get("reason", evaluation_text)
            approved = decision_str == "approved"
        except (json.JSONDecodeError, KeyError, IndexError) as e:
            self._log_message(f"JSON parse failed: {e}, using default parsing", "WARNING")
            # Fall back to text parsing
            approved = "approved" in evaluation_text.lower() or "Approved" in evaluation_text
            reason = evaluation_text
        
        decision = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "plan": plan,
            "decision": "approved" if approved else "needs_modification",
            "reason": reason,
            "approved": approved,
            "raw_response": evaluation_text
        }
        
        self.decisions.append(decision)
        
        return decision
    
    def review_results_and_decide(self, results: Dict[str, Any]) -> Dict[str, str]:
        """
        Review calculation results and decide next steps.
        
        Args:
            results: Calculation results
            
        Returns:
            Decision result: 'proceed_to_experiment', 'refine_approach', or 'continue_computation'
        """
        prompt = f"""Please review the following calculation results:

{json.dumps(results, ensure_ascii=False, indent=2)}

Based on the results, please judge:
1. Are the results reliable? Is there any anomalous data?
2. Do the screened candidate materials meet target performance requirements?
3. Is further calculation or plan optimization needed?
4. Can we proceed to the next phase (e.g., experimental validation)?

Please return the decision result in JSON format as follows:
{{
    "decision": "proceed_to_experiment" or "refine_approach" or "continue_computation",
    "reason": "Detailed analysis rationale, including result reliability assessment, candidate material evaluation, and next step suggestions"
}}"""
        
        self.conversation_history.append({
            "role": "user",
            "content": prompt
        })
        
        messages = [
            {"role": "system", "content": self.system_prompt}
        ] + self.conversation_history
        
        self._log_message("Calling API to review results...", "API")
        response = self.api_client.call_llm(messages, temperature=0.7)
        review_text = response["choices"][0]["message"]["content"]
        
        self.conversation_history.append({
            "role": "assistant",
            "content": review_text
        })
        
        # Parse JSON response
        try:
            # Extract JSON part (may contain markdown code blocks)
            if "```json" in review_text:
                json_str = review_text.split("```json")[1].split("```")[0].strip()
            elif "```" in review_text:
                json_str = review_text.split("```")[1].split("```")[0].strip()
            else:
                json_str = review_text.strip()
            
            review_result = json.loads(json_str)
            decision = review_result.get("decision", "continue_computation")
            reason = review_result.get("reason", review_text)
        except (json.JSONDecodeError, KeyError, IndexError) as e:
            self._log_message(f"JSON parse failed: {e}, using default parsing", "WARNING")
            # Fall back to text parsing
            if "proceed_to_experiment" in review_text.lower():
                decision = "proceed_to_experiment"
            elif "refine_approach" in review_text.lower():
                decision = "refine_approach"
            else:
                decision = "continue_computation"
            reason = review_text
        
        result = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "decision": decision,
            "reason": reason,
            "results_summary": results,
            "raw_response": review_text
        }
        
        self.decisions.append(result)
        
        return result
        
    def get_summary(self) -> Dict[str, Any]:
        """Get scientist agent work summary."""
        return {
            "session_id": self.session_id,
            "log_dir": self.log_dir,
            "total_conversations": len(self.conversation_history),
            "total_decisions": len(self.decisions)
        }


if __name__ == "__main__":
    # Test
    api_key = "your_api_key_here"
    scientist = EnhancedMaterialsScienceAgent(
        api_key=api_key,
        log_dir="./test_scientist_logs",
        provider='qwen'
    )
    print("Scientist agent initialization complete")
    print(f"Log directory: {scientist.log_dir}")
    print(f"Session ID: {scientist.session_id}")
