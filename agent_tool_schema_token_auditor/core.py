"""Core MCP/OpenAI tool schema analyzer, token estimator, and schema compactor."""
import copy
import json
import math
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


FILLER_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(r"\bplease note that\b[:,\s]*", re.I),
    re.compile(r"\bthis (?:tool|function|parameter|field) is used to\b\s*", re.I),
    re.compile(r"\buse this tool when you need to\b\s*", re.I),
    re.compile(r"\bmake sure to always\b\s*", re.I),
    re.compile(r"\bfor example[,:\s]+[^.;]+[.;]?", re.I),
)

TOKEN_CHUNK_RE = re.compile(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]")


class SchemaAuditorError(ValueError):
    """Raised when a tool declaration catalog is empty or malformed."""


@dataclass(frozen=True)
class SchemaAuditFinding:
    """Single token-bloat or redundancy finding on a tool declaration."""

    tool_name: str
    code: str
    severity: str
    path: str
    estimated_waste_tokens: int
    message: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "tool_name": self.tool_name,
            "code": self.code,
            "severity": self.severity,
            "path": self.path,
            "estimated_waste_tokens": self.estimated_waste_tokens,
            "message": self.message,
        }


@dataclass(frozen=True)
class ToolTokenBreakdown:
    """Token consumption and nesting metrics for a single tool."""

    tool_name: str
    format_type: str
    original_tokens: int
    compacted_tokens: int
    savings_tokens: int
    max_depth: int
    property_count: int

    def to_dict(self) -> Dict[str, object]:
        return {
            "tool_name": self.tool_name,
            "format_type": self.format_type,
            "original_tokens": self.original_tokens,
            "compacted_tokens": self.compacted_tokens,
            "savings_tokens": self.savings_tokens,
            "max_depth": self.max_depth,
            "property_count": self.property_count,
        }


@dataclass(frozen=True)
class SchemaAuditReport:
    """Catalog-wide token audit, findings, and compacted tool definitions."""

    tool_count: int
    original_tokens: int
    compacted_tokens: int
    savings_tokens: int
    savings_percent: float
    findings: Tuple[SchemaAuditFinding, ...]
    tools: Tuple[ToolTokenBreakdown, ...]
    compacted_catalog: Tuple[Dict[str, Any], ...]

    def to_dict(self) -> Dict[str, object]:
        return {
            "tool_count": self.tool_count,
            "original_tokens": self.original_tokens,
            "compacted_tokens": self.compacted_tokens,
            "savings_tokens": self.savings_tokens,
            "savings_percent": self.savings_percent,
            "finding_count": len(self.findings),
            "findings": [f.to_dict() for f in self.findings],
            "tools": [t.to_dict() for t in self.tools],
            "compacted_catalog": list(self.compacted_catalog),
        }


def estimate_tokens(obj: Any) -> int:
    """Deterministic subword-like token count heuristic for JSON schemas and text."""
    text = obj if isinstance(obj, str) else json.dumps(obj, separators=(",", ":"), sort_keys=True)
    if not text:
        return 0
    tokens = 0
    for chunk in TOKEN_CHUNK_RE.findall(text):
        if chunk.isalnum() or "_" in chunk:
            tokens += max(1, math.ceil(len(chunk) / 4.2))
        else:
            tokens += 1
    return tokens


def _unwrap_tool(entry: Dict[str, Any]) -> Tuple[str, str, Dict[str, Any], str]:
    """Return (tool_name, description, schema_dict, format_type)."""
    if not isinstance(entry, dict):
        raise SchemaAuditorError("Each tool catalog item must be a JSON object")
    if entry.get("type") == "function" and isinstance(entry.get("function"), dict):
        fn = entry["function"]
        name = str(fn.get("name", "")).strip()
        desc = str(fn.get("description", ""))
        schema = fn.get("parameters", {})
        fmt = "openai"
    elif "inputSchema" in entry or "name" in entry:
        name = str(entry.get("name", "")).strip()
        desc = str(entry.get("description", ""))
        schema = entry.get("inputSchema", entry.get("parameters", {}))
        fmt = "mcp" if "inputSchema" in entry else "generic"
    else:
        raise SchemaAuditorError("Unrecognized tool schema format")

    if not name:
        raise SchemaAuditorError("Tool declaration missing non-empty 'name'")
    if not isinstance(schema, dict):
        raise SchemaAuditorError(f"Tool '{name}' schema must be a JSON object")
    return name, desc, schema, fmt


def _measure_depth_and_props(node: Any, depth: int = 0) -> Tuple[int, int]:
    if not isinstance(node, dict):
        return depth, 0
    max_d = depth
    prop_count = 0
    props = node.get("properties")
    if isinstance(props, dict):
        prop_count += len(props)
        for v in props.values():
            cd, cp = _measure_depth_and_props(v, depth + 1)
            max_d = max(max_d, cd)
            prop_count += cp
    for key in ("items", "additionalProperties"):
        if isinstance(node.get(key), dict):
            cd, cp = _measure_depth_and_props(node[key], depth + 1)
            max_d = max(max_d, cd)
            prop_count += cp
    for comb in ("anyOf", "oneOf", "allOf"):
        if isinstance(node.get(comb), list):
            for item in node[comb]:
                cd, cp = _measure_depth_and_props(item, depth + 1)
                max_d = max(max_d, cd)
                prop_count += cp
    return max_d, prop_count


def _strip_filler_prose(text: str) -> str:
    cleaned = text
    for pat in FILLER_PATTERNS:
        cleaned = pat.sub("", cleaned)
    cleaned = " ".join(cleaned.split()).strip()
    if cleaned and cleaned[-1] not in ".!?":
        cleaned += "."
    return cleaned


def _compact_schema_node(node: Any, max_desc_chars: int = 120) -> Any:
    if isinstance(node, list):
        return [_compact_schema_node(x, max_desc_chars) for x in node]
    if not isinstance(node, dict):
        return node
    out: Dict[str, Any] = {}
    for k, v in node.items():
        if k in ("title", "$schema", "examples"):
            continue
        if k == "additionalProperties" and v is True:
            continue
        if k == "description" and isinstance(v, str):
            c = _strip_filler_prose(v)
            if len(c) > max_desc_chars:
                c = c[: max_desc_chars - 3].rstrip() + "..."
            if c:
                out[k] = c
            continue
        out[k] = _compact_schema_node(v, max_desc_chars)
    return out


def compact_tool_schema(entry: Dict[str, Any], max_desc_chars: int = 140) -> Dict[str, Any]:
    """Return a compacted copy of an OpenAI or MCP tool declaration."""
    name, desc, schema, fmt = _unwrap_tool(entry)
    cloned = copy.deepcopy(entry)
    comp_desc = _strip_filler_prose(desc)
    if len(comp_desc) > max_desc_chars:
        comp_desc = comp_desc[: max_desc_chars - 3].rstrip() + "..."
    comp_schema = _compact_schema_node(schema, max_desc_chars=max_desc_chars)

    if fmt == "openai":
        cloned["function"]["description"] = comp_desc
        cloned["function"]["parameters"] = comp_schema
    elif fmt == "mcp":
        cloned["description"] = comp_desc
        cloned["inputSchema"] = comp_schema
    else:
        cloned["description"] = comp_desc
        if "parameters" in cloned:
            cloned["parameters"] = comp_schema
    return cloned


def _word_shingles(text: str) -> Set[str]:
    words = re.findall(r"[a-z0-9_]{3,}", text.lower())
    if len(words) < 2:
        return set(words)
    return {f"{words[i]}_{words[i+1]}" for i in range(len(words) - 1)}


def _scan_node_findings(
    tool_name: str,
    node: Any,
    path: str,
    findings: List[SchemaAuditFinding],
) -> None:
    if not isinstance(node, dict):
        return
    desc = node.get("description")
    if isinstance(desc, str):
        for pat in FILLER_PATTERNS:
            if pat.search(desc):
                trimmed = _strip_filler_prose(desc)
                waste = max(1, estimate_tokens(desc) - estimate_tokens(trimmed))
                findings.append(
                    SchemaAuditFinding(
                        tool_name=tool_name,
                        code="VERBOSE_FILLER_PHRASE",
                        severity="low",
                        path=path,
                        estimated_waste_tokens=waste,
                        message="Description contains removable boilerplate phrasing",
                    )
                )
                break
        if len(desc) > 220:
            findings.append(
                SchemaAuditFinding(
                    tool_name=tool_name,
                    code="LONG_DESCRIPTION",
                    severity="medium",
                    path=path,
                    estimated_waste_tokens=max(5, estimate_tokens(desc) // 3),
                    message=f"Description length ({len(desc)} chars) inflates system prompt",
                )
            )
    if "title" in node or "examples" in node or "$schema" in node:
        findings.append(
            SchemaAuditFinding(
                tool_name=tool_name,
                code="REDUNDANT_JSON_METADATA",
                severity="low",
                path=path,
                estimated_waste_tokens=4,
                message="Non-functional JSON Schema metadata (title/examples/$schema) present",
            )
        )
    props = node.get("properties")
    if isinstance(props, dict):
        for k, v in props.items():
            _scan_node_findings(tool_name, v, f"{path}.properties.{k}", findings)
    if isinstance(node.get("items"), dict):
        _scan_node_findings(tool_name, node["items"], f"{path}.items", findings)


def audit_tool_catalog(
    catalog: Sequence[Dict[str, Any]],
    max_recommended_depth: int = 3,
    duplicate_similarity_threshold: float = 0.65,
) -> SchemaAuditReport:
    """Audit a catalog of MCP or OpenAI tool schemas for token bloat and redundancy."""
    if not catalog:
        raise SchemaAuditorError("Tool catalog must contain at least one tool declaration")

    findings: List[SchemaAuditFinding] = []
    breakdowns: List[ToolTokenBreakdown] = []
    compacted_list: List[Dict[str, Any]] = []
    desc_shingles: List[Tuple[str, Set[str]]] = []

    orig_total = 0
    comp_total = 0

    for entry in catalog:
        name, desc, schema, fmt = _unwrap_tool(entry)
        orig_tok = estimate_tokens(entry)
        comp_entry = compact_tool_schema(entry)
        comp_tok = estimate_tokens(comp_entry)
        depth, prop_cnt = _measure_depth_and_props(schema)

        if depth > max_recommended_depth:
            findings.append(
                SchemaAuditFinding(
                    tool_name=name,
                    code="DEEP_SCHEMA_NESTING",
                    severity="high",
                    path="schema",
                    estimated_waste_tokens=max(8, (depth - max_recommended_depth) * 10),
                    message=f"Schema nesting depth {depth} exceeds recommended {max_recommended_depth}",
                )
            )

        _scan_node_findings(name, {"description": desc, **schema}, "root", findings)
        desc_shingles.append((name, _word_shingles(desc)))

        orig_total += orig_tok
        comp_total += comp_tok
        compacted_list.append(comp_entry)
        breakdowns.append(
            ToolTokenBreakdown(
                tool_name=name,
                format_type=fmt,
                original_tokens=orig_tok,
                compacted_tokens=comp_tok,
                savings_tokens=max(0, orig_tok - comp_tok),
                max_depth=depth,
                property_count=prop_cnt,
            )
        )

    for i in range(len(desc_shingles)):
        name_a, sh_a = desc_shingles[i]
        if not sh_a:
            continue
        for j in range(i + 1, len(desc_shingles)):
            name_b, sh_b = desc_shingles[j]
            if not sh_b:
                continue
            sim = len(sh_a & sh_b) / len(sh_a | sh_b)
            if sim >= duplicate_similarity_threshold:
                findings.append(
                    SchemaAuditFinding(
                        tool_name=f"{name_a}<->{name_b}",
                        code="NEAR_DUPLICATE_TOOL_DESCRIPTION",
                        severity="medium",
                        path="description",
                        estimated_waste_tokens=15,
                        message=f"Tool descriptions overlap heavily (Jaccard={sim:.2f}), risking tool selection confusion",
                    )
                )

    savings = max(0, orig_total - comp_total)
    pct = round((savings / orig_total) * 100.0, 2) if orig_total > 0 else 0.0
    return SchemaAuditReport(
        tool_count=len(catalog),
        original_tokens=orig_total,
        compacted_tokens=comp_total,
        savings_tokens=savings,
        savings_percent=pct,
        findings=tuple(findings),
        tools=tuple(breakdowns),
        compacted_catalog=tuple(compacted_list),
    )
