def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_upload(uploaded_data):
    assert uploaded_data["rows"] == 9


def test_process_removes_duplicate_and_missing(client, uploaded_data, processing_body):
    response = client.post("/data/process", json=processing_body)
    assert response.status_code == 200
    report = response.json()["cleaning_report"]
    assert report["rows_before"] == 9
    assert report["rows_after"] == 7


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