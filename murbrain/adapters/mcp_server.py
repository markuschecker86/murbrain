"""
MurBrain MCP Server — gives any MCP-compatible AI tool persistent associative memory.

Works with: Claude Code, Cline, Roo Code, OpenCode, Cursor, Windsurf.

Usage:
    murbrain mcp-serve --db project.db

Config (claude_desktop_config.json):
    {
        "mcpServers": {
            "murbrain": {
                "command": "murbrain",
                "args": ["mcp-serve", "project.db"]
            }
        }
    }
"""
import json
import sys

try:
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp.types import Tool, TextContent
    HAS_MCP = True
except ImportError:
    HAS_MCP = False

from murbrain.brain import Brain


def serve(db_path: str):
    """Start the MCP server with stdio transport."""
    if not HAS_MCP:
        print("MCP server requires: pip install murbrain[mcp]", file=sys.stderr)
        sys.exit(1)

    brain = Brain(db_path)
    server = Server("murbrain")

    @server.list_tools()
    async def list_tools():
        return [
            Tool(
                name="brain_think",
                description="Activate a concept and find all associated concepts via spreading activation. Returns related concepts with activation levels.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "concept": {"type": "string", "description": "The concept to activate"},
                        "max_results": {"type": "integer", "description": "Maximum results (default: 20)", "default": 20},
                    },
                    "required": ["concept"],
                },
            ),
            Tool(
                name="brain_learn",
                description="Create or strengthen a connection between two concepts in the brain.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "concept_a": {"type": "string", "description": "First concept"},
                        "concept_b": {"type": "string", "description": "Second concept"},
                        "weight": {"type": "number", "description": "Connection strength 0.0-1.0 (default: 0.5)", "default": 0.5},
                    },
                    "required": ["concept_a", "concept_b"],
                },
            ),
            Tool(
                name="brain_observe",
                description="Record that two concepts were used together. Strengthens their connection via Hebbian learning.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "concept_a": {"type": "string", "description": "First concept"},
                        "concept_b": {"type": "string", "description": "Second concept"},
                    },
                    "required": ["concept_a", "concept_b"],
                },
            ),
            Tool(
                name="brain_forget",
                description="Remove a concept and all its connections from the brain.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "concept": {"type": "string", "description": "The concept to forget"},
                    },
                    "required": ["concept"],
                },
            ),
            Tool(
                name="brain_stats",
                description="Get brain statistics: neuron count, synapse count, average weight.",
                inputSchema={"type": "object", "properties": {}},
            ),
            Tool(
                name="brain_confidence",
                description="Get the confidence level for a concept (0.0-1.0) based on connection strength and recency.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "concept": {"type": "string", "description": "The concept to check"},
                    },
                    "required": ["concept"],
                },
            ),
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict):
        if name == "brain_think":
            result = brain.think(arguments["concept"], arguments.get("max_results", 20))
            if not result:
                return [TextContent(type="text", text=f"No associations found for '{arguments['concept']}'")]
            lines = [f"🧠 Spreading Activation: '{arguments['concept']}'", ""]
            for concept, activation in result.items():
                bar = "█" * int(activation * 20)
                lines.append(f"  {concept:25s} {activation:.3f} {bar}")
            return [TextContent(type="text", text="\n".join(lines))]

        elif name == "brain_learn":
            brain.learn(
                arguments["concept_a"],
                arguments["concept_b"],
                weight=arguments.get("weight", 0.5),
            )
            return [TextContent(type="text", text=f"Learned: {arguments['concept_a']} ↔ {arguments['concept_b']} (weight: {arguments.get('weight', 0.5)})")]

        elif name == "brain_observe":
            new_weight = brain.observe(arguments["concept_a"], arguments["concept_b"])
            return [TextContent(type="text", text=f"Observed co-activation: {arguments['concept_a']} + {arguments['concept_b']} → new weight: {new_weight:.3f}")]

        elif name == "brain_forget":
            if brain.forget(arguments["concept"]):
                return [TextContent(type="text", text=f"Forgot '{arguments['concept']}' and all connections")]
            return [TextContent(type="text", text=f"Concept '{arguments['concept']}' not found")]

        elif name == "brain_stats":
            s = brain.stats()
            return [TextContent(type="text", text=json.dumps(s, indent=2))]

        elif name == "brain_confidence":
            conf = brain.get_confidence(arguments["concept"])
            return [TextContent(type="text", text=f"Confidence for '{arguments['concept']}': {conf:.3f}")]

        return [TextContent(type="text", text=f"Unknown tool: {name}")]

    import asyncio
    asyncio.run(stdio_server(server))
