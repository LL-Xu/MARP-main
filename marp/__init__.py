"""
MARP - Materials and AI Research Platform

A comprehensive framework for AI-assisted materials discovery and development,
featuring collaborative agents, automated code generation, and intelligent debugging.
"""

__version__ = "1.0.0"
__author__ = "MARP Team"
__description__ = "Collaborative AI System for Materials Science Research"

from .assistant_agent import EnhancedAssistantAgent
from .materials_scientist_agent import EnhancedMaterialsScienceAgent
from .backup.collaborative_workflow import CollaborativeWorkflow

__all__ = [
    'EnhancedAssistantAgent',
    'EnhancedMaterialsScienceAgent',
    'CollaborativeWorkflow',
    # Tool functions will be added dynamically
]

# Add tool functions to __all__
try:
    import sys
    from pathlib import Path
    # Add func_tools to path if not already there
    func_tools_path = Path(__file__).parent.parent / 'func_tools'
    if str(func_tools_path) not in sys.path:
        sys.path.insert(0, str(func_tools_path))
    
    import agent_tools
    if hasattr(agent_tools, 'TOOL_DEFINITIONS'):
        tool_names = list(agent_tools.TOOL_DEFINITIONS.keys())
        __all__.extend(tool_names)
        # Make tool functions available at package level
        for tool_name in tool_names:
            if hasattr(agent_tools, tool_name):
                globals()[tool_name] = getattr(agent_tools, tool_name)
except ImportError:
    pass