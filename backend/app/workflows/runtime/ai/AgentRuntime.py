"""AI-agent runtime facade."""
from app.workflows.nodes.ai.AIAgent import AIAgentNode

AgentRuntime = AIAgentNode

__all__ = ["AgentRuntime"]
