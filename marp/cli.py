"""
Command Line Interface for MARP

Provides CLI to run collaborative materials science research workflows.
"""

import argparse
import os
import sys
from pathlib import Path

# Add the package to path for development
sys.path.insert(0, str(Path(__file__).parent))

from marp import CollaborativeWorkflow


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="MARP - Collaborative Materials Science Research Platform",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Usage examples:
  marp run --goal "Design high-capacity lithium battery cathode materials" --api-key YOUR_API_KEY
  marp test --api-key YOUR_API_KEY
  marp tools
        """
    )

    parser.add_argument(
        "--version", "-v",
        action="version",
        version="MARP 1.0.0"
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # run command
    run_parser = subparsers.add_parser(
        "run",
        help="Run the complete collaborative workflow"
    )
    run_parser.add_argument(
        "--goal", "-g",
        required=True,
        help="Research goal description"
    )
    run_parser.add_argument(
        "--api-key", "-k",
        help="DeepSeek API key (can also be set via DEEPSEEK_API_KEY env variable)"
    )
    run_parser.add_argument(
        "--log-dir", "-l",
        default="./marp_sessions",
        help="Log directory (default: ./marp_sessions)"
    )
    run_parser.add_argument(
        "--max-rounds", "-m",
        type=int,
        default=5,
        help="Maximum dialogue rounds (default: 5)"
    )

    # test command
    test_parser = subparsers.add_parser(
        "test",
        help="Run system tests"
    )
    test_parser.add_argument(
        "--api-key", "-k",
        help="DeepSeek API key"
    )
    test_parser.add_argument(
        "--log-dir", "-l",
        default="./test_sessions",
        help="Test log directory (default: ./test_sessions)"
    )

    # tools command
    tools_parser = subparsers.add_parser(
        "tools",
        help="Show available tools list"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    # Get API key (only when needed)
    api_key = None
    if hasattr(args, 'api_key'):
        api_key = args.api_key or os.getenv("DEEPSEEK_API_KEY")
    elif args.command in ["run", "test"]:
        api_key = os.getenv("DEEPSEEK_API_KEY")

    if args.command in ["run", "test"] and not api_key:
        print("❌ Error: API key is required", file=sys.stderr)
        print("Please use --api-key argument or set DEEPSEEK_API_KEY environment variable", file=sys.stderr)
        sys.exit(1)

    try:
        if args.command == "run":
            run_workflow(args, api_key)
        elif args.command == "test":
            run_tests(args, api_key)
        elif args.command == "tools":
            show_tools()
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


def run_workflow(args, api_key):
    """Run the complete workflow."""
    print("🚀 Starting MARP collaborative workflow...")
    print(f"🎯 Research goal: {args.goal}")
    print(f"📁 Log directory: {args.log_dir}")
    print()

    try:
        # Create workflow
        workflow = CollaborativeWorkflow(
            api_key=api_key,
            master_log_dir=args.log_dir
        )

        print("✅ System initialization complete")
        print("🤖 Starting collaborative session...")

        # Run workflow
        workflow.run(args.goal, max_rounds=args.max_rounds)

        print("\n🎉 Workflow execution complete!")
        print(f"📊 Session ID: {workflow.session_id}")
        print(f"📁 Full logs: {workflow.session_dir}")

    except KeyboardInterrupt:
        print("\n⚠️  User interrupted execution")
    except Exception as e:
        print(f"❌ Execution error: {e}", file=sys.stderr)
        sys.exit(1)


def run_tests(args, api_key):
    """Run system tests."""
    print("🧪 Running MARP system tests...")
    print(f"📁 Test log directory: {args.log_dir}")
    print()

    try:
        # Create test workflow
        workflow = CollaborativeWorkflow(
            api_key=api_key,
            master_log_dir=args.log_dir
        )

        # Run basic functionality tests
        test_basic_functionality(workflow)

        print("\n✅ All tests passed!")

    except Exception as e:
        print(f"❌ Test failed: {e}", file=sys.stderr)
        sys.exit(1)


def test_basic_functionality(workflow):
    """Test basic functionality."""
    print("Test 1: Agent initialization...")
    assert workflow.assistant is not None, "Assistant agent not initialized"
    assert workflow.scientist is not None, "Scientist agent not initialized"
    print("✅ Agent initialization OK")

    print("Test 2: Tool loading...")
    tools = workflow.assistant._get_available_tools()
    assert "DFT Calculation" in tools, "DFT tool not found"
    assert "Machine Learning" in tools, "Machine Learning tool not found"
    print(f"✅ Tool loading OK ({tools.count('•')} tools)")

    print("Test 3: System prompt...")
    assert "available" in workflow.assistant.system_prompt.lower(), "System prompt missing tool info"
    print("✅ System prompt OK")


def show_tools():
    """Show available tools list."""
    print("🔧 MARP Available Tools")
    print("=" * 50)

    try:
        from .assistant_agent import EnhancedAssistantAgent

        # Create temporary agent to get tool info
        agent = EnhancedAssistantAgent(api_key="dummy")
        tools_info = agent._get_available_tools()

        print(tools_info)

    except Exception as e:
        print(f"❌ Failed to get tool info: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()