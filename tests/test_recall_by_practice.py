import pandas as pd
import pytest

from src.storage import DATA_COLUMNS, DuoStorage


def make_row(lang, history_seen, p_recall):
    """Make one fake Duolingo row (only the columns this feature uses matter)."""
    return {
        "p_recall": p_recall,
        "timestamp": 1362076081,
        "delta": 100,
        "user_id": "u:test",
        "learning_language": lang,
        "ui_language": "en",
        "lexeme_id": "abc",
        "lexeme_string": "word/word<n>",
        "history_seen": history_seen,
        "history_correct": history_seen,
        "session_seen": 1,
        "session_correct": 1,
    }


@pytest.fixture
def storage(tmp_path):
    """A storage object w/ a small test database (not the real one)."""
    store = DuoStorage(db_path=tmp_path / "test.db")
    rows = [
        make_row("es", 1, 0.5),   
        make_row("es", 1, 1.0),   
        make_row("es", 5, 1.0),   
        make_row("es", 20, 0.9),  
        make_row("fr", 2, 0.0),   
    ]
    store.save(pd.DataFrame(rows, columns=DATA_COLUMNS))
    return store


def test_recall_by_practice_groups_and_averages(storage):
    """Rows get grouped by times seen, in order, w/ the right counts and averages."""
    results = storage.recall_by_practice("es")
    assert results == [
        {"times_seen": "1", "records": 2, "avg_recall": 0.75},
        {"times_seen": "4-7", "records": 1, "avg_recall": 1.0},
        {"times_seen": "16+", "records": 1, "avg_recall": 0.9},
    ]


def test_recall_by_practice_unknown_language(storage):
    """A language w/ no data returns an empty list."""
    assert storage.recall_by_practice("xx") == []