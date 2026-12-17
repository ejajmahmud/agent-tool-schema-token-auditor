"""CLI entrypoint for agent-tool-schema-token-auditor."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import SchemaAuditorError, audit_tool_catalog


def _demo_catalog() -> List[Dict[str, Any]]:
    return [
        {
            "name": "github_search_issues",
            "description": "Please note that this tool is used to search GitHub issues and pull requests across repositories. For example, query='is:open bug'.",
            "inputSchema": {
                "type": "object",
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "additionalProperties": True,
                "properties": {
                    "query": {"type": "string", "title": "Query", "description": "This parameter is used to filter GitHub issues."},
                    "filters": {
                        "type": "object",
                        "properties": {
                            "labels": {
                                "type": "object",
                                "properties": {
                                    "include": {
                                        "type": "object",
                                        "properties": {"name": {"type": "string", "examples": ["bug"]}},
                                    }
                                },
                            }
                        },
                    },
                },
                "required": ["query"],
            },
        },
        {
            "type": "function",
            "function": {
                "name": "github_find_issues",
                "description": "Please note that this tool is used to search GitHub issues and pull requests across repositories.",
                "parameters": {
                    "type": "object",
                    "properties": {"q": {"type": "string", "title": "Q"}},
                    "required": ["q"],
                },
            },
        },
    ]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agent-tool-schema-token-auditor",
        description="Audit MCP/OpenAI tool schemas for bloat, nesting depth, and token savings.",
    )
    parser.add_argument("--demo", action="store_true", help="Audit built-in MCP + OpenAI demo tool catalog")
    parser.add_argument("--input", type=str, help="Path to JSON file containing list of tool declarations")
    parser.add_argument("--max-depth", type=int, default=3, help="Max recommended nesting depth")
    args = parser.parse_args(argv)

    try:
        if args.demo:
            catalog = _demo_catalog()
        elif args.input:
            catalog = json.loads(Path(args.input).read_text(encoding="utf-8"))
        else:
            parser.error("Provide --input <tools.json> or --demo")
            return 2
        if not isinstance(catalog, list):
            raise SchemaAuditorError("Tool catalog JSON must be a list of tool objects")
        report = audit_tool_catalog(catalog, max_recommended_depth=args.max_depth)
    except (OSError, TypeError, ValueError, SchemaAuditorError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(report.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
