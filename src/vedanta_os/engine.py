"""Vedanta OS core: safe document ingestion, BM25 cited retrieval, and provider-agnostic RAG."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")
ALLOWED_EXTS = {".md", ".txt"}


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text)]


@dataclass(frozen=True)
class Chunk:
    source: str
    heading: str
    index: int
    text: str


@dataclass(frozen=True)
class Citation:
    source: str
    heading: str
    score: float
    excerpt: str


class LLMProvider(Protocol):
    def generate(self, query: str, citations: list[Citation]) -> str: ...


class DeterministicExtractiveProvider:
    """Offline fallback provider: composes grounded answers strictly from cited excerpts."""

    def generate(self, query: str, citations: list[Citation]) -> str:
        if not citations:
            return f"No grounded source found for: {query}"
        lines = [f"Grounded answer for '{query}' (offline extractive mode):"]
        for i, c in enumerate(citations, 1):
            lines.append(f"[{i}] ({c.source} > {c.heading}): {c.excerpt}")
        return "\n".join(lines)


def chunk_markdown(source: str, content: str, max_chars: int = 500) -> list[Chunk]:
    chunks: list[Chunk] = []
    heading = "root"
    buf: list[str] = []
    idx = 0

    def flush() -> None:
        nonlocal idx, buf
        joined = " ".join(part.strip() for part in buf if part.strip())
        if joined:
            for start in range(0, len(joined), max_chars):
                chunks.append(Chunk(source=source, heading=heading, index=idx, text=joined[start : start + max_chars]))
                idx += 1
        buf = []

    for line in content.splitlines():
        if line.startswith("#"):
            flush()
            heading = line.lstrip("#").strip() or "untitled"
        else:
            buf.append(line)
    flush()
    return chunks


class KnowledgeIndex:
    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.chunks: list[Chunk] = []
        self._tfs: list[Counter[str]] = []
        self._lengths: list[int] = []
        self._df: Counter[str] = Counter()

    def add_document(self, source: str, content: str) -> int:
        new_chunks = chunk_markdown(source, content)
        for ch in new_chunks:
            toks = tokenize(ch.text)
            tf = Counter(toks)
            self.chunks.append(ch)
            self._tfs.append(tf)
            self._lengths.append(len(toks))
            for term in tf:
                self._df[term] += 1
        return len(new_chunks)

    def ingest_directory(self, root: str | Path, max_file_bytes: int = 1024 * 1024) -> int:
        base = Path(root).resolve()
        added = 0
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in ALLOWED_EXTS:
                continue
            resolved = p.resolve()
            if not str(resolved).startswith(str(base)):
                continue
            if resolved.stat().st_size > max_file_bytes:
                continue
            rel = resolved.relative_to(base).as_posix()
            added += self.add_document(rel, resolved.read_text(encoding="utf-8", errors="replace"))
        return added

    def search(self, query: str, top_k: int = 3) -> list[Citation]:
        if not self.chunks:
            return []
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        n = len(self.chunks)
        avgdl = sum(self._lengths) / max(n, 1)
        scored: list[tuple[float, Chunk]] = []
        for idx, ch in enumerate(self.chunks):
            dl = self._lengths[idx]
            tf = self._tfs[idx]
            score = 0.0
            for term in q_tokens:
                f = tf.get(term, 0)
                if f == 0:
                    continue
                df = self._df[term]
                idf = math.log(1.0 + (n - df + 0.5) / (df + 0.5))
                denom = f + self.k1 * (1.0 - self.b + self.b * (dl / max(avgdl, 1.0)))
                score += idf * (f * (self.k1 + 1.0)) / denom
            if score > 0:
                scored.append((round(score, 4), ch))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            Citation(source=ch.source, heading=ch.heading, score=s, excerpt=ch.text[:220])
            for s, ch in scored[:top_k]
        ]

    def answer(self, query: str, provider: LLMProvider | None = None, top_k: int = 3) -> dict:
        citations = self.search(query, top_k=top_k)
        engine = provider or DeterministicExtractiveProvider()
        return {
            "query": query,
            "answer": engine.generate(query, citations),
            "citations": [c.__dict__ for c in citations],
        }

    def save_index(self, path: str | Path) -> None:
        """Atomically persist indexed chunks to JSON for durability across restarts."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps([asdict(c) for c in self.chunks], indent=2), encoding="utf-8")
        tmp.replace(target)

    def load_index(self, path: str | Path) -> int:
        """Load persisted chunks into the BM25 index; returns number of chunks loaded."""
        target = Path(path)
        if not target.exists():
            return 0
        raw = json.loads(target.read_text(encoding="utf-8"))
        self.chunks.clear()
        self._tfs.clear()
        self._lengths.clear()
        self._df.clear()
        for item in raw:
            ch = Chunk(
                source=str(item["source"]),
                heading=str(item["heading"]),
                index=int(item["index"]),
                text=str(item["text"]),
            )
            toks = tokenize(ch.text)
            tf = Counter(toks)
            self.chunks.append(ch)
            self._tfs.append(tf)
            self._lengths.append(len(toks))
            for term in tf:
                self._df[term] += 1
        return len(self.chunks)
