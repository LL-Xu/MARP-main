"""
Tool Description Module
Generates and formats tool descriptions for LLM consumption.
"""

from typing import Dict, Any


class ToolDescriptions:
    """Tool description generator."""

    def get_available_tools(self) -> str:
        """
        Get available tool descriptions.

        Returns:
            Tool description string
        """
        return """
Available tools and capabilities:

1. Data Processing Tools:
   - pandas: Data analysis and processing
   - numpy: Numerical computation
   - matplotlib/seaborn: Data visualization

2. Machine Learning Tools:
   - scikit-learn: Traditional machine learning algorithms
   - torch: Deep learning framework
   - transformers: Pre-trained models

3. Chemistry/Materials Science Tools:
   - pymatgen: Materials science computation
   - ase: Atomic Simulation Environment
   - rdkit: Cheminformatics

4. File and System Tools:
   - os/pathlib: File system operations
   - json/csv: Data format processing
   - subprocess: System command execution

5. Development Tools:
   - pytest: Test framework
   - logging: Logging
   - argparse: CLI argument parsing
"""

    def get_available_tools_description(self) -> str:
        """
        Get detailed available tool descriptions.

        Returns:
            Detailed tool description string
        """
        return self.get_available_tools()

    def format_new_tools_description(self, new_tools: Dict[str, Any]) -> str:
        """
        Format new tool descriptions.

        Args:
            new_tools: New tool dictionary

        Returns:
            Formatted tool description string
        """
        if not new_tools or not new_tools.get('tools'):
            return "No newly built tools available"

        description = "Newly built tool functions:\n\n"

        for tool in new_tools['tools']:
            description += f"🔧 {tool['name']}\n"
            description += f"   Functionality: {tool['description']}\n"
            if 'filepath' in tool:
                description += f"   File: {tool['filepath']}\n"
            description += "\n"

        if new_tools.get('module_file'):
            description += f"📦 Integrated module: {new_tools['module_file']}\n"

        return description