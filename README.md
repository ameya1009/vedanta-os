# Vedanta OS

Local-first AI Knowledge & Agent OS core (architected with reference to **Open WebUI**, **Dify**, and **RAGFlow**).

- **Heading-aware ingestion & chunking** for Markdown/text corpora with size & extension allow-lists
- **Deterministic BM25 retrieval** returning exact `[source > heading]` citations
- **Pluggable `LLMProvider` protocol** with an offline **deterministic extractive fallback** (no API key required, zero fabricated citations)

## Quickstart & Tests
```bash
python -m unittest discover -s tests -v
```

> **Live Deployment:** [https://vedanta-os.vercel.app](https://vedanta-os.vercel.app)

