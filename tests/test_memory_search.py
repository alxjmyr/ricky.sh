"""Labeled lexical retrieval checks over synthetic, profile-scoped notes."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from ricky.config import RickySettings
from ricky.memory import MemoryStore
from ricky.memory.search import _tokens
from ricky.memory.types import MemoryNoteInput
from ricky.profiles import ProfileScope


@pytest.fixture
def corpus(tmp_path: Path) -> MemoryStore:
    settings = RickySettings(
        user_data_dir=str(tmp_path / "notes"), project_data_dir=str(tmp_path / "project")
    )
    store = MemoryStore.create(settings, scope=ProfileScope.create("personal"))
    # Older authoritative metadata competes with newer incidental body mentions.
    notes = [
        (
            "northwind-renewal",
            "Northwind contract renewal",
            "Dana owns November renewal",
            ["commercial", "customer"],
            "Negotiate the payment window before signing.",
            "shared",
        ),
        (
            "japan-travel",
            "Osaka flights",
            "Japan trip planning",
            ["travel"],
            "Prefer a daytime flight with one checked bag.",
            "personal",
        ),
        (
            "cafe-preference",
            "Café preference",
            "Coffee near the office",
            ["food"],
            "Order espresso at Straße Café.",
            "personal",
        ),
        (
            "device-recovery",
            "Recovery device",
            "Hardware backup",
            ["account"],
            "The registered device identifier is AX73Z9.",
            "personal",
        ),
        (
            "navigation",
            "Trail compass",
            "Hiking equipment",
            ["outdoors"],
            "Keep the compass beside the map.",
            "personal",
        ),
        (
            "northwind-contacts",
            "Northwind contacts",
            "People directory",
            ["customer"],
            "Dana coordinates meetings.",
            "shared",
        ),
        (
            "conference-recap",
            "Conference recap",
            "Notes from the event",
            ["events"],
            "Northwind contract renewal appeared in the agenda. " * 20,
            "personal",
        ),
        (
            "packing",
            "Who is packing for the trip",
            "What is in the bag",
            ["travel"],
            "Ask who is responsible for the suitcase and what is in it. Dana's suitcase is ready.",
            "personal",
        ),
        ("kiran", "किरण", "Colleague", ["people"], "Language study partner.", "personal"),
    ]
    for slug, title, summary, tags, body, profile in notes:
        store.write(
            MemoryNoteInput(
                slug=slug,
                title=title,
                summary=summary,
                tags=tags,
                body=body,
                profile=profile,
                type="org" if slug == "northwind-renewal" else "topic",
            )
        )
    work = MemoryStore.create(settings, scope=ProfileScope.create("work"))
    work.write(
        MemoryNoteInput(
            slug="zephyr",
            title="Zephyr acquisition",
            summary="Internal planning",
            body="Confidential negotiation schedule.",
            profile="work",
        )
    )
    assert not (tmp_path / "project").exists()
    return store


# Each label names the best relevant note, or no lexical evidence. These are
# deliberately synthetic acceptance cases, not a representative user benchmark.
LABELED_QUERIES = [
    ("renewal Northwind", "northwind-renewal"),
    ("Northwind contract renewal", "northwind-renewal"),
    ("Northwind renewal deadline", "northwind-renewal"),
    ("Who is responsible for Northwind renewal?", "northwind-renewal"),
    ("what flights are available for Osaka?", "japan-travel"),
    ("commercial", "northwind-renewal"),
    ("flights Osaka", "japan-travel"),
    ("Osaka luggage", "japan-travel"),
    ("ＣＡＦＥ\u0301", "cafe-preference"),
    ("STRASSE", "cafe-preference"),
    ("AX73Z9", "device-recovery"),
    ("ax73", None),
    ("pass", None),
    ("Zephyr acquisition", None),
    ("quantum invoice", None),
    ("!!!", None),
    ("what is the quantum invoice?", None),
    ("Northwind / renewal", "northwind-renewal"),
    ("किरण", "kiran"),
    ("क", None),
    ("airfare", None),
    ("renewing", None),
    ("What's the quantum invoice?", None),
    ("What’s the quantum invoice?", None),
    ("What's Northwind's renewal status?", "northwind-renewal"),
    ("What’s Northwind’s renewal status?", "northwind-renewal"),
]

AMBIGUOUS_QUERY_CASES = [
    ("May renewal", "May renewal", "August renewal"),
    ("Will phone", "Will phone", "Morgan phone"),
    ("US visa", "US visa", "UK visa"),
    ("IT support", "IT support", "Dental support"),
]


@pytest.mark.parametrize(("query", "target_title", "distractor_title"), AMBIGUOUS_QUERY_CASES)
def test_ambiguous_function_words_keep_month_name_and_initialism_evidence(
    corpus: MemoryStore, query: str, target_title: str, distractor_title: str
):
    for slug, title in (("target", target_title), ("distractor", distractor_title)):
        corpus.write(
            MemoryNoteInput(
                slug=slug,
                title=title,
                summary="Saved reference",
                body="Use the recorded details.",
                profile="personal",
            )
        )
    assert corpus.search(query=query, limit=1)[0].slug == "target"
    assert corpus.search(query=query.swapcase(), limit=1)[0].slug == "target"


@pytest.mark.parametrize(("query", "expected"), LABELED_QUERIES)
def test_ranked_retrieval_matches_labeled_queries(corpus: MemoryStore, query, expected):
    found = corpus.search(query=query, limit=1)
    assert (found[0].slug if found else None) == expected


def test_ranked_terms_preserve_exact_filters(corpus: MemoryStore):
    assert [
        note.slug
        for note in corpus.search(
            query="renewal Northwind",
            profiles=["shared"],
            note_type="org",
            tags=["CUSTOMER", "commercial"],
            slugs=["northwind-renewal"],
        )
    ] == ["northwind-renewal"]
    assert corpus.search(query="Northwind", slugs=["northwind"]) == []
    assert corpus.search(query="Northwind", tags=["custom"]) == []
    assert corpus.search(query="Northwind", note_type="person") == []
    with pytest.raises(ValueError, match="not accessible"):
        corpus.search(query="Zephyr", profiles=["work"])


def test_query_coverage_precedes_field_strength_and_repetition(corpus: MemoryStore):
    found = corpus.search(query="Northwind contract renewal", limit=10)
    assert [note.slug for note in found] == [
        "northwind-renewal",
        "conference-recap",
        "northwind-contacts",
    ]
    assert corpus.search(query="renewal Northwind renewal")[0].slug == "northwind-renewal"


@pytest.mark.parametrize("field", ["title", "summary", "tags"])
def test_metadata_beats_newer_repeated_body_mentions(corpus: MemoryStore, field: str):
    fields = {"title": "Equipment", "summary": "Workshop", "tags": []}
    fields[field] = ["calibration"] if field == "tags" else "Calibration"
    corpus.write(
        MemoryNoteInput.model_validate(
            {
                "slug": "authoritative",
                "profile": "personal",
                "body": "Use the saved setting.",
                **fields,
            }
        )
    )
    corpus.write(
        MemoryNoteInput(
            slug="incidental",
            title="Transcript",
            summary="Event recording",
            body="calibration " * 100,
            profile="personal",
        )
    )
    assert corpus.search(query="calibration")[0].slug == "authoritative"


def test_no_query_keeps_recency_and_score_ties_use_recency(corpus: MemoryStore):
    assert corpus.search()[0].slug == "kiran"
    assert corpus.search(query="   ")[0].slug == "kiran"
    # Two equal field/coverage scores use recency; the unrelated newer note is
    # never a fallback for a query with no matching terms.
    for slug in ("first-owner", "second-owner"):
        corpus.write(
            MemoryNoteInput(
                slug=slug,
                title="Owner reference",
                summary="Operations contact",
                body="Ask Morgan.",
                profile="personal",
            )
        )
    assert [note.slug for note in corpus.search(query="Morgan")] == ["second-owner", "first-owner"]


def test_identical_score_and_timestamp_order_is_stable(corpus: MemoryStore, monkeypatch):
    timestamp = datetime(2030, 1, 1, tzinfo=UTC)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return timestamp

    monkeypatch.setattr("ricky.memory.store.datetime", Clock)
    for slug in ("zulu", "alpha"):
        corpus.write(
            MemoryNoteInput(
                slug=slug,
                title="Tie",
                summary="Equal relevance",
                body="deterministic",
                profile="personal",
            )
        )
    assert [note.slug for note in corpus.search(query="deterministic")] == ["alpha", "zulu"]


@pytest.mark.parametrize("slug", ["in", "x", "42", "ax73z9", "northwind-renewal"])
def test_exact_slug_filters_remain_precise(corpus: MemoryStore, slug: str):
    corpus.write(
        MemoryNoteInput(
            slug=slug,
            title="Stored reference",
            summary="Exact identity",
            body="Keep this record.",
            profile="personal",
        )
    )
    corpus.write(
        MemoryNoteInput(
            slug="incidental",
            title=slug.replace("-", " "),
            summary="Mentioned in passing",
            body=slug,
            profile="personal",
        )
    )
    assert {note.slug for note in corpus.search(slugs=[slug], limit=10)} == {slug}


def test_query_with_a_matching_slug_keeps_other_relevant_notes(corpus: MemoryStore):
    corpus.write(
        MemoryNoteInput(
            slug="northwind",
            title="Northwind",
            summary="Customer overview",
            body="Contact directory.",
            profile="shared",
        )
    )
    assert {note.slug for note in corpus.search(query="northwind", limit=10)} == {
        "northwind",
        "northwind-renewal",
        "northwind-contacts",
        "conference-recap",
    }


@pytest.mark.parametrize("identifier", ["x", "s", "t", "42", "AX73Z9", "in", "O'Connor"])
def test_short_identifiers_match_whole_tokens(corpus: MemoryStore, identifier: str):
    corpus.write(
        MemoryNoteInput(
            slug="identifier",
            title="Reference",
            summary="Label for the item",
            body=identifier,
            profile="personal",
        )
    )
    corpus.write(
        MemoryNoteInput(
            slug="unrelated-identifier",
            title="Another reference",
            summary="Different label",
            body=f"{identifier}99",
            profile="personal",
        )
    )
    slugs = {note.slug for note in corpus.search(query=identifier, limit=50)}
    assert "identifier" in slugs
    assert "unrelated-identifier" not in slugs


@pytest.mark.parametrize("apostrophe", ["'", "’"])
def test_apostrophe_suffixes_never_create_standalone_identifiers(corpus, apostrophe):
    corpus.write(
        MemoryNoteInput(
            slug="contractions",
            title="Planning",
            summary="Preparations",
            body=f"Dana{apostrophe}s bags aren{apostrophe}t ready; we{apostrophe}re packing.",
            profile="personal",
        )
    )
    assert corpus.search(query="s") == []
    assert corpus.search(query="t") == []
    assert corpus.search(query="re") == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Dana's bags aren't ready; we're packing.",
            {"dana", "bags", "aren't", "ready", "we", "packing"},
        ),
        ("O'Connor's ID_42", {"o'connor", "id", "42"}),
        ("x9__X_99...", {"x9", "x", "99"}),
        ("''s 't' re' prefix", {"s", "t", "re", "prefix"}),
        ("___...!?", set()),
    ],
)
def test_ascii_fast_path_and_unicode_path_keep_the_same_token_boundaries(text, expected):
    assert _tokens(text) == expected
    assert _tokens("☃" + text) == expected
