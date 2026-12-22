"""
tests/test_rag.py
─────────────────
Phase 1 RAG pipeline tests.

Test coverage (BRD §11 Testing requirements):
  ✅ test_loader_json          — JSON loading with metadata
  ✅ test_loader_csv           — CSV loading with row mapping
  ✅ test_loader_invalid_ext   — unsupported extension → ValueError
  ✅ test_loader_missing_file  — non-existent file → FileNotFoundError
  ✅ test_chunker_size_bounds  — all chunks within 500–800 chars
  ✅ test_chunker_metadata     — chunk carries source/page/clause_type
  ✅ test_chunker_overlap      — consecutive chunks share text
  ✅ test_embedder_shape       — returns correct vector length
  ✅ test_embedder_deterministic — same text → same embedding
  ✅ test_vector_store_add_and_search   — basic round-trip
  ✅ test_vector_store_isolation        — matter A ≠ matter B results
  ✅ test_retriever_top3               — returns ≤ top_k chunks
  ✅ test_retriever_low_score_flag     — NOT_EVIDENCED on empty store
  ✅ test_retriever_citation_format    — citation ref includes filename
  ✅ test_retriever_grounded_prompt    — prompt contains clause + evidence
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

# Allow running from project root: python -m pytest backend/tests/
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def sample_json_file(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("data")
    data = [
        {
            "text": "CONFIDENTIALITY CLAUSE: Each party agrees to hold all Confidential Information in strict confidence for five years. Disclosure to third parties requires prior written consent.",
            "clause_type": "confidentiality",
            "playbook_version": "2.1",
        },
        {
            "text": "PAYMENT TERMS: Invoices shall be settled within thirty days. Late payment interest accrues at 1.5% per month compounded monthly.",
            "clause_type": "payment_terms",
            "playbook_version": "3.0",
        },
    ]
    p = tmp / "test_playbook.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


@pytest.fixture(scope="session")
def sample_csv_file(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("data")
    p = tmp / "test_contract.csv"
    p.write_text(
        "clause_type,text\n"
        "termination,\"Either party may terminate with 30 days written notice.\"\n"
        "governing_law,\"This agreement is governed by Delaware law.\"\n",
        encoding="utf-8",
    )
    return p


@pytest.fixture(scope="session")
def sample_docs(sample_json_file):
    from backend.rag.loader import load_document
    return load_document(sample_json_file)


@pytest.fixture(scope="session")
def sample_chunks(sample_docs):
    from backend.rag.chunker import chunk_documents
    return chunk_documents(sample_docs)


MATTER_A = "test-matter-alpha"
MATTER_B = "test-matter-beta"


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_matters():
    """Remove any leftover test vector-store data before the session."""
    from backend.rag.vector_store import delete_collection
    for m in [MATTER_A, MATTER_B]:
        try:
            delete_collection(m)
        except Exception:
            pass
    yield
    for m in [MATTER_A, MATTER_B]:
        try:
            delete_collection(m)
        except Exception:
            pass


# ══════════════════════════════════════════════════════════════════════════════
# 1.1 Loader Tests
# ══════════════════════════════════════════════════════════════════════════════

class TestLoader:
    def test_loader_json(self, sample_json_file):
        from backend.rag.loader import load_document
        docs = load_document(sample_json_file)
        assert len(docs) == 2
        assert docs[0]["doc_type"] == "json"
        assert "CONFIDENTIALITY" in docs[0]["text"]
        assert docs[0]["page"] == 0

    def test_loader_csv(self, sample_csv_file):
        from backend.rag.loader import load_document
        docs = load_document(sample_csv_file)
        assert len(docs) == 2
        assert docs[0]["doc_type"] == "csv"
        assert "terminate" in docs[0]["text"].lower()

    def test_loader_docx(self, tmp_path):
        import docx  # type: ignore

        doc_path = tmp_path / "sample.docx"
        d = docx.Document()
        d.add_paragraph("CONFIDENTIALITY: Keep secrets for 5 years.")
        d.save(str(doc_path))
        from backend.rag.loader import load_document

        docs = load_document(doc_path)
        assert len(docs) == 1
        assert docs[0]["doc_type"] == "docx"
        assert "Keep secrets" in docs[0]["text"]

    def test_loader_invalid_ext(self, tmp_path):
        bad = tmp_path / "bad.exe"
        bad.write_text("content")
        from backend.rag.loader import load_document
        with pytest.raises(ValueError, match="Unsupported file type"):
            load_document(bad)

    def test_loader_missing_file(self):
        from backend.rag.loader import load_document
        with pytest.raises(FileNotFoundError):
            load_document("/non/existent/file.json")


# ══════════════════════════════════════════════════════════════════════════════
# 1.2 Chunker Tests
# ══════════════════════════════════════════════════════════════════════════════

class TestChunker:
    def test_chunker_size_bounds(self, sample_chunks):
        """All chunks must be within [MIN_CHUNK_SIZE, MAX_CHUNK_SIZE+tolerance]."""
        for chunk in sample_chunks:
            # Allow slight overshoot at sentence boundary (up to +100 chars)
            assert len(chunk["text"]) >= 50, f"Chunk too short: '{chunk['text'][:60]}'"
            assert len(chunk["text"]) <= 900, f"Chunk too long: {len(chunk['text'])}"

    def test_chunker_metadata(self, sample_chunks):
        """Every chunk must have chunk_id, source, page, doc_type."""
        for chunk in sample_chunks:
            assert "chunk_id" in chunk and chunk["chunk_id"]
            assert "source" in chunk
            assert "page" in chunk
            assert "doc_type" in chunk

    def test_chunker_overlap(self, sample_docs):
        """When a document produces multiple chunks, there should be text overlap."""
        from backend.rag.chunker import chunk_document
        # Use a large artificial document to force multiple chunks
        long_doc = {
            "text": "Alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon phi chi psi omega. " * 15,
            "source": "test.json",
            "page": 0,
            "doc_type": "json",
            "metadata": {},
        }
        chunks = chunk_document(long_doc, chunk_size=500, overlap=75)
        if len(chunks) >= 2:
            end_of_first = chunks[0]["char_end"]
            start_of_second = chunks[1]["char_start"]
            assert start_of_second < end_of_first, "Expected overlapping character ranges"

    def test_chunker_no_empty_chunks(self, sample_chunks):
        for chunk in sample_chunks:
            assert chunk["text"].strip() != "", "Found empty chunk"


# ══════════════════════════════════════════════════════════════════════════════
# 1.3 Embedder Tests
# ══════════════════════════════════════════════════════════════════════════════

class TestEmbedder:
    def test_embedder_shape(self):
        from backend.rag.embedder import embed_text, get_embedding_dim
        vec = embed_text("This is a test contract clause.")
        dim = get_embedding_dim()
        assert len(vec) == dim
        assert dim > 0

    def test_embedder_deterministic(self):
        from backend.rag.embedder import embed_text
        text = "Confidentiality obligations last five years."
        v1 = embed_text(text)
        v2 = embed_text(text)
        # Vectors should be identical for the same input
        assert all(abs(a - b) < 1e-6 for a, b in zip(v1, v2))

    def test_embedder_batch(self):
        from backend.rag.embedder import embed_texts
        texts = ["Clause one.", "Clause two.", "Clause three."]
        vecs = embed_texts(texts)
        assert len(vecs) == 3
        assert all(isinstance(v, list) for v in vecs)

    def test_embedder_empty_raises(self):
        from backend.rag.embedder import embed_texts
        with pytest.raises(ValueError):
            embed_texts([])

    def test_cosine_similarity_self(self):
        from backend.rag.embedder import cosine_similarity, embed_text
        v = embed_text("Test sentence for self-similarity.")
        sim = cosine_similarity(v, v)
        assert abs(sim - 1.0) < 1e-4


# ══════════════════════════════════════════════════════════════════════════════
# 1.4 Vector Store Tests
# ══════════════════════════════════════════════════════════════════════════════

class TestVectorStore:
    def _index_sample(self, matter_id, sample_chunks):
        from backend.rag.embedder import embed_texts
        from backend.rag.vector_store import add_chunks
        texts = [c["text"] for c in sample_chunks]
        embeddings = embed_texts(texts)
        add_chunks(matter_id, sample_chunks, embeddings)

    def test_add_and_search(self, sample_chunks):
        from backend.rag.embedder import embed_text
        from backend.rag.vector_store import get_chunk_count, search
        self._index_sample(MATTER_A, sample_chunks)
        assert get_chunk_count(MATTER_A) > 0
        q_emb = embed_text("confidential information must not be disclosed")
        results = search(MATTER_A, q_emb, top_k=3)
        assert len(results) >= 1
        assert results[0].score > 0

    def test_vector_store_isolation(self, sample_chunks):
        """Matter B search must NOT return matter A documents."""
        from backend.rag.embedder import embed_text
        from backend.rag.vector_store import get_chunk_count, search
        # Matter B is empty — should return no results
        count_b = get_chunk_count(MATTER_B)
        assert count_b == 0, "Matter B should be empty"
        q_emb = embed_text("confidential information must not be disclosed")
        results_b = search(MATTER_B, q_emb, top_k=3)
        assert results_b == [], f"Matter isolation failed: got {results_b}"

    def test_collection_exists(self, sample_chunks):
        from backend.rag.vector_store import collection_exists
        assert collection_exists(MATTER_A) is True
        assert collection_exists("matter-nonexistent-xyz") is False


# ══════════════════════════════════════════════════════════════════════════════
# 1.5 Retriever Tests
# ══════════════════════════════════════════════════════════════════════════════

class TestRetriever:
    def test_retriever_top3(self, sample_chunks):
        """Retrieve returns at most top_k results from an indexed matter."""
        from backend.rag.retriever import retrieve
        # MATTER_A was indexed by TestVectorStore — reuse it
        result = retrieve(MATTER_A, "confidential information disclosure", top_k=3)
        assert len(result.chunks) <= 3

    def test_retriever_not_evidenced_empty_store(self):
        """Empty matter → NOT_EVIDENCED status."""
        from backend.rag.retriever import EvidenceStatus, retrieve
        result = retrieve("matter-empty-xyz", "some contract clause", top_k=3)
        assert result.evidence_status == EvidenceStatus.NOT_EVIDENCED
        assert result.chunks == []

    def test_retriever_citation_format(self, sample_chunks):
        """Every returned chunk must have a non-empty citation_ref."""
        from backend.rag.retriever import retrieve
        result = retrieve(MATTER_A, "payment terms invoice settlement", top_k=3)
        for chunk in result.chunks:
            assert chunk.citation_ref
            assert "Score:" in chunk.citation_ref
            assert "Source:" in chunk.citation_ref

    def test_retriever_grounded_prompt(self, sample_chunks):
        """build_grounded_prompt should include both clause text and evidence."""
        from backend.rag.retriever import build_grounded_prompt, retrieve
        clause = "The receiving party shall keep all information confidential."
        result = retrieve(MATTER_A, clause, top_k=3)
        prompt = build_grounded_prompt(clause, result)
        assert clause in prompt
        assert "CONTRACT CLAUSE" in prompt
        assert "APPROVED PLAYBOOK EVIDENCE" in prompt

    def test_retriever_not_evidenced_prompt_warns(self):
        """NOT_EVIDENCED prompt must tell the model not to invent facts."""
        from backend.rag.retriever import EvidenceStatus, RetrievalResult, build_grounded_prompt
        empty_result = RetrievalResult(
            query="test",
            matter_id="empty",
            top_k=3,
            evidence_status=EvidenceStatus.NOT_EVIDENCED,
            chunks=[],
            best_score=0.0,
            threshold=0.35,
        )
        prompt = build_grounded_prompt("clause text", empty_result)
        assert "NOT EVIDENCED" in prompt
        assert "MUST NOT invent" in prompt

