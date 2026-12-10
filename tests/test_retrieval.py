from mosaic_agent.retrieval import HybridRetriever, chunk_markdown, load_corpus
from mosaic_agent.retrieval.hybrid import rrf


def test_chunks_follow_sections_and_carry_citations():
    md = "# Title\n\n## First part\nAlpha beta.\n\n## Second part\nGamma delta."
    chunks = chunk_markdown("doc", md)
    assert [c.section for c in chunks] == ["First part", "Second part"]
    assert chunks[0].citation == "doc#first-part"
    assert chunks[0].embed_text.startswith("Title > First part")


def test_long_sections_are_windowed_with_overlap():
    md = "# T\n## S\n" + " ".join(f"w{i}" for i in range(400))
    chunks = chunk_markdown("doc", md, max_words=100, overlap=20)
    assert len(chunks) > 3
    assert chunks[0].text.split()[-20:] == chunks[1].text.split()[:20]


def test_markdown_tables_become_sentences():
    chunks = [c for c in load_corpus() if c.doc_id == "water-restrictions"]
    text = " ".join(c.text for c in chunks)
    assert "Level: Level 2; Storage trigger: below 40%" in text
    assert "|" not in text


def test_rrf_rewards_agreement():
    fused = rrf([[1, 2, 3], [3, 1, 2]])
    assert max(fused, key=fused.get) == 1


def test_hybrid_search_finds_the_right_policy():
    r = HybridRetriever(load_corpus())
    top = r.search("hospital outage crew response time")[0]
    assert top.chunk.doc_id == "outage-response-policy"
    top = r.search("pensioner concession discount")[0]
    assert top.chunk.doc_id in {"tariffs-2026", "hardship-program"}
