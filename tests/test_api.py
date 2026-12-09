import pandas as pd
import pytest
import main
from conftest import GAME_WORD_PAIRS
from src.storage import DATA_COLUMNS

ALL_DAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}


# ---------- /health and middleware ----------

def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_responses_include_request_id(client):
    response = client.get("/health")
    assert len(response.headers["X-Request-ID"]) == 8


# ---------- /upload ----------

def test_upload(uploaded_data):
    assert uploaded_data["rows"] == 9
    assert uploaded_data["columns"] == len(DATA_COLUMNS)
    assert uploaded_data["column_names"] == DATA_COLUMNS


def test_upload_accepts_reordered_columns(upload, sample_df):
    response = upload(sample_df[DATA_COLUMNS[::-1]])
    assert response.status_code == 200
    assert response.json()["column_names"] == DATA_COLUMNS


def test_upload_rejects_non_csv(upload, sample_txt_bytes):
    response = upload(sample_txt_bytes, filename="sample.txt", content_type="text/plain")
    assert response.status_code == 400
    assert "Unsupported file format" in response.json()["detail"]


def test_upload_rejects_empty_csv(upload, empty_csv_bytes):
    response = upload(empty_csv_bytes)
    assert response.status_code == 400
    assert "empty" in response.json()["detail"]


def test_upload_rejects_wrong_columns(upload, wrong_columns_csv_bytes):
    response = upload(wrong_columns_csv_bytes)
    assert response.status_code == 400
    assert "exactly these columns" in response.json()["detail"]


def test_upload_rejects_header_only_csv(upload, header_only_csv_bytes):
    response = upload(header_only_csv_bytes)
    assert response.status_code == 400
    assert "no data rows" in response.json()["detail"]


# ---------- /data ----------

def test_get_data_empty_store(client):
    assert client.get("/data").json() == {"data": [], "total_rows": 0}


def test_get_data_returns_all_rows(client, uploaded_data):
    body = client.get("/data").json()
    assert body["total_rows"] == 9
    assert len(body["data"]) == 9


def test_get_data_respects_limit(client, uploaded_data):
    body = client.get("/data", params={"limit": 3}).json()
    assert len(body["data"]) == 3
    assert body["total_rows"] == 9
    assert set(body["data"][0]) == {"id", *DATA_COLUMNS}


@pytest.mark.parametrize("limit", [0, 1001])
def test_get_data_rejects_out_of_range_limit(client, limit):
    assert client.get("/data", params={"limit": limit}).status_code == 422


def test_get_data_is_cached_until_next_upload(client, upload, test_storage, uploaded_data, sample_df):
    assert client.get("/data").json()["total_rows"] == 9

    # Change the database behind the API's back: the cached response is still served
    test_storage.save(sample_df.head(2))
    assert client.get("/data").json()["total_rows"] == 9

    # A real upload invalidates the cache
    upload(sample_df.head(2))
    assert client.get("/data").json()["total_rows"] == 2


# ---------- /data/search ----------

def test_search_filters_by_language(client, uploaded_data):
    rows = client.get("/data/search", params={"lang": "es"}).json()
    assert len(rows) == 5
    assert all(set(row) == {"id", "lexeme_string", "p_recall"} for row in rows)


def test_search_custom_columns_and_limit(client, uploaded_data):
    params = {"lang": "fr", "columns": ["user_id", "delta"], "limit": 1}
    rows = client.get("/data/search", params=params).json()
    assert rows == [{"id": 3, "user_id": "u2", "delta": 7200}]


def test_search_rejects_unknown_column(client, uploaded_data):
    response = client.get("/data/search", params={"lang": "es", "columns": ["not_a_column"]})
    assert response.status_code == 400
    assert "Unsupported column" in response.json()["detail"]


def test_search_requires_lang(client):
    assert client.get("/data/search").status_code == 422


def test_search_unknown_language_returns_empty(client, uploaded_data):
    response = client.get("/data/search", params={"lang": "xx"})
    assert response.status_code == 200
    assert response.json() == []


# ---------- /stats/recall-by-day-of-week ----------

def test_recall_by_dow_requires_data(client):
    response = client.get("/stats/recall-by-day-of-week")
    assert response.status_code == 404


def test_recall_by_dow_overall(client, uploaded_data):
    body = client.get("/stats/recall-by-day-of-week").json()
    overall = {row["day_of_week"]: row for row in body["overall"]}

    assert set(overall) == ALL_DAYS
    assert sum(row["n_obs"] for row in overall.values()) == 9
    assert overall["Friday"]["n_obs"] == 2          # original row + its duplicate
    assert overall["Saturday"]["mean_recall"] == 0.5
    # AVG skips the missing p_recall, but COUNT(*) still counts that row
    assert overall["Thursday"] == {"day_of_week": "Thursday", "mean_recall": 1.0, "n_obs": 2}


def test_recall_by_dow_per_language(client, uploaded_data):
    body = client.get("/stats/recall-by-day-of-week").json()
    by_lang = {(row["learning_language"], row["day_of_week"]): row for row in body["by_language"]}

    assert len(by_lang) == 7
    assert by_lang[("fr", "Monday")]["mean_recall"] == 0.75
    assert by_lang[("de", "Wednesday")]["mean_recall"] == 0.0
    assert ("es", "Monday") not in by_lang


# ---------- /data/process ----------

def test_process_removes_duplicate_and_missing(client, uploaded_data, processing_body):
    response = client.post("/data/process", json=processing_body)
    assert response.status_code == 200
    body = response.json()
    assert body["validation_rows_removed"] == 0
    assert body["cleaning_report"]["rows_before"] == 9
    assert body["cleaning_report"]["rows_after"] == 7


def test_process_saves_cleaned_data_and_clears_cache(client, uploaded_data, processing_body):
    assert client.get("/data").json()["total_rows"] == 9  # warm the cache
    client.post("/data/process", json=processing_body)
    assert client.get("/data").json()["total_rows"] == 7


def test_process_removes_outliers(client, upload, sample_df, processing_body):
    outlier = sample_df.iloc[[0]].assign(lexeme_id="lx99", history_seen=500, history_correct=400)
    upload(pd.concat([sample_df, outlier], ignore_index=True))

    report = client.post("/data/process", json=processing_body).json()["cleaning_report"]
    assert report["rows_before"] == 10
    assert report["rows_after"] == 7  # duplicate, missing value, and outlier removed


def test_process_requires_data(client, processing_body):
    response = client.post("/data/process", json=processing_body)
    assert response.status_code == 400
    assert "No data is stored" in response.json()["detail"]


def test_process_rejects_column_axis(client, uploaded_data, processing_body):
    processing_body["processing"]["missing"]["axis"] = "columns"
    response = client.post("/data/process", json=processing_body)
    assert response.status_code == 400


def test_process_rejects_missing_numeric_column(client, uploaded_data, processing_body):
    processing_body["validation"]["numeric_columns"] = ["not_a_column"]
    response = client.post("/data/process", json=processing_body)
    assert response.status_code == 400
    assert "Missing required numeric columns" in response.json()["detail"]


def test_process_rejects_missing_required_column(client, uploaded_data, processing_body):
    processing_body["validation"]["required_columns"] = DATA_COLUMNS + ["not_a_column"]
    response = client.post("/data/process", json=processing_body)
    assert response.status_code == 400
    assert "Missing required columns" in response.json()["detail"]


def test_process_rejects_unknown_outlier_method(client, uploaded_data, processing_body):
    processing_body["processing"]["outliers"]["method"] = "median"
    response = client.post("/data/process", json=processing_body)
    assert response.status_code == 400


# ---------- /languages/recall-by-practice ----------

def test_recall_by_practice_endpoint(client, uploaded_data):
    response = client.get("/languages/recall-by-practice", params={"lang": "es"})
    assert response.status_code == 200
    assert response.json() == [
        {"times_seen": "2-3", "records": 3, "avg_recall": 1.0},
        {"times_seen": "4-7", "records": 2, "avg_recall": 0.75},
    ]


def test_recall_by_practice_endpoint_unknown_language(client, uploaded_data):
    response = client.get("/languages/recall-by-practice", params={"lang": "xx"})
    assert response.status_code == 404


def test_recall_by_practice_endpoint_requires_lang(client):
    assert client.get("/languages/recall-by-practice").status_code == 422


# ---------- /data/stats ----------

def test_stats_for_language(client, uploaded_data):
    stats = client.get("/data/stats", params={"lang": "es"}).json()
    assert stats["language"] == "es"
    assert stats["record_count"] == 5
    assert stats["historical_accuracy"] == pytest.approx(13 / 15)
    assert stats["session_accuracy"] == pytest.approx(5 / 6)


def test_stats_unknown_language(client, uploaded_data):
    stats = client.get("/data/stats", params={"lang": "xx"}).json()
    assert stats == {
        "language": "xx",
        "record_count": 0,
        "historical_accuracy": None,
        "session_accuracy": None,
    }


# ---------- /languages/accuracy-by-interface ----------

def test_accuracy_by_interface_groups_english_practice(client, upload, sample_df):
    rows = sample_df.head(4).assign(
        learning_language=["en", "en", "en", "fr"],
        ui_language=["es", "es", "pt", "es"],
    )
    assert upload(rows).status_code == 200

    response = client.get("/languages/accuracy-by-interface", params={"lang": "en"})
    assert response.status_code == 200
    groups = {row["ui_language"]: row for row in response.json()}
    assert set(groups) == {"es", "pt"}
    assert groups["es"] == {
        "ui_language": "es",
        "historical_accuracy": pytest.approx(6 / 7),
        "session_accuracy": pytest.approx(2 / 3),
        "historical_attempts": 7,
        "historical_learners": 1,
        "attempts": 3,
        "learners": 1,
    }
    assert groups["pt"]["historical_accuracy"] == 1.0
    assert groups["pt"]["session_accuracy"] == 1.0


def test_accuracy_by_interface_validates_each_metric(client, upload, sample_df):
    rows = sample_df.head(4).assign(
        learning_language="en",
        ui_language=["es", "pt", "fr", ""],
        history_correct=[2, 6, 4, 6],
        session_seen=[0, 2, 0, 4],
        session_correct=[0, 1, 0, 3],
    )
    assert upload(rows).status_code == 200

    response = client.get("/languages/accuracy-by-interface", params={"lang": "en"})
    assert response.status_code == 200
    groups = {row["ui_language"]: row for row in response.json()}
    assert set(groups) == {"es", "pt"}
    assert groups["es"]["historical_accuracy"] == 1.0
    assert groups["es"]["session_accuracy"] is None
    assert groups["es"]["attempts"] == groups["es"]["learners"] == 0
    assert groups["pt"]["session_accuracy"] == 0.5
    assert groups["pt"]["historical_accuracy"] is None
    assert groups["pt"]["historical_attempts"] == groups["pt"]["historical_learners"] == 0


# ---------- /languages/words and /languages/recall-by-time ----------

def test_words_and_recall_by_time_unknown_language(word_client):
    """A language with no data gives a 404."""
    assert word_client.get("/languages/words", params={"lang": "xx"}).status_code == 404
    assert word_client.get("/languages/recall-by-time", params={"lang": "xx"}).status_code == 404


def test_words_rejects_invalid_order(word_client):
    """order must be asc or desc."""
    response = word_client.get("/languages/words", params={"lang": "es", "order": "banana"})
    assert response.status_code == 422


def test_words_cached_with_all_params(word_client, word_storage):
    """Repeat requests reuse the cached response; a different parameter is a new cache key."""
    params = {"lang": "es", "limit": 10, "min_records": 2, "order": "asc"}
    first = word_client.get("/languages/words", params=params).json()
    assert len(first) == 2

    word_storage.save(word_storage.get().head(1))

    assert word_client.get("/languages/words", params=params).json() == first

    assert word_client.get("/languages/words", params={**params, "limit": 5}).json() == []


# ---------- storage-level tests ----------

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


def test_recall_by_day_of_week_storage(storage):
    """All fixture rows share one timestamp (a Thursday in UTC)."""
    result = storage.recall_by_day_of_week()
    assert result["overall"] == [
        {"day_of_week": "Thursday", "mean_recall": pytest.approx(0.68), "n_obs": 5}
    ]


def test_word_recall_hardest_first_skips_rare_words(word_storage):
    """Hardest words come first; casa has only 1 row so min_records=2 leaves it out."""
    assert word_storage.word_recall("es", limit=10, min_records=2, order="asc") == [
        {"word": "gato", "avg_recall": 0.3, "records": 2},
        {"word": "perro", "avg_recall": 1.0, "records": 2},
    ]


def test_word_recall_easiest_first(word_storage):
    """order='desc' flips the ranking."""
    results = word_storage.word_recall("es", limit=10, min_records=2, order="desc")
    assert [r["word"] for r in results] == ["perro", "gato"]


def test_recall_by_time_buckets_in_order(word_storage):
    """Rows are grouped by time since practice, shortest first."""
    assert word_storage.recall_by_time("es") == [
        {"time_since_practice": "under 1 day", "avg_recall": 0.567, "records": 3},
        {"time_since_practice": "1-7 days", "avg_recall": 0.4, "records": 1},
        {"time_since_practice": "1 month+", "avg_recall": 1.0, "records": 1},
    ]

# ---------- word game ----------

def test_learner_accuracies_per_user(game_storage):
    """One accuracy per learner, pooled across the round's words; other languages,
    unseen sessions, and words outside the round are left out."""
    accuracies = game_storage.learner_accuracies("es", ["el", "agua", "gato"])
    assert sorted(accuracies) == [0.0, 0.5, 1.0]


def test_learner_accuracies_no_words(game_storage):
    assert game_storage.learner_accuracies("es", []) == []


def test_game_words_returns_n_pairs(game_client):
    pairs = game_client.get("/game/words", params={"n": 3}).json()
    assert len(pairs) == 3
    assert len({p["word"] for p in pairs}) == 3
    assert all(GAME_WORD_PAIRS[p["word"]] == p["translation"] for p in pairs)


@pytest.mark.parametrize("n", [1, 21])
def test_game_words_rejects_out_of_range_n(game_client, n):
    assert game_client.get("/game/words", params={"n": n}).status_code == 422


def test_game_words_without_word_list(game_client, monkeypatch):
    monkeypatch.setattr(main, "WORD_PAIRS", {})
    assert game_client.get("/game/words").status_code == 503


def test_game_score_grades_and_computes_percentile(game_client):
    """2/3 correct beats u2 (0.5) and u3 (0.0) but not u1 (1.0)."""
    answers = {"el": "the", "agua": "water", "gato": "dog"}
    body = game_client.post("/game/score", json={"answers": answers}).json()

    assert body["correct"] == 2
    assert body["total"] == 3
    assert body["score"] == pytest.approx(2 / 3)
    assert body["learners_compared"] == 3
    assert body["percentile"] == pytest.approx(2 / 3)

    results = {r["word"]: r for r in body["results"]}
    assert results["gato"] == {"word": "gato", "your_answer": "dog",
                               "correct_answer": "cat", "correct": False}
    assert results["el"]["correct"] and results["agua"]["correct"]


def test_game_score_is_case_insensitive_and_ties_dont_count(game_client):
    """'El' / 'THE' still matches. A perfect score only beats u2, since u1's 1.0 is a tie."""
    body = game_client.post("/game/score", json={"answers": {"El": "THE"}}).json()
    assert body["correct"] == 1
    assert body["learners_compared"] == 2       # u1 and u2 practiced "el"
    assert body["percentile"] == pytest.approx(0.5)


def test_game_score_too_few_learners(game_client, monkeypatch):
    monkeypatch.setattr(main, "MIN_LEARNERS", 10)
    body = game_client.post("/game/score",
                            json={"answers": {"el": "the", "agua": "water"}}).json()
    assert body["percentile"] is None
    assert body["learners_compared"] == 3


def test_game_score_rejects_unknown_word(game_client):
    response = game_client.post("/game/score", json={"answers": {"banana": "banana"}})
    assert response.status_code == 400
    assert "Unknown words" in response.json()["detail"]


def test_game_score_rejects_empty_answers(game_client):
    assert game_client.post("/game/score", json={"answers": {}}).status_code == 400


def test_game_score_requires_answers_field(game_client):
    assert game_client.post("/game/score", json={}).status_code == 422