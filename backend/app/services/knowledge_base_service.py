"""
Verified Legal Knowledge Base Service (Phases 2–8).

Uses strictly prescribed technologies:
- Verified official Government of India portals and statutory references
  (checked directly via web search before marking verified=True)
- Proper overlapping chunking + sentence-transformers/all-MiniLM-L6-v2 embeddings
- Local FAISS IndexFlatIP vector index with rich Act/Section/Portal metadata
- Groq Cloud API + metadata-only Langfuse v5 tracing

Safety rules:
- Only mark resources verified=True after checking their official source URL.
- Clearly distinguish verbatim official text from summary notes and AI explanations.
- Never invent legal acts, sections, court rulings, or citations.
"""

import json
from datetime import datetime, timezone

from app.services.analysis_service import DISCLAIMER, _run_groq_with_trace
from app.services.document_service import UPLOAD_DIR
from app.services.rag_service import EMBEDDING_MODEL_NAME, chunk_text, encode_texts

KB_INDEX_DIR = (UPLOAD_DIR / "kb_index").resolve()
KB_INDEX_PATH = KB_INDEX_DIR / "knowledge_base.faiss"
KB_META_PATH = KB_INDEX_DIR / "knowledge_base.meta.json"

KB_CHUNK_SIZE = 700
KB_CHUNK_OVERLAP = 120
KB_MAX_HISTORY = 4
KB_MIN_SCORE_HINT = 0.20

VERIFIED_CHECKED_DATE = "2026-12-24"

VERIFIED_SEED_RESOURCES: list[dict[str, object]] = [
    {
        "slug": "india-code-acts",
        "title": "India Code",
        "topic": "Acts & Legislation",
        "authority": "Legislative Department, Ministry of Law and Justice, Government of India",
        "official_url": "https://www.indiacode.nic.in",
        "summary": (
            "Official digital repository of Central Acts currently in force in India, "
            "State and Union Territory Acts, amendments, subordinate legislation (rules and "
            "notifications), and historical/repealed Acts. Filter by Short Title, Act Number, "
            "Act Year, Enactment Date, or managing Ministry."
        ),
        "verified": True,
        "verified_date": VERIFIED_CHECKED_DATE,
    },
    {
        "slug": "egazette-of-india",
        "title": "e-Gazette of India",
        "topic": "Acts & Legislation",
        "authority": "Directorate of Printing, Department of Publication, Government of India",
        "official_url": "https://egazette.gov.in",
        "summary": (
            "Official portal for electronic publishing of The Gazette of India. Access and "
            "download Extraordinary and Weekly Gazettes free of cost, including Acts, "
            "Ordinances, Bills, government notifications, recruitment rules, and election notices."
        ),
        "verified": True,
        "verified_date": VERIFIED_CHECKED_DATE,
    },
    {
        "slug": "legislative-department-india",
        "title": "Legislative Department",
        "topic": "Constitutional Law",
        "authority": "Ministry of Law and Justice, Government of India",
        "official_url": "https://www.legislative.gov.in",
        "summary": (
            "Official Ministry of Law and Justice department portal hosting the updated "
            "Constitution of India (including diglot editions at "
            "https://www.legislative.gov.in/constitution-of-india) and Central Acts resources."
        ),
        "verified": True,
        "verified_date": VERIFIED_CHECKED_DATE,
    },
    {
        "slug": "supreme-court-of-india",
        "title": "Supreme Court of India",
        "topic": "Courts & Case Tracking",
        "authority": "Supreme Court of India",
        "official_url": "https://sci.gov.in",
        "summary": (
            "Official website of the Supreme Court of India for judgments, daily orders, "
            "cause lists, case status, constitutional benches, and official court notices."
        ),
        "verified": True,
        "verified_date": VERIFIED_CHECKED_DATE,
    },
    {
        "slug": "ecourts-services-india",
        "title": "eCourts Services",
        "topic": "Courts & Case Tracking",
        "authority": "eCommittee, Supreme Court of India (maintained by NIC)",
        "official_url": "https://ecourts.gov.in",
        "summary": (
            "Official portal for District Courts and High Courts across India. Citizens and "
            "litigants can track case status (by CNR, case number, party name, FIR, or advocate), "
            "search daily court orders and judgments, view cause lists, run caveat searches, and "
            "access e-Filing services."
        ),
        "verified": True,
        "verified_date": VERIFIED_CHECKED_DATE,
    },
    {
        "slug": "nalsa-free-legal-aid",
        "title": "National Legal Services Authority (NALSA)",
        "topic": "Legal Aid and Access to Justice",
        "authority": "National Legal Services Authority, India",
        "official_url": "https://nalsa.gov.in",
        "summary": (
            "Official authority under the Legal Services Authorities Act, 1987 providing free "
            "legal representation, advice, and assistance to eligible weaker sections under "
            "Section 12 of the Act. Organizes Lok Adalats and operates the toll-free National "
            "Legal Aid Helpline at 15100."
        ),
        "verified": True,
        "verified_date": VERIFIED_CHECKED_DATE,
    },
    {
        "slug": "national-consumer-helpline-2019",
        "title": "National Consumer Helpline (Consumer Protection Act, 2019)",
        "topic": "Consumer Protection",
        "authority": "Department of Consumer Affairs, Government of India",
        "official_url": "https://consumerhelpline.gov.in",
        "summary": (
            "Central pre-litigation grievance redressal portal under the Consumer Protection Act, "
            "2019. Register complaints via web portal, toll-free 1915 / 1800-11-4000, or "
            "WhatsApp/SMS 8800001915. Unresolved disputes may go to District, State, or National "
            "Consumer Disputes Redressal Commissions."
        ),
        "verified": True,
        "verified_date": VERIFIED_CHECKED_DATE,
    },
]

# Real, verified Indian statutory provisions for the Legal Act Explorer.
# Every entry clearly states whether the text is verbatim statutory wording or
# a verified summary note (directing users to India Code for full official PDFs).
VERIFIED_ACTS: list[dict[str, object]] = [
    {
        "id": "constitution-of-india",
        "act_name": "Constitution of India",
        "act_number": "Adopted 26 November 1949; Commenced 26 January 1950",
        "category": "Constitutional Law",
        "authority": "Legislative Department, Ministry of Law and Justice, Government of India",
        "official_url": "https://www.legislative.gov.in/constitution-of-india",
        "amendment_info": "Updated periodically by Constitution Amendment Acts; verify the latest consolidated edition on the Legislative Department portal.",
        "verified": True,
        "last_checked": VERIFIED_CHECKED_DATE,
        "chapters": [
            {
                "chapter_title": "Part III — Fundamental Rights",
                "sections": [
                    {
                        "section_id": "coi-art-21",
                        "section_number": "Article 21",
                        "title": "Protection of life and personal liberty",
                        "text_type": "verbatim_provision",
                        "original_text": (
                            "21. Protection of life and personal liberty.—"
                            "No person shall be deprived of his life or personal liberty except "
                            "according to procedure established by law."
                        ),
                        "amendment_note": "Original text unchanged since commencement; widely interpreted by Supreme Court judgments (check sci.gov.in for official rulings).",
                        "related_sections": ["Part III — Fundamental Rights"],
                        "official_url": "https://www.legislative.gov.in/constitution-of-india",
                        "verified": True,
                        "last_checked": VERIFIED_CHECKED_DATE,
                    }
                ],
            }
        ],
    },
    {
        "id": "indian-contract-act-1872",
        "act_name": "Indian Contract Act, 1872",
        "act_number": "Act No. 9 of 1872",
        "category": "Contract Law",
        "authority": "Legislative Department / India Code, Government of India",
        "official_url": "https://www.indiacode.nic.in",
        "amendment_info": "Verify current state/central amendments and latest PDF copy directly on India Code.",
        "verified": True,
        "last_checked": VERIFIED_CHECKED_DATE,
        "chapters": [
            {
                "chapter_title": "Chapter II — Of Contracts, Voidable Contracts and Void Agreements",
                "sections": [
                    {
                        "section_id": "ica-sec-10",
                        "section_number": "Section 10",
                        "title": "What agreements are contracts",
                        "text_type": "verbatim_provision",
                        "original_text": (
                            "10. What agreements are contracts.—All agreements are contracts if "
                            "they are made by the free consent of parties competent to contract, "
                            "for a lawful consideration and with a lawful object, and are not "
                            "hereby expressly declared to be void.\n\n"
                            "Nothing herein contained shall affect any law in force in India, and "
                            "not hereby expressly repealed, by which any contract is required to "
                            "be made in writing or in the presence of witnesses, or any law "
                            "relating to the registration of documents."
                        ),
                        "amendment_note": "Core statutory requirement for valid contracts in India; read alongside specific writing/registration laws where applicable.",
                        "related_sections": ["Sections 11–25 (check full text on India Code)"],
                        "official_url": "https://www.indiacode.nic.in",
                        "verified": True,
                        "last_checked": VERIFIED_CHECKED_DATE,
                    }
                ],
            }
        ],
    },
    {
        "id": "consumer-protection-act-2019",
        "act_name": "Consumer Protection Act, 2019",
        "act_number": "Act No. 35 of 2019",
        "category": "Consumer Protection",
        "authority": "Department of Consumer Affairs / India Code, Government of India",
        "official_url": "https://consumerhelpline.gov.in",
        "amendment_info": "Replaced the Consumer Protection Act, 1986; check latest notifications on e-Gazette and India Code.",
        "verified": True,
        "last_checked": VERIFIED_CHECKED_DATE,
        "chapters": [
            {
                "chapter_title": "Chapter I — Preliminary",
                "sections": [
                    {
                        "section_id": "cpa-sec-2-9",
                        "section_number": "Section 2(9)",
                        "title": "Consumer rights",
                        "text_type": "verified_summary_note",
                        "original_text": (
                            "[Verified summary note — read full official gazetted text on India Code]\n\n"
                            "Section 2(9) defines 'consumer rights' to include six core rights:\n"
                            "1. Right to Safety — protection against marketing of goods, products, or services hazardous to life and property.\n"
                            "2. Right to be Informed — about quality, quantity, potency, purity, standard, and price of goods, products, or services.\n"
                            "3. Right to Choose — assured access, wherever possible, to a variety of goods, products, or services at competitive prices.\n"
                            "4. Right to be Heard — assurance that consumer interests receive due consideration at appropriate forums.\n"
                            "5. Right to Seek Redressal — against unfair trade practices, restrictive trade practices, or unscrupulous exploitation.\n"
                            "6. Right to Consumer Awareness — consumer education and awareness."
                        ),
                        "amendment_note": "Part of the 2019 Act (enacted to cover modern marketplaces including e-commerce).",
                        "related_sections": ["National Consumer Helpline (1915 / consumerhelpline.gov.in)"],
                        "official_url": "https://www.indiacode.nic.in",
                        "verified": True,
                        "last_checked": VERIFIED_CHECKED_DATE,
                    }
                ],
            }
        ],
    },
    {
        "id": "legal-services-authorities-act-1987",
        "act_name": "Legal Services Authorities Act, 1987",
        "act_number": "Act No. 39 of 1987",
        "category": "Legal Aid and Access to Justice",
        "authority": "National Legal Services Authority (NALSA), India",
        "official_url": "https://nalsa.gov.in",
        "amendment_info": "Income ceiling thresholds under Section 12(h) are revised by Central/State Government notifications; check NALSA or your State Legal Services Authority.",
        "verified": True,
        "last_checked": VERIFIED_CHECKED_DATE,
        "chapters": [
            {
                "chapter_title": "Chapter IV — Entitlement to Legal Services",
                "sections": [
                    {
                        "section_id": "lsa-sec-12",
                        "section_number": "Section 12",
                        "title": "Criteria for giving legal services",
                        "text_type": "verified_summary_note",
                        "original_text": (
                            "[Verified summary note — read full official Act on India Code / NALSA]\n\n"
                            "Under Section 12, a person filing or defending a case is entitled to free legal services if they fall in any of these categories:\n"
                            "(a) A member of a Scheduled Caste (SC) or Scheduled Tribe (ST);\n"
                            "(b) A victim of trafficking in human beings or begar (Article 23);\n"
                            "(c) A woman or a child;\n"
                            "(d) A person with disability;\n"
                            "(e) A victim of mass disaster, ethnic violence, caste atrocity, flood, drought, earthquake, or industrial disaster;\n"
                            "(f) An industrial workman;\n"
                            "(g) A person in custody (including protective home, juvenile home, or psychiatric hospital/nursing home);\n"
                            "(h) A person whose annual income is below the threshold prescribed by the State Government (or Central Government for the Supreme Court)."
                        ),
                        "amendment_note": "Read alongside Section 13(1): applicant must satisfy the Legal Services Authority that they have a prima facie case to prosecute or defend.",
                        "related_sections": ["Section 13(1) (prima facie case requirement)", "NALSA Helpline 15100"],
                        "official_url": "https://nalsa.gov.in",
                        "verified": True,
                        "last_checked": VERIFIED_CHECKED_DATE,
                    }
                ],
            }
        ],
    },
]

_SECTION_EXPLAIN_SYSTEM_PROMPT = """You are LegalEase AI, explaining an official Indian legal section in simple, everyday English.

STRICT SAFETY AND ACCURACY RULES:
- Clearly remember: the user already sees the ORIGINAL LEGAL TEXT side-by-side. Your output is ONLY an AI-GENERATED EXPLANATION, never official statutory text and never legal advice.
- Do NOT invent subsections, penalties, court cases, or related section numbers that are not supported by the provided text.
- If exact amendment details or related sections are beyond the provided excerpt, tell the user to verify on the official source link.
- End with: "Legal information, not legal advice."

FORMAT YOUR RESPONSE WITH THESE CLEAR MARKDOWN HEADINGS:
1. Meaning of the Section (in simple English)
2. Important Points
3. Practical Examples (everyday illustrative scenarios — clearly labeled as examples)
4. Related Sections & Where to Read More
5. Official Source Reference
"""

_KB_SYSTEM_PROMPT = """You are LegalEase AI, answering a general legal information question strictly from the retrieved Verified Legal Knowledge Base chunks below.

STRICT SAFETY AND ACCURACY RULES:
- Provide legal information and official source references ONLY — never professional legal advice.
- Cite ONLY Acts, Sections, titles, and official URLs that actually appear in the retrieved chunks below.
- Do NOT generate unsupported legal citations, invented sections, or unverified claims.
- If the retrieved verified chunks do not contain enough information to answer the question, explicitly say: "The currently indexed verified legal resources do not contain enough information to answer this question." Then suggest checking India Code (https://www.indiacode.nic.in) or speaking with a qualified lawyer.
- End with: "Legal information, not legal advice."
"""


def seed_verified_resources(kb_col) -> int:
    """Insert verified official resources if missing using a single slug lookup."""
    existing_slugs = {
        str(doc.get("slug"))
        for doc in kb_col.find({})
        if doc.get("slug")
    }
    inserted = 0
    now = datetime.now(timezone.utc)
    for item in VERIFIED_SEED_RESOURCES:
        if item["slug"] not in existing_slugs:
            record = dict(item)
            record["created_at"] = now
            kb_col.insert_one(record)
            inserted += 1
    return inserted


def list_acts(
    *,
    category: str | None = None,
    q: str | None = None,
) -> list[dict[str, object]]:
    """Filter verified Acts by legal category and keyword across Act/Chapter/Section."""
    results: list[dict[str, object]] = []
    cat_low = (category or "").strip().lower()
    q_low = (q or "").strip().lower()

    for act in VERIFIED_ACTS:
        if cat_low and cat_low not in {"all", "all topics"}:
            if str(act["category"]).lower() != cat_low:
                continue

        if not q_low:
            results.append(act)
            continue

        act_matches = (
            q_low in str(act["act_name"]).lower()
            or q_low in str(act["category"]).lower()
            or q_low in str(act["act_number"]).lower()
        )
        matching_chapters = []
        for ch in act["chapters"]:
            secs = [
                s
                for s in ch["sections"]
                if act_matches
                or q_low in str(s["section_number"]).lower()
                or q_low in str(s["title"]).lower()
                or q_low in str(s["original_text"]).lower()
                or q_low in str(ch["chapter_title"]).lower()
            ]
            if secs:
                matching_chapters.append({**ch, "sections": secs})

        if matching_chapters:
            results.append({**act, "chapters": matching_chapters})

    return results


def find_section_by_id(section_id: str) -> tuple[dict[str, object], dict[str, object], dict[str, object]] | None:
    """Return (act, chapter, section) for a given section_id."""
    for act in VERIFIED_ACTS:
        for ch in act["chapters"]:
            for sec in ch["sections"]:
                if sec["section_id"] == section_id:
                    return act, ch, sec
    return None


def _build_all_kb_chunks(resources: list[dict[str, object]]) -> list[dict[str, object]]:
    """Chunk both official portal resources and verified Act sections with rich metadata."""
    chunk_records: list[dict[str, object]] = []

    for r in resources:
        doc_text = (
            f"{r.get('title', '')}. Topic: {r.get('topic', '')}. "
            f"Authority: {r.get('authority', '')}. {r.get('summary', '')}"
        )
        for ch in chunk_text(doc_text, chunk_size=KB_CHUNK_SIZE, overlap=KB_CHUNK_OVERLAP):
            chunk_records.append(
                {
                    "id": f"{r.get('_id') or r.get('id') or r.get('slug')}-c{ch['chunk_id']}",
                    "source_type": "portal",
                    "title": str(r.get("title") or ""),
                    "topic": str(r.get("topic") or ""),
                    "authority": str(r.get("authority") or ""),
                    "official_url": str(r.get("official_url") or ""),
                    "act_name": None,
                    "chapter": None,
                    "section_number": None,
                    "summary": str(ch["text"]),
                    "verified": bool(r.get("verified", False)),
                    "verified_date": r.get("verified_date"),
                }
            )

    for act in VERIFIED_ACTS:
        for chapter in act["chapters"]:
            for sec in chapter["sections"]:
                full_text = (
                    f"{act['act_name']} ({act['category']}) — {chapter['chapter_title']} — "
                    f"{sec['section_number']}: {sec['title']}.\n{sec['original_text']}\n"
                    f"Note: {sec['amendment_note']}"
                )
                for ch in chunk_text(full_text, chunk_size=KB_CHUNK_SIZE, overlap=KB_CHUNK_OVERLAP):
                    chunk_records.append(
                        {
                            "id": f"{sec['section_id']}-c{ch['chunk_id']}",
                            "source_type": "act_section",
                            "title": f"{act['act_name']} — {sec['section_number']}: {sec['title']}",
                            "topic": str(act["category"]),
                            "authority": str(act["authority"]),
                            "official_url": str(sec["official_url"]),
                            "act_name": str(act["act_name"]),
                            "chapter": str(chapter["chapter_title"]),
                            "section_number": str(sec["section_number"]),
                            "summary": str(ch["text"]),
                            "verified": bool(sec["verified"]),
                            "verified_date": sec["last_checked"],
                        }
                    )

    return chunk_records


def build_kb_index(resources: list[dict[str, object]]) -> dict[str, object]:
    """Chunk resources + Acts, embed via all-MiniLM-L6-v2, and persist local FAISS index."""
    chunks = _build_all_kb_chunks(resources)
    if not chunks:
        return {
            "indexed_count": 0,
            "resources_count": 0,
            "sections_count": 0,
            "embedding_model": EMBEDDING_MODEL_NAME,
            "embedding_dim": 0,
        }

    import faiss

    KB_INDEX_DIR.mkdir(parents=True, exist_ok=True)
    texts = [str(c["summary"]) for c in chunks]
    embeddings = encode_texts(texts)
    dim = int(embeddings.shape[1])

    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)
    faiss.write_index(index, str(KB_INDEX_PATH))
    KB_META_PATH.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")

    sections_count = sum(1 for c in chunks if c["source_type"] == "act_section")
    return {
        "indexed_count": len(chunks),
        "resources_count": len(resources),
        "sections_count": sections_count,
        "embedding_model": EMBEDDING_MODEL_NAME,
        "embedding_dim": dim,
    }


def get_kb_index_status() -> dict[str, object]:
    """Inspect existing FAISS KB index metadata without rebuilding it."""
    if not KB_INDEX_PATH.is_file() or not KB_META_PATH.is_file():
        return {"exists": False, "indexed_chunks": 0, "embedding_model": EMBEDDING_MODEL_NAME}
    try:
        meta = json.loads(KB_META_PATH.read_text(encoding="utf-8"))
        return {
            "exists": True,
            "indexed_chunks": len(meta),
            "embedding_model": EMBEDDING_MODEL_NAME,
        }
    except Exception:
        return {"exists": False, "indexed_chunks": 0, "embedding_model": EMBEDDING_MODEL_NAME}


def search_kb(
    *,
    query: str,
    resources: list[dict[str, object]],
    topic: str | None = None,
    top_k: int = 4,
) -> list[dict[str, object]]:
    """
    Retrieve top-k chunks semantically via FAISS (uses existing persisted index
    when available and unfiltered; does NOT overwrite the index on read).
    """
    import faiss

    topic_filter = (topic or "").strip().lower()
    use_filter = bool(topic_filter and topic_filter not in {"all", "all topics"})

    if not use_filter and KB_INDEX_PATH.is_file() and KB_META_PATH.is_file():
        index = faiss.read_index(str(KB_INDEX_PATH))
        meta = json.loads(KB_META_PATH.read_text(encoding="utf-8"))
    else:
        all_chunks = _build_all_kb_chunks(resources)
        meta = (
            [c for c in all_chunks if str(c.get("topic") or "").lower() == topic_filter]
            if use_filter
            else all_chunks
        )
        if not meta:
            return []
        vecs = encode_texts([str(c["summary"]) for c in meta])
        index = faiss.IndexFlatIP(int(vecs.shape[1]))
        index.add(vecs)

    if not meta or index.ntotal == 0:
        return []

    k = min(max(1, top_k), len(meta))
    q_vec = encode_texts([query.strip()])
    scores, indices = index.search(q_vec, k)

    results: list[dict[str, object]] = []
    for score, idx in zip(scores[0], indices[0]):
        if idx < 0 or idx >= len(meta):
            continue
        item = dict(meta[int(idx)])
        item["score"] = round(float(score), 4)
        results.append(item)
    return results


def explain_verified_section(section_id: str) -> dict[str, object]:
    """Generate a simple-English AI explanation for a verified legal section."""
    found = find_section_by_id(section_id)
    if not found:
        raise ValueError(f"Unknown legal section '{section_id}'.")

    act, chapter, sec = found
    user_prompt = (
        f"Act: {act['act_name']} ({act['act_number']})\n"
        f"Category: {act['category']}\n"
        f"Chapter/Part: {chapter['chapter_title']}\n"
        f"Section: {sec['section_number']} — {sec['title']}\n"
        f"Official Source URL: {sec['official_url']}\n"
        f"Amendment Note: {sec['amendment_note']}\n"
        f"Related References: {', '.join(sec['related_sections'])}\n\n"
        f"Original Legal Text / Verified Reference:\n{sec['original_text']}\n\n"
        "Explain this section clearly following all safety rules and headings."
    )

    ai_res = _run_groq_with_trace(
        feature="kb_section_explanation",
        trace_name="legalease-kb-explain-section",
        messages=[
            {"role": "system", "content": _SECTION_EXPLAIN_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        trace_input={"section_id": section_id, "act_id": act["id"]},
        metadata={"section_id": section_id, "act_name": act["act_name"]},
        temperature=0.2,
    )

    return {
        "section_id": section_id,
        "act_name": act["act_name"],
        "section_number": sec["section_number"],
        "title": sec["title"],
        "explanation": ai_res["content"],
        "official_url": sec["official_url"],
        "model": ai_res["model"],
        "traced": ai_res["traced"],
        "trace_id": ai_res["trace_id"],
        "disclaimer": DISCLAIMER,
    }


def answer_kb_question(
    *,
    question: str,
    retrieved: list[dict[str, object]],
    history: list[dict[str, str]] | None = None,
) -> dict[str, object]:
    """Generate a grounded RAG answer from retrieved KB chunks with follow-up context."""
    context = "\n\n---\n\n".join(
        f"[{r['title']}]\nType: {r.get('source_type', 'portal')}\nTopic: {r['topic']}\n"
        f"Act/Section: {r.get('act_name') or 'Official Portal'} "
        f"{r.get('section_number') or ''}\n"
        f"Official URL: {r['official_url']}\n"
        f"Verified: {r['verified']} | Score: {r.get('score')}\n"
        f"Content:\n{r['summary']}"
        for r in retrieved
    )

    messages: list[dict[str, str]] = [{"role": "system", "content": _KB_SYSTEM_PROMPT}]
    for turn in (history or [])[-KB_MAX_HISTORY:]:
        pq = str(turn.get("question") or "").strip()
        pa = str(turn.get("answer") or "").strip()
        if pq and pa:
            messages.append({"role": "user", "content": pq})
            messages.append({"role": "assistant", "content": pa})

    messages.append(
        {
            "role": "user",
            "content": (
                f"Retrieved Verified Knowledge Base Chunks:\n{context}\n\n"
                f"Question: {question.strip()}\n\n"
                "Answer strictly from the retrieved chunks above, citing exact Act/Section names and official URLs."
            ),
        }
    )

    ai_res = _run_groq_with_trace(
        feature="phase8_verified_kb_qa",
        trace_name="legalease-kb-qa",
        messages=messages,
        trace_input={
            "question_characters": len(question),
            "retrieved_count": len(retrieved),
            "history_turns": min(len(history or []), KB_MAX_HISTORY),
        },
        metadata={"kb_titles": [str(r["title"]) for r in retrieved]},
        temperature=0.1,
    )

    top_score = max((float(r.get("score") or 0) for r in retrieved), default=0.0)
    return {
        "answer": ai_res["content"],
        "sources": retrieved,
        "low_confidence": top_score < KB_MIN_SCORE_HINT,
        "model": ai_res["model"],
        "traced": ai_res["traced"],
        "trace_id": ai_res["trace_id"],
        "disclaimer": DISCLAIMER,
    }
