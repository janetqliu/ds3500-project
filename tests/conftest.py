import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import main
from src import DuoStorage, DuoCache
from src.storage import DATA_COLUMNS

DAY = 86_400
BASE_TS = 1362096000  # Friday, 2013-03-01 00:00 UTC


@pytest.fixture
def test_storage(tmp_path):
    return DuoStorage(tmp_path / "test_duo_data.db")


@pytest.fixture
def client(test_storage, monkeypatch, tmp_path):
    test_cache = DuoCache()
    test_cache.invalidate()
    monkeypatch.setattr(main, "storage", test_storage)
    monkeypatch.setattr(main, "cache", test_cache)
    monkeypatch.setattr(main, "SEED_CSV", str(tmp_path / "no_seed.csv"))
    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture
def sample_df():
    """Small Duolingo-style dataset: 3 languages, several weekdays,
    one exact duplicate row, and one row with a missing p_recall."""
    rows = [
        # p_recall, timestamp, delta, user_id, learning_language, ui_language,
        # lexeme_id, lexeme_string, history_seen, history_correct, session_seen, session_correct
        (1.0,  BASE_TS,           3600,   "u1", "es", "en", "lx01", "hola/hola<itj>",          2,  2, 1, 1),
        (0.5,  BASE_TS + 1 * DAY, 86400,  "u1", "es", "en", "lx02", "gato/gato<n><m><sg>",     5,  4, 2, 1),
        (1.0,  BASE_TS + 2 * DAY, 7200,   "u2", "fr", "en", "lx03", "chat/chat<n><m><sg>",     3,  3, 1, 1),
        (0.75, BASE_TS + 3 * DAY, 172800, "u2", "fr", "en", "lx04", "pomme/pomme<n><f><sg>",   8,  6, 4, 3),
        (1.0,  BASE_TS + 4 * DAY, 600,    "u3", "de", "en", "lx05", "hund/hund<n><m><sg>",     1,  1, 2, 2),
        (0.0,  BASE_TS + 5 * DAY, 259200, "u3", "de", "en", "lx06", "apfel/apfel<n><m><sg>",  12,  9, 1, 0),
        (1.0,  BASE_TS + 6 * DAY, 1800,   "u4", "es", "en", "lx07", "agua/agua<n><f><sg>",     4,  4, 1, 1),
        (None, BASE_TS + 6 * DAY, 900,    "u4", "es", "en", "lx08", "leche/leche<n><f><sg>",   2,  1, 1, 1),
        (1.0,  BASE_TS,           3600,   "u1", "es", "en", "lx01", "hola/hola<itj>",          2,  2, 1, 1),  # duplicate
    ]
    return pd.DataFrame(rows, columns=DATA_COLUMNS)


@pytest.fixture
def sample_csv_bytes(sample_df):
    buffer = io.StringIO()
    sample_df.to_csv(buffer, index=False)
    return buffer.getvalue().encode("utf-8")


@pytest.fixture
def uploaded_data(client, sample_csv_bytes):
    response = client.post(
        "/upload",
        files={"file": ("sample_duolingo.csv", sample_csv_bytes, "text/csv")},
    )
    assert response.status_code == 200
    return response.json()


@pytest.fixture
def processing_body():
    return {
        "validation": {
            "required_columns": DATA_COLUMNS,
            "numeric_columns": [
                "p_recall", "timestamp", "delta",
                "history_seen", "history_correct",
                "session_seen", "session_correct",
            ],
        },
        "processing": {
            "remove_duplicates": True,
            "missing": {"enabled": True, "axis": "rows"},
            "outliers": {
                "enabled": True,
                "columns": ["history_seen"],
                "method": "iqr",
                "threshold": 1.5,
            },
        },
    }


@pytest.fixture
def sample_txt_bytes():
    return b"This is not a CSV file."


@pytest.fixture
def empty_csv_bytes():
    return b""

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


def to_csv_bytes(df):
    return df.to_csv(index=False).encode("utf-8")


@pytest.fixture
def upload(client):
    """Upload a DataFrame (or raw bytes) to /upload and return the response."""
    def _upload(data, filename="data.csv", content_type="text/csv"):
        content = to_csv_bytes(data) if isinstance(data, pd.DataFrame) else data
        return client.post("/upload", files={"file": (filename, content, content_type)})
    return _upload


@pytest.fixture
def wrong_columns_csv_bytes(sample_df):
    return to_csv_bytes(sample_df.rename(columns={"p_recall": "recall"}))


@pytest.fixture
def header_only_csv_bytes(sample_df):
    return to_csv_bytes(sample_df.head(0))



def make_word_row(lang, word, p_recall, delta, user_id="u:test"):
    """Make one fake row for the word difficulty / forgetting curve tests."""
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
def word_storage(tmp_path):
    """A small test database for the word difficulty / forgetting curve tests."""
    store = DuoStorage(db_path=tmp_path / "word_test.db")
    rows = [
        make_word_row("es", "gato", 0.2, 100, "u1"),         # under 1 day
        make_word_row("es", "gato", 0.4, 200_000, "u2"),     # 1-7 days
        make_word_row("es", "perro", 1.0, 100, "u1"),        # under 1 day
        make_word_row("es", "perro", 1.0, 3_000_000, "u3"),  # 1 month+
        make_word_row("es", "casa", 0.5, 100, "u1"),         # only 1 row
        make_word_row("fr", "chat", 0.0, 100, "u4"),
    ]
    store.save(pd.DataFrame(rows, columns=DATA_COLUMNS))
    return store


@pytest.fixture
def word_client(word_storage, monkeypatch, tmp_path):
    """A test client that uses word_storage and a fresh cache."""
    test_cache = DuoCache()
    test_cache.invalidate()
    monkeypatch.setattr(main, "storage", word_storage)
    monkeypatch.setattr(main, "cache", test_cache)
    monkeypatch.setattr(main, "SEED_CSV", str(tmp_path / "no_seed.csv"))
    with TestClient(main.app) as test_client:
        yield test_client

GAME_WORD_PAIRS = {"el": "the", "agua": "water", "gato": "cat", "perro": "dog"}


def make_game_row(user_id, word, session_seen, session_correct, lang="es"):
    """Make one fake row for the word game tests (session columns are what matter)."""
    return {
        "p_recall": session_correct / session_seen if session_seen else 0.0,
        "timestamp": 1362076081,
        "delta": 100,
        "user_id": user_id,
        "learning_language": lang,
        "ui_language": "en",
        "lexeme_id": f"id_{word}",
        "lexeme_string": f"{word}/{word}<n>",
        "history_seen": 1,
        "history_correct": 1,
        "session_seen": session_seen,
        "session_correct": session_correct,
    }


@pytest.fixture
def game_storage(tmp_path):
    """Learner accuracies on el/agua/gato: u1 = 1.0, u2 = 0.5, u3 = 0.0."""
    store = DuoStorage(db_path=tmp_path / "game_test.db")
    rows = [
        make_game_row("u1", "el", 4, 4),               # 4/4 = 1.0
        make_game_row("u2", "el", 2, 1),               # u2 combines el + agua:
        make_game_row("u2", "agua", 2, 1),             #   (1 + 1) / (2 + 2) = 0.5
        make_game_row("u3", "agua", 2, 0),             # 0/2 = 0.0
        make_game_row("u4", "el", 1, 0, lang="fr"),    # wrong language: excluded
        make_game_row("u5", "el", 0, 0),               # session_seen = 0: excluded
        make_game_row("u6", "perro", 1, 0),            # word not in the round: excluded
    ]
    store.save(pd.DataFrame(rows, columns=DATA_COLUMNS))
    return store


@pytest.fixture
def game_client(game_storage, monkeypatch, tmp_path):
    """A test client with a fixed word list and MIN_LEARNERS lowered to 1."""
    test_cache = DuoCache()
    test_cache.invalidate()
    monkeypatch.setattr(main, "storage", game_storage)
    monkeypatch.setattr(main, "cache", test_cache)
    monkeypatch.setattr(main, "SEED_CSV", str(tmp_path / "no_seed.csv"))
    monkeypatch.setattr(main, "WORD_PAIRS", dict(GAME_WORD_PAIRS))
    monkeypatch.setattr(main, "MIN_LEARNERS", 1)
    with TestClient(main.app) as test_client:
        yield test_client