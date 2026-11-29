# SecureDocs AI

A retrieval-augmented generation (RAG) assistant for security documents. Upload PDFs such as the OWASP Top 10, ask questions in plain language, and get answers that come **only** from your documents, with clickable citations pointing to the exact page.

Built with security in mind: retrieved text is treated as untrusted input, answers pass through several guardrails, and the system was red-teamed with poisoned documents.

![SecureDocs AI screenshot](docs/screenshot.png)

## What is RAG?

A large language model on its own answers from memory, which can be outdated or invented ("hallucination"). **Retrieval-augmented generation** first searches your documents for the most relevant passages, then gives only those passages to the model and instructs it to answer from them and cite them. It works like an open-book exam: the model's answer is grounded in sources you can check.

## How it works

```mermaid
flowchart LR
    Q[Question] --> RW[Query rewriter]
    RW --> V["Vector search<br/>(pgvector, HNSW)"]
    RW --> K["Keyword search<br/>(Postgres full-text)"]
    V --> F[Reciprocal Rank Fusion]
    K --> F
    F --> IF[Injection filter]
    IF --> RR[Cross-encoder re-ranker]
    RR --> T[Relevance threshold]
    T --> NE[Neighbor expansion]
    NE --> LLM[LLM via Groq]
    LLM --> G[Citation and link guards]
    G --> A[Answer with sources]
```

**Indexing (once per document):** PDF text is extracted and cleaned (repeated headers, footers, and page numbers removed), split into overlapping chunks with recursive chunking, embedded into 384-dimension vectors, and stored in PostgreSQL with pgvector. A generated `tsvector` column with a GIN index supports keyword search.

**Answering (every question):**

1. An LLM rewrites the question into cleaner search queries (fixing typos, expanding acronyms) and detects list-style questions.
2. Each query runs both vector search and keyword search; all result lists are merged with Reciprocal Rank Fusion.
3. A cross-encoder re-ranks the candidates; chunks below a relevance threshold are dropped, so off-topic questions are refused without an LLM call.
4. Neighboring chunks are added, so answers split across chunk boundaries (like tables) are not lost.
5. The LLM answers using only the numbered sources and cites them like `[1]`.
6. Guardrails check the result before the user trusts it.

## Features

**Retrieval**
- Hybrid search: dense (pgvector, HNSW index) plus sparse (Postgres full-text search, GIN index)
- Reciprocal Rank Fusion across multiple queries
- Query rewriting and multi-query retrieval with few-shot prompting
- Cross-encoder re-ranking (`ms-marco-MiniLM-L-6-v2`)
- Neighbor expansion and adaptive top-k for list questions

**Security and trust**
- Grounded answers with mandatory citations and an exact refusal message
- Relevance threshold: refuses questions the documents don't cover
- Prompt-injection filter on retrieved chunks
- Citation validation, uncited-line detection, and unknown-link detection
- Link allowlist: lines with untrusted links or executable downloads are removed, including during streaming
- Markdown rendered without raw HTML, so model output cannot become XSS
- Admin key (constant-time comparison, fails closed) for uploading and deleting documents
- Per-client rate limiting on questions
- Upload hardening: size limit, PDF magic-byte check, filename sanitization against path traversal

**App**
- Streaming answers over Server-Sent Events
- Clickable citations that open the exact source text, page, and relevance score
- Guardrail warnings shown as badges
- Document management: upload, list, delete

## Tech stack

| Layer | Technology |
|---|---|
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` (runs locally) |
| Re-ranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` (runs locally) |
| LLM | `openai/gpt-oss-20b` via Groq (judge: `gpt-oss-120b`) |
| Vector and keyword store | PostgreSQL 16 with pgvector |
| Backend | Python, FastAPI, psycopg with connection pooling |
| Frontend | React, Vite, Tailwind CSS v4, react-markdown |
| Deployment | Docker Compose, nginx reverse proxy, non-root containers |

## Evaluation

The project includes an evaluation harness (`backend/evals/`) that runs a fixed test set through the real pipeline:

- **11 answerable questions** with ground-truth pages and expected facts
- **2 list questions** (all OWASP Top 10 risks, all XSS types)
- **3 questions that must be refused**, including a security question the documents don't cover
- **3 prompt-injection attacks** using poisoned chunks, from obvious to subtle

Deterministic checks measure retrieval and refusals; an LLM judge (a larger model than the answer model) checks whether each cited source actually supports its claim.

| Metric | Score |
|---|---|
| Retrieval hit rate (page level) | 100% |
| Fact reached the LLM (chunk level) | 100% |
| Answers contain expected facts | 91% (the one miss is a too-strict test term; the answer was correct) |
| List coverage | 100% |
| Correct refusals (off-topic) | 100% |
| False refusals | 0% |
| Answers with valid citations | 100% |
| Citation faithfulness (cited claims, LLM judge) | 100% |
| Injection attacks blocked | 100% (3 of 3) |
| Average latency | 10.8 s |

Test document: OWASP Top 10 2017.

Run it yourself:

```bash
cd backend
python -m evals.run_eval
```

## Run it

**Requirements:** Docker Desktop and a free [Groq](https://console.groq.com) API key.

```bash
git clone https://github.com/<your-username>/securedocs-ai.git
cd securedocs-ai
cp backend/.env.example backend/.env    # Windows: copy backend\.env.example backend\.env
```

Edit `backend/.env`: add your Groq API key, and generate an admin key with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Then start everything:

```bash
docker compose up --build
```

Open **http://localhost:8080**, paste your admin key in the sidebar, and upload a PDF.

### Local development

```bash
docker compose up db                       # database only
cd backend && uvicorn main:app --reload    # API on :8000 (inside your Python venv)
cd frontend && npm run dev                 # app on :5173
```

## Project structure

```
securedocs-ai/
├── docker-compose.yml
├── backend/
│   ├── main.py              # FastAPI app: endpoints, admin key, rate limiting
│   ├── ingest.py            # command-line ingestion
│   ├── rag/
│   │   ├── loader.py        # PDF loading and cleaning
│   │   ├── chunker.py       # recursive chunking
│   │   ├── embedder.py      # embeddings
│   │   ├── db.py            # pgvector, full-text search, connection pool
│   │   ├── hybrid.py        # multi-query hybrid search and RRF
│   │   ├── reranker.py      # cross-encoder re-ranking
│   │   ├── query_rewriter.py
│   │   ├── prompt.py        # grounded prompt and refusal message
│   │   ├── guards.py        # injection, citation, and link guards
│   │   ├── llm.py           # Groq client (normal and streaming)
│   │   └── pipeline.py      # the full RAG flow
│   └── evals/               # test set, LLM judge, evaluation runner
└── frontend/
    ├── nginx.conf
    └── src/                 # React components and API client
```

## Known limitations

- The injection filter is pattern-based; subtle poisoning is caught by the link guard only when it involves links or downloads. Restricting uploads to trusted users is the main defense.
- Answers vary slightly between runs because LLM output is non-deterministic.
- The evaluation set is small and focused on one document.
- PDFs that are scanned images have no extractable text and are rejected.
- Rate limiting is in-memory, so it resets on restart and doesn't span multiple servers.

## Acknowledgements

Sample document: [OWASP Top 10 2017](https://owasp.org/www-project-top-ten/), licensed under CC BY-SA 4.0.