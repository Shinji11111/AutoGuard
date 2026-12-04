# AutoGuard — Claude / Agent Instructions

Follow [AGENTS.md](AGENTS.md) for all AutoGuard trading rules and safety boundaries.

## Graphify (Mandatory Before & After Every Edit — Save Tokens)
This project maintains a persistent Graphify knowledge graph in `graphify-out/`.

- **Before reading raw source files or docs:** Query `graphify-out/graph.json` first using MCP `graphify` tools (`query_graph`, `get_node`, `get_neighbors`, `shortest_path`, `god_nodes`) or CLI (`graphify query "<topic>"`) to save tokens, then open only the exact files/lines needed. (Do not read full docs like `PROJECT_REVIEW.md` or `AI_QUALITY.md` unless the task specifically needs them.)
- **After finishing every edit (before ending your turn):** Update `PROJECT_REVIEW.md` if architecture/endpoints/rules/issues changed, then refresh `graphify-out/` (`graph.json`, `GRAPH_REPORT.md`, `graph.html`, `manifest.json`) via `/graphify . --update` (or `/graphify . --force` if files were deleted) so the next agent sees the updated graph immediately.
