# Vedanta OS Architecture

```mermaid
flowchart LR
    Docs["Local Corpus (.md / .txt)"] --> Ingest["Safe Ingest (ext allow-list + size cap + path check)"]
    Ingest --> Chunk["Heading-Aware Chunker"]
    Chunk --> Index["BM25 Lexical Index"]
    Query["User Query"] --> Index
    Index --> Cites["Top-K Cited Excerpts"]
    Cites --> Provider["LLMProvider Adapter (Offline Extractive Fallback)"]
    Provider --> Answer["Grounded Answer + Citations JSON"]
```
