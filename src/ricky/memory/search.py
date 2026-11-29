"""Deterministic lexical ranking within an already-filtered memory scope."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

from ricky.memory.types import MemoryNote

# Function words reduce question-shaped noise without synonym expansion. Keep
# them when they are the entire query, so short labels such as "in" still work.
# Exclude ambiguous May/Will names and US/IT initialisms. Casing must not decide
# whether lexical evidence is admitted: both queries and notes are casefolded.
_FUNCTION_WORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "of",
        "to",
        "for",
        "in",
        "on",
        "at",
        "by",
        "with",
        "from",
        "about",
        "as",
        "who",
        "whom",
        "whose",
        "what",
        "which",
        "when",
        "where",
        "why",
        "how",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "do",
        "does",
        "did",
        "have",
        "has",
        "had",
        "can",
        "could",
        "would",
        "should",
        "shall",
        "might",
        "must",
        "i",
        "me",
        "my",
        "we",
        "our",
        "you",
        "your",
        "he",
        "him",
        "his",
        "she",
        "her",
        "its",
        "they",
        "them",
        "their",
        "this",
        "that",
        "these",
        "those",
    ]
)


_ASCII_WORDS = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)*")


def _word(word: str) -> str:
    base, apostrophe, suffix = word.rpartition("'")
    # Possessives and common contraction suffixes are grammatical endings,
    # not standalone identifiers. Preserve names such as O'Connor intact.
    return base if apostrophe and suffix in {"s", "re", "ve", "ll", "d", "m"} else word


def _tokens(text: str) -> frozenset[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    if normalized.isascii():
        return frozenset(_word(word) for word in set(_ASCII_WORDS.findall(normalized)))
    words: set[str] = set()
    current: list[str] = []
    for index, character in enumerate(normalized):
        # Combining marks belong to their word (for example Hindi vowels),
        # rather than creating misleading single-letter substring matches.
        if character.isalnum() or (current and unicodedata.category(character).startswith("M")):
            current.append(character)
        elif (
            character in {"'", "’"}
            and current
            and index + 1 < len(normalized)
            and normalized[index + 1].isalnum()
        ):
            current.append("'")
        elif current:
            words.add(_word("".join(current)))
            current.clear()
    if current:
        words.add(_word("".join(current)))
    return frozenset(words)


def rank_notes(notes: Sequence[MemoryNote], query: str | None) -> list[MemoryNote]:
    """Prefer term coverage, then metadata evidence, using recency only for ties."""
    # Establish stable final ties before the stable relevance/recency sort.
    ordered = sorted(notes, key=lambda note: (note.profile, note.slug))
    if query is None or not query.strip():
        return sorted(ordered, key=lambda note: note.updated_at, reverse=True)
    terms = _tokens(query)
    if not terms:
        return []
    terms = terms - _FUNCTION_WORDS or terms
    scored: list[tuple[int, int, MemoryNote]] = []
    for note in ordered:
        # A term contributes once at its strongest field. Repeated words or
        # long bodies cannot accumulate weight against concise metadata.
        strengths: dict[str, int] = {}
        for text, weight in (
            (note.slug, 4),
            (note.title, 4),
            (note.summary, 3),
            (" ".join(note.tags), 3),
            (note.body, 1),
        ):
            for term in terms & _tokens(text):
                strengths.setdefault(term, weight)
            if len(strengths) == len(terms):
                break
        if strengths:
            scored.append((len(strengths), sum(strengths.values()), note))
    scored.sort(key=lambda item: (item[0], item[1], item[2].updated_at), reverse=True)
    return [note for _, _, note in scored]
