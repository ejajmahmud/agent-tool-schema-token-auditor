"""Agent Tool Schema Token Auditor: measures and compacts MCP/OpenAI tool catalogs."""
from .core import (
    SchemaAuditFinding,
    SchemaAuditReport,
    SchemaAuditorError,
    ToolTokenBreakdown,
    audit_tool_catalog,
    compact_tool_schema,
    estimate_tokens,
)

__version__ = "0.1.0"
__all__ = [
    "SchemaAuditFinding",
    "SchemaAuditReport",
    "SchemaAuditorError",
    "ToolTokenBreakdown",
    "audit_tool_catalog",
    "compact_tool_schema",
    "estimate_tokens",
]
