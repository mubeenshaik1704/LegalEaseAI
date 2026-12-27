"""
Phase 5 RAG Indexing & Cited Q&A Service.

Uses strictly prescribed technologies:
- sentence-transformers/all-MiniLM-L6-v2 for embeddings
- FAISS (faiss-cpu, IndexFlatIP on L2-normalized vectors) for local vector search
- Groq Cloud API for grounded answers with chunk references
- Langfuse v5 for metadata-only tracing (never logs raw document text or questions)
"""

import json
import os
from functools import lru_cache
from pathlib import Path
from groq import Groq, GroqError

from app.services.document_service import UPLOAD_DIR
from app.services.langfuse_service import get_langfuse_client
from app.services.summarization_service import (
    AIConfigError,
    AIServiceError,
    get_groq_client,
    get_groq_model,
)

EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
INDEX_DIR = (UPLOAD_DIR / "indexes").resolve()
DEFAULT_CHUNK_SIZE = 800
DEFAULT_CHUNK_OVERLAP = 150
DEFAULT_TOP_K = 4
MAX_RAG_OUTPUT_TOKENS = 1024
MAX_HISTORY_TURNS = 4

RAG_SYSTEM_PROMPT = """You are LegalEase AI, an intelligent legal information assistant answering questions strictly from the provided excerpts of the user's uploaded legal document.

STRICT SAFETY AND ACCURACY RULES:
- Provide legal information and plain-English explanations ONLY — never professional legal advice.
- Answer ONLY using the provided document chunks. If the answer is not stated in the excerpts, clearly reply: "The uploaded document excerpts do not contain enough information to answer this question."
- Do NOT invent acts, sections, clauses, dates, amounts, court decisions, or references.
- Cite every factual claim using the matching chunk reference, e.g. [Chunk 1], [Chunk 2].
- Clearly separate document-derived facts from any brief general explanation of legal wording.
- Do NOT declare legal validity or guarantee legal outcomes.
- End your answer with: "Legal information, not legal advice."
"""


class IndexNotFoundError(FileNotFoundError):
    """Raised when a user tries to query a document before indexing it."""


def _validate_safe_doc_id(document_id: str) -> str:
    """Allow only alphanumeric hex IDs inside INDEX_DIR to prevent path traversal."""
    cleaned = document_id.strip()
    if not cleaned or not cleaned.isalnum():
        raise ValueError("Invalid document ID for index path.")
    return cleaned


def _get_index_paths(document_id: str) -> tuple[Path, Path]:
    safe_id = _validate_safe_doc_id(document_id)
    index_path = (INDEX_DIR / f"{safe_id}.faiss").resolve()
    chunks_path = (INDEX_DIR / f"{safe_id}.chunks.json").resolve()
    if INDEX_DIR not in index_path.parents or INDEX_DIR not in chunks_path.parents:
        raise ValueError("Invalid index destination path.")
    return index_path, chunks_path


def chunk_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[dict[str, object]]:
    """
    Split plain text into overlapping chunks with exact character offsets.
    Prefers breaking at paragraph, line, sentence, or space boundaries.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return []

    if overlap >= chunk_size:
        raise ValueError("chunk overlap must be smaller than chunk_size.")

    chunks: list[dict[str, object]] = []
    start = 0
    total_len = len(cleaned)
    chunk_id = 1

    while start < total_len:
        end = min(start + chunk_size, total_len)

        if end < total_len:
            # Look backward for a natural boundary inside the last 250 characters.
            window_start = max(start + int(chunk_size * 0.5), end - 250)
            window = cleaned[window_start:end]
            for sep in ("\n\n", "\n", ". ", " "):
                pos = window.rfind(sep)
                if pos != -1:
                    end = window_start + pos + len(sep)
                    break

        snippet = cleaned[start:end].strip()
        if snippet:
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "start_char": start,
                    "end_char": end,
                    "text": snippet,
                }
            )
            chunk_id += 1

        if end >= total_len:
            break

        next_start = max(end - overlap, start + 1)
        start = next_start

    return chunks


@lru_cache(maxsize=1)
def get_embedding_model():
    """
    Lazily load and cache sentence-transformers/all-MiniLM-L6-v2.
    Importing inside the function keeps startup and offline tests instant.
    """
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL_NAME)


def encode_texts(texts: list[str]):
    """Encode texts into L2-normalized float32 embeddings for FAISS cosine search."""
    import faiss
    import numpy as np

    model = get_embedding_model()
    vectors = model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
    vectors = np.asarray(vectors, dtype=np.float32)
    if vectors.ndim == 1:
        vectors = vectors.reshape(1, -1)
    faiss.normalize_L2(vectors)
    return vectors


def build_faiss_index(
    document_id: str,
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
    owner_id: str | None = None,
) -> dict[str, object]:
    """
    Chunk document text, compute normalized embeddings, and persist a local
    FAISS IndexFlatIP index plus chunk metadata JSON under backend/uploads/indexes/.
    Stamps document_id and owner_id onto every chunk record for defense-in-depth isolation.
    """
    import faiss

    chunks = chunk_text(text, chunk_size=chunk_size, overlap=overlap)
    if not chunks:
        raise ValueError("Document contains no readable text to index.")

    for item in chunks:
        item["document_id"] = str(document_id)
        if owner_id is not None:
            item["owner_id"] = str(owner_id)

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    index_path, chunks_path = _get_index_paths(document_id)

    chunk_texts = [str(item["text"]) for item in chunks]
    embeddings = encode_texts(chunk_texts)
    embedding_dim = int(embeddings.shape[1])

    index = faiss.IndexFlatIP(embedding_dim)
    index.add(embeddings)

    faiss.write_index(index, str(index_path))
    chunks_path.write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {
        "chunk_count": len(chunks),
        "embedding_model": EMBEDDING_MODEL_NAME,
        "embedding_dim": embedding_dim,
    }


def search_chunks(
    document_id: str,
    question: str,
    top_k: int = DEFAULT_TOP_K,
    owner_id: str | None = None,
) -> list[dict[str, object]]:
    """
    Retrieve the top-k most relevant document chunks from the local FAISS index.
    When owner_id is provided, enforces defense-in-depth ownership verification on
    every retrieved chunk (refusing mismatched document_id or owner_id).
    """
    index_path, chunks_path = _get_index_paths(document_id)
    if not index_path.is_file() or not chunks_path.is_file():
        raise IndexNotFoundError(
            "This document has not been indexed yet. Please click Build Search Index first."
        )

    import faiss

    index = faiss.read_index(str(index_path))
    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    if not chunks or index.ntotal == 0:
        return []

    k = min(max(1, top_k), len(chunks))
    query_vec = encode_texts([question.strip()])
    scores, indices = index.search(query_vec, k)

    results: list[dict[str, object]] = []
    for score, idx in zip(scores[0], indices[0]):
        if idx < 0 or idx >= len(chunks):
            continue
        chunk = chunks[int(idx)]
        chunk_doc_id = chunk.get("document_id")
        if chunk_doc_id is not None and str(chunk_doc_id) != str(document_id):
            continue
        if owner_id is not None:
            chunk_owner = chunk.get("owner_id")
            if str(chunk_owner or "") != str(owner_id):
                continue
        results.append(
            {
                "chunk_id": int(chunk["chunk_id"]),
                "score": round(float(score), 4),
                "start_char": int(chunk["start_char"]),
                "end_char": int(chunk["end_char"]),
                "text": str(chunk["text"]),
            }
        )
    return results


def remove_document_index(document_id: str) -> bool:
    """Safely delete a document's local FAISS index and chunk JSON files."""
    try:
        index_path, chunks_path = _get_index_paths(document_id)
    except ValueError:
        return False

    removed = False
    for path in (index_path, chunks_path):
        if path.is_file():
            path.unlink()
            removed = True
    return removed


def _build_rag_messages(
    *,
    filename: str,
    question: str,
    retrieved_chunks: list[dict[str, object]],
    qa_history: list[dict[str, object]] | None = None,
) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = [{"role": "system", "content": RAG_SYSTEM_PROMPT}]

    # Include recent turns so follow-up questions keep context safely.
    for entry in (qa_history or [])[-MAX_HISTORY_TURNS:]:
        prev_q = str(entry.get("question") or "").strip()
        prev_a = str(entry.get("answer") or "").strip()
        if prev_q and prev_a:
            messages.append({"role": "user", "content": prev_q})
            messages.append({"role": "assistant", "content": prev_a})

    context_blocks = [
        f"[Chunk {c['chunk_id']} | chars {c['start_char']}-{c['end_char']}]\n{c['text']}"
        for c in retrieved_chunks
    ]
    joined_context = "\n\n---\n\n".join(context_blocks)

    user_prompt = (
        f"Filename: {filename}\n\n"
        f"Retrieved Document Excerpts:\n{joined_context}\n\n"
        f"Question: {question}\n\n"
        "Answer using only the excerpts above and cite relevant [Chunk N] references."
    )
    messages.append({"role": "user", "content": user_prompt})
    return messages


def answer_question_with_rag(
    *,
    document_id: str,
    filename: str,
    question: str,
    qa_history: list[dict[str, object]] | None = None,
    top_k: int = DEFAULT_TOP_K,
    owner_id: str | None = None,
) -> dict[str, object]:
    """
    Retrieve relevant chunks from FAISS, generate a cited answer via Groq Cloud API,
    and record metadata-only tracing in Langfuse (never logs raw document text or Q&A).
    """
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise AIConfigError("GROQ_API_KEY is not configured in backend/.env.")

    retrieved_chunks = search_chunks(document_id, question, top_k=top_k, owner_id=owner_id)
    if not retrieved_chunks:
        raise AIServiceError("No searchable text chunks were found for this document.")

    model = get_groq_model()
    messages = _build_rag_messages(
        filename=filename,
        question=question,
        retrieved_chunks=retrieved_chunks,
        qa_history=qa_history,
    )

    client = get_groq_client(api_key, Groq)
    langfuse_client = None
    trace_id: str | None = None
    traced = False

    try:
        langfuse_client = get_langfuse_client()
    except Exception:
        langfuse_client = None

    def _call_groq():
        return client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=MAX_RAG_OUTPUT_TOKENS,
            temperature=0.1,
        )

    try:
        if langfuse_client is not None:
            try:
                with langfuse_client.start_as_current_observation(
                    name="legalease-rag-qa",
                    as_type="generation",
                    model=model,
                    model_parameters={
                        "temperature": 0.1,
                        "max_tokens": MAX_RAG_OUTPUT_TOKENS,
                        "top_k": top_k,
                    },
                    # Privacy-safe metadata only (no private chunks, questions, or answers).
                    input={
                        "document_id": document_id,
                        "filename": filename,
                        "question_characters": len(question),
                        "retrieved_chunk_ids": [c["chunk_id"] for c in retrieved_chunks],
                        "history_turns_used": min(len(qa_history or []), MAX_HISTORY_TURNS),
                    },
                    metadata={
                        "feature": "phase5_rag_qa",
                        "document_id": document_id,
                        "embedding_model": EMBEDDING_MODEL_NAME,
                        "privacy_mode": "metadata_only",
                    },
                ) as generation:
                    response = _call_groq()
                    answer_text = (response.choices[0].message.content or "").strip()
                    usage = getattr(response, "usage", None)
                    usage_details = {}
                    if usage is not None:
                        prompt_tokens = getattr(usage, "prompt_tokens", None)
                        completion_tokens = getattr(usage, "completion_tokens", None)
                        total_tokens = getattr(usage, "total_tokens", None)
                        if isinstance(prompt_tokens, int):
                            usage_details["input"] = prompt_tokens
                        if isinstance(completion_tokens, int):
                            usage_details["output"] = completion_tokens
                        if isinstance(total_tokens, int):
                            usage_details["total"] = total_tokens

                    generation.update(
                        output={"answer_characters": len(answer_text)},
                        usage_details=usage_details or None,
                    )
                    trace_id = langfuse_client.get_current_trace_id()
                    traced = True
                langfuse_client.flush()
            except GroqError:
                raise
            except Exception:
                response = _call_groq()
                answer_text = (response.choices[0].message.content or "").strip()
                traced = False
        else:
            response = _call_groq()
            answer_text = (response.choices[0].message.content or "").strip()
    except GroqError as exc:
        raise AIServiceError(
            "Groq Cloud API could not answer the question right now. "
            "Please check GROQ_API_KEY, GROQ_MODEL, and your network connection."
        ) from exc

    if not answer_text:
        raise AIServiceError("The AI model returned an empty answer. Please try again.")

    return {
        "answer": answer_text,
        "citations": retrieved_chunks,
        "model": model,
        "traced": traced,
        "trace_id": trace_id,
    }
