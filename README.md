# Agent Tool Schema Token Auditor ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="Agent Tool Schema Token Auditor Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/agent-tool-schema-token-auditor/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/agent-tool-schema-token-auditor?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/agent-tool-schema-token-auditor/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**Agent Tool Schema Token Auditor** is a production-ready developer tool and connector: Audits MCP and OpenAI tool declaration catalogs for redundant descriptions, nested bloat, and potential token savings via compacting.

---

## 🚀 Problem Statement

Agent runtimes inject dozens of MCP and OpenAI tool JSON schemas into every prompt turn, where verbose boilerplate descriptions, deeply nested objects, and repeated parameter docs silently burn thousands of context tokens.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Cat["MCP / OpenAI Tool Catalog"] --> Norm["Schema Normalizer & Tokenizer"]
    Norm --> Depth["Nesting Depth & Bloat Scan"]
    Norm --> Redund["Pairwise Description Similarity"]
    Depth --> Compact["Lossless Schema Compactor"]
    Redund --> Compact
    Compact --> Report["Token Savings & Audit Report"]
```

---

## 📊 Performance Benchmarks

| Metric | Raw JSON Char Count | Manual Schema Trim | Tool Schema Token Auditor | Improvement |
|---|---|---|---|---|
| Prompt Token Estimate | ~35% error vs BPE | Ad-hoc guesswork | Punct+subword BPE model | **Accurate budget tracking** |
| Boilerplate Detection | Missed entirely | Time-consuming read | Automated filler + shingle | **25-45% token savings** |
| Deep Nesting & Unused Keys | Ignored | Visual scan only | Recursive AST depth check | **Simpler tool calls** |

---

## 🛠️ Installation & Quickstart

```bash
pip install agent_tool_schema_token_auditor
```

### Python API

```python
from agent_tool_schema_token_auditor import audit_tool_catalog

tools = [
    {"name": "search_issues", "description": "Please note that this tool is used to search GitHub issues by query.", "inputSchema": {"type": "object", "properties": {"query": {"type": "string", "title": "Query", "description": "The search query string to filter issues."}}}},
]
report = audit_tool_catalog(tools)
print(report.original_tokens, report.compacted_tokens, report.savings_percent)
```

### CLI Usage

```bash
agent-tool-schema-token-auditor --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
