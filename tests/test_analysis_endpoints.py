import pandas as pd
import pytest
from fastapi.testclient import TestClient

import main
from src import DuoCache
from src.storage import DATA_COLUMNS, DuoStorage


def make_row(lang, word, p_recall, delta, user_id="u:test"):
    """Make one fake Duolingo row (only the columns these features use matter)."""
    return {
        "p_recall": p_recall,
        "timestamp": 1362076081,
        "delta": delta,
        "user_id": user_id,
        "learning_language": lang,
        "ui_language": "en",
        "lexeme_id": "abc",
        "lexeme_string": f"{word}/{word}<n>",
        "history_seen": 1,
        "history_correct": 1,
        "session_seen": 1,
        "session_correct": 1,
    }


@pytest.fixture
def storage(tmp_path):
    """A storage object with a small test database (not the real one)."""
    store = DuoStorage(db_path=tmp_path / "test.db")
    rows = [
        make_row("es", "gato", 0.2, 100, "u1"),         # under 1 day
        make_row("es", "gato", 0.4, 200_000, "u2"),     # 1-7 days
        make_row("es", "perro", 1.0, 100, "u1"),        # under 1 day
        make_row("es", "perro", 1.0, 3_000_000, "u3"),  # 1 month+
        make_row("es", "casa", 0.5, 100, "u1"),         # only 1 row
        make_row("fr", "chat", 0.0, 100, "u4"),
    ]
    store.save(pd.DataFrame(rows, columns=DATA_COLUMNS))
    return store


@pytest.fixture
def client(storage, monkeypatch):
    """A test client that uses the small test database and a fresh cache."""
    test_cache = DuoCache()
    test_cache.invalidate()
    monkeypatch.setattr(main, "storage", storage)
    monkeypatch.setattr(main, "cache", test_cache)
    return TestClient(main.app)


def test_language_summary(storage):
    """Each language gets its record count, learner count, and average recall."""
    assert storage.language_summary() == [
        {"language": "es", "records": 5, "learners": 3, "avg_recall": 0.62},
        {"language": "fr", "records": 1, "learners": 1, "avg_recall": 0.0},
    ]


def test_word_recall_hardest_first_skips_rare_words(storage):
    """Hardest words come first; casa has only 1 row so min_records=2 leaves it out."""
    assert storage.word_recall("es", limit=10, min_records=2, order="asc") == [
        {"word": "gato", "avg_recall": 0.3, "records": 2},
        {"word": "perro", "avg_recall": 1.0, "records": 2},
    ]


def test_word_recall_easiest_first(storage):
    """order='desc' flips the ranking."""
    results = storage.word_recall("es", limit=10, min_records=2, order="desc")
    assert [r["word"] for r in results] == ["perro", "gato"]


def test_recall_by_time_buckets_in_order(storage):
    """Rows are grouped by time since practice, shortest first."""
    assert storage.recall_by_time("es") == [
        {"time_since_practice": "under 1 day", "avg_recall": 0.567, "records": 3},
        {"time_since_practice": "1-7 days", "avg_recall": 0.4, "records": 1},
        {"time_since_practice": "1 month+", "avg_recall": 1.0, "records": 1},
    ]


def test_unknown_language_returns_404(client):
    """A language with no data gives a 404."""
    assert client.get("/languages/xx/words").status_code == 404
    assert client.get("/languages/xx/recall-by-time").status_code == 404


def test_invalid_order_returns_422(client):
    """order must be asc or desc."""
    response = client.get("/languages/es/words", params={"order": "banana"})
    assert response.status_code == 422


def test_words_cached_with_all_params(client):
    """The response is cached under a key that includes every parameter."""
    params = {"limit": 10, "min_records": 2, "order": "asc"}
    first = client.get("/languages/es/words", params=params)
    assert first.status_code == 200

    key = main.cache.make_key("words", lang="es", limit=10, min_records=2, order="asc")
    assert main.cache.get(key) == first.json()

    # a different limit is a different key, so nothing is cached for it yet
    other = main.cache.make_key("words", lang="es", limit=5, min_records=2, order="asc")
    assert main.cache.get(other) is None