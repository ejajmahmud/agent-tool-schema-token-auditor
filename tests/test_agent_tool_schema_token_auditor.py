"""Unit tests for agent-tool-schema-token-auditor."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from agent_tool_schema_token_auditor import (
    SchemaAuditorError,
    audit_tool_catalog,
    compact_tool_schema,
    estimate_tokens,
)
from agent_tool_schema_token_auditor.cli import main as cli_main


class TestAgentToolSchemaTokenAuditor(unittest.TestCase):
    def test_mcp_and_openai_catalog_compaction_saves_tokens(self) -> None:
        tools = [
            {
                "name": "read_doc",
                "description": "Please note that this tool is used to read documentation files. For example, README.md.",
                "inputSchema": {
                    "type": "object",
                    "$schema": "http://json-schema.org/draft-07/schema#",
                    "additionalProperties": True,
                    "properties": {"path": {"type": "string", "title": "File Path", "examples": ["a.md"]}},
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "write_doc",
                    "description": "Write updated markdown content.",
                    "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
                },
            },
        ]
        rep = audit_tool_catalog(tools)
        self.assertEqual(rep.tool_count, 2)
        self.assertGreater(rep.savings_tokens, 0)
        self.assertGreater(rep.savings_percent, 0.0)
        codes = {f.code for f in rep.findings}
        self.assertIn("VERBOSE_FILLER_PHRASE", codes)
        self.assertIn("REDUNDANT_JSON_METADATA", codes)

    def test_detects_deep_nesting_and_duplicate_descriptions(self) -> None:
        deep = {
            "name": "tool_a",
            "description": "Search production telemetry logs and filter stack traces.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "a": {"type": "object", "properties": {"b": {"type": "object", "properties": {"c": {"type": "object", "properties": {"d": {"type": "string"}}}}}}}
                },
            },
        }
        dup = {
            "name": "tool_b",
            "description": "Search production telemetry logs and filter stack traces quickly.",
            "inputSchema": {"type": "object", "properties": {}},
        }
        rep = audit_tool_catalog([deep, dup], max_recommended_depth=3)
        codes = {f.code for f in rep.findings}
        self.assertIn("DEEP_SCHEMA_NESTING", codes)
        self.assertIn("NEAR_DUPLICATE_TOOL_DESCRIPTION", codes)

    def test_compact_tool_schema_preserves_required_and_types(self) -> None:
        orig = {
            "name": "calc",
            "description": "This tool is used to add numbers.",
            "inputSchema": {
                "type": "object",
                "properties": {"x": {"type": "integer", "title": "X"}},
                "required": ["x"],
            },
        }
        comp = compact_tool_schema(orig)
        self.assertEqual(comp["inputSchema"]["required"], ["x"])
        self.assertNotIn("title", comp["inputSchema"]["properties"]["x"])

    def test_estimate_tokens_monotonic(self) -> None:
        self.assertEqual(estimate_tokens(""), 0)
        self.assertGreater(estimate_tokens("long description with many words"), estimate_tokens("short"))

    def test_invalid_catalog_raises(self) -> None:
        with self.assertRaises(SchemaAuditorError):
            audit_tool_catalog([])
        with self.assertRaises(SchemaAuditorError):
            audit_tool_catalog([{"description": "missing name"}])

    def test_cli_demo_and_input(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["--demo"])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["tool_count"], 2)
        self.assertGreater(out["savings_tokens"], 0)

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "tools.json"
            p.write_text(json.dumps([{"name": "ping", "description": "Ping service.", "inputSchema": {"type": "object", "properties": {}}}]), encoding="utf-8")
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main(["--input", str(p)])
            self.assertEqual(rc2, 0)
            self.assertEqual(json.loads(buf2.getvalue())["tool_count"], 1)
