# ADR 0002: Chunking, hybrid search and citations

**Status:** accepted

## Decision

- **Chunking:** split on markdown headings first, sliding window (180 words,
  30 overlap) only for long sections. Tables are flattened to "column: value"
  sentences so they survive chunking. The heading path is prepended to the
  embedded text.
- **Search:** hybrid (dense + keyword) with reciprocal rank fusion. Policy
  questions are full of exact tokens (`P1`, `Level 2`, `$40`, `SR-`) that pure
  embeddings handle poorly. Vector Search `query_type="HYBRID"` does the same fusion.
- **Re-ranking:** a second pass over the top candidates, scoring query-term
  coverage in body and heading. On Databricks, the Vector Search reranker or
  a cross-encoder endpoint replaces it behind the same interface.
- **Grounding:** every fact carries `[source: doc#section]`. The output guard
  removes citations that were not in the retrieved set, and the agent abstains
  when nothing relevant was retrieved.
- **Embeddings:** managed embeddings on the Delta Sync index
  (`databricks-gte-large-en`), so re-indexing is a table write and a sync.

## Consequences

Section-level chunks make citations human-readable and stable across
re-indexing. Very long sections lose some context at window edges; the overlap
limits that.
