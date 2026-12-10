# graph.py
"""
ForgeUI LangGraph Workflow Orchestrator.

Defines the multi-agent UI generation pipeline graph, wiring specialist nodes,
code generation, rendering, and visual critique loops.
"""

import os
from langgraph.graph.state import END, START, StateGraph
from config import get_settings
from schemas import ForgeState, ProjectContext
from nodes import (
    guardrail_node,
    blocked_node,
    clarify_node,
    clarify_input_node,
    router_node,
    patch_node,
    evolve_node,
    planner_node,
    dispatch_task,
    worker_node,
    synthesize_node,
    generate_logo_node,
    generate_code_node,
    render_ui_node,
    visual_critic_node,
    visual_refiner_node,
    syntax_fixer_node,
    summary_node,
    blueprint_setup_node,
    builder_agent_node,
)

settings = get_settings()

# ── Assemble StateGraph ───────────────────────────────────────

builder = StateGraph(ForgeState, context_schema=ProjectContext)

# Active Option B Production Engine Nodes
builder.add_node("guardrail",       guardrail_node)
builder.add_node("blocked",         blocked_node)
builder.add_node("clarify",         clarify_node)
builder.add_node("clarify_input",   clarify_input_node)
builder.add_node("blueprint_setup", blueprint_setup_node)
builder.add_node("builder_agent",   builder_agent_node)

# Legacy pipeline nodes retained for checkpoint deserialization / FORGE_AGENT_MODE=false fallback
builder.add_node("router",          router_node)
builder.add_node("patch",           patch_node)
builder.add_node("evolve",          evolve_node)
builder.add_node("planner",         planner_node)
builder.add_node("worker",          worker_node)
builder.add_node("synthesize",      synthesize_node)
builder.add_node("generate_logo",   generate_logo_node)
builder.add_node("generate_code",   generate_code_node)
builder.add_node("render_ui",       render_ui_node)
builder.add_node("visual_critic",   visual_critic_node)
builder.add_node("visual_refiner",  visual_refiner_node)
builder.add_node("syntax_fixer",    syntax_fixer_node)
builder.add_node("summary",         summary_node)

def _route_after_logo(state: ForgeState) -> str:
    use_agent = (os.getenv("FORGE_AGENT_MODE", "true") or "true").strip().lower() not in ("0", "false", "no", "off")
    return "builder_agent" if use_agent else "generate_code"


# Edges
builder.add_edge(START, "guardrail")
builder.add_edge("blueprint_setup", "builder_agent")
builder.add_edge("builder_agent", "render_ui")
builder.add_conditional_edges("planner", dispatch_task)
builder.add_edge("worker", "synthesize")
builder.add_edge("synthesize", "generate_logo")
builder.add_conditional_edges("generate_logo", _route_after_logo, {"builder_agent": "builder_agent", "generate_code": "generate_code"})
builder.add_edge("generate_code", "render_ui")          # Legacy Generate -> Render
builder.add_edge("render_ui", "visual_critic")         # Render -> Adversarial Multi-Route Critic
builder.add_edge("syntax_fixer", "render_ui")          # Legacy Syntax fix -> Re-render
builder.add_edge("visual_refiner", "render_ui")        # Legacy Visual refinement -> Re-render
builder.add_edge("summary", END)
builder.add_edge("blocked", END)

# In-memory compiled graph (for non-checkpointed or local testing runs)
graph = builder.compile()

# ── Postgres Checkpointed Graph Lifecycle ─────────────────────

_async_graph = None
_pool = None


async def reset_graph_pool():
    """Resets the Postgres connection pool if connections were dropped."""
    global _pool, _async_graph
    if _pool is not None:
        try:
            await _pool.close()
        except Exception:
            pass
        _pool = None
    _async_graph = None

async def get_graph():
    """Retrieve or initialize the persistent async Postgres-checkpointed graph instance."""
    global _async_graph, _pool
    if _async_graph is None or _pool is None:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from psycopg_pool import AsyncConnectionPool

        _pool = AsyncConnectionPool(
            conninfo=settings.supabase_db_url,
            max_size=15,
            max_idle=45,
            max_lifetime=300,
            check=AsyncConnectionPool.check_connection,
            open=False,
            kwargs={
                "autocommit": True,
                "prepare_threshold": None,
                "keepalives": 1,
                "keepalives_idle": 15,
                "keepalives_interval": 5,
                "keepalives_count": 3,
                "connect_timeout": 10,
            }
        )
        await _pool.open()
        checkpointer = AsyncPostgresSaver(_pool)
        await checkpointer.setup()
        _async_graph = builder.compile(checkpointer=checkpointer)
    return _async_graph


async def close_graph_pool():
    """Cleanly shut down Postgres connection pool on application termination."""
    await reset_graph_pool()


__all__ = [
    "builder",
    "graph",
    "get_graph",
    "close_graph_pool",
    "guardrail_node",
    "blocked_node",
    "clarify_node",
    "router_node",
    "patch_node",
    "evolve_node",
    "planner_node",
    "dispatch_task",
    "worker_node",
    "synthesize_node",
    "generate_logo_node",
    "generate_code_node",
    "render_ui_node",
    "visual_critic_node",
    "visual_refiner_node",
    "syntax_fixer_node",
    "summary_node",
    "blueprint_setup_node",
    "builder_agent_node",
]