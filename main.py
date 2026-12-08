import io
import logging
from pathlib import Path
from contextlib import asynccontextmanager
import pandas as pd
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
import os

from src import (
    DuoCache,
    DuoStorage,
    DuolingoDataResponse,
    DuolingoUploadInfo,
    HealthResponse,
    log_requests,
    setup_logging,
    RecallByDayOfWeekResponse
)

from src.storage import DATA_COLUMNS

from src import DuolingoProcessingReport, ProcessConfig
from data_pipeline import create_cleaning_report, process_data, validate_dataframe
import random
from pydantic import BaseModel


setup_logging(verbose=True)
logger = logging.getLogger(__name__)

SEED_CSV = os.getenv("DUO_SEED_CSV", "data/dataset.csv")
storage = DuoStorage(db_path=os.getenv("DUO_DB_PATH", "data/duo_data.db"))
cache = DuoCache()

WORD_PAIRS_CSV = os.getenv("DUO_WORD_PAIRS_CSV", "data/word_pairs.csv")
GAME_LANG = "es"
MIN_LEARNERS = 20  # don't report a percentile from too few learners

try:
    _pairs_df = pd.read_csv(WORD_PAIRS_CSV)
    WORD_PAIRS = dict(zip(_pairs_df["word"].str.strip().str.lower(),
                          _pairs_df["translation"].str.strip()))
except FileNotFoundError:
    WORD_PAIRS = {}
    logger.warning("Word pairs file not found: %s", WORD_PAIRS_CSV)


class GameAnswers(BaseModel):
    answers: dict[str, str]  # spanish word -> chosen english translation


@asynccontextmanager
async def lifespan(app: FastAPI):
    count = storage.count_data()
    exists = os.path.exists(SEED_CSV)
    logger.info("Lifespan startup: cwd=%s, seed=%s, exists=%s, rows=%d",
                os.getcwd(), SEED_CSV, exists, count)
    if count == 0 and exists:
        df = pd.read_csv(SEED_CSV)
        storage.save(df)
        logger.info("Seeded duo_data: rows=%d", len(df))
    yield


app = FastAPI(title="Duolingo Learning API", version="1.0.0", lifespan=lifespan)
app.middleware("http")(log_requests)


@app.get("/health", response_model=HealthResponse)
def health_check():
    """Return the application status and version."""
    return {"status": "ok", "version": app.version}


@app.post("/upload", response_model=DuolingoUploadInfo)
async def upload_data(file: UploadFile = File(...)):
    """Read a CSV upload and replace the stored Duolingo data."""

    suffix = Path(file.filename or "").suffix.lower()
    if suffix != ".csv":
        logger.warning(f"Unsupported file format: {suffix}")
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{suffix}'. Please upload a .csv file.")

    contents = await file.read()

    try:
        df = pd.read_csv(io.BytesIO(contents))
    except pd.errors.EmptyDataError:
        logger.warning(f"Empty CSV file: {file.filename}")
        raise HTTPException(status_code=400, detail="The CSV file is empty.")
    except pd.errors.ParserError:
        logger.warning(f"Could not parse CSV file: {file.filename}")
        raise HTTPException(status_code=400, detail="The file could not be parsed as a valid CSV.")
    except UnicodeDecodeError:
        logger.warning(f"Could not decode CSV file: {file.filename}")
        raise HTTPException(status_code=400, detail="The file could not be decoded. Please upload a UTF-8 encoded CSV file.")

    if sorted(df.columns) != sorted(DATA_COLUMNS):
        logger.warning(f"Invalid columns in {file.filename}: {list(df.columns)}")
        raise HTTPException(
            status_code=400,
            detail=f"CSV must contain exactly these columns: {DATA_COLUMNS}")

    if df.empty:
        logger.warning(f"No data rows in {file.filename}")
        raise HTTPException(status_code=400, detail="The CSV file has no data rows.")

    df = df[DATA_COLUMNS]

    storage.save(df)
    cache.invalidate()
    logger.info(f"Uploaded Duolingo data: filename={file.filename}, rows={len(df)}")

    return {
        "filename": file.filename,
        "rows": len(df),
        "columns": len(df.columns),
        "column_names": list(df.columns),
    }

@app.post("/data/process", response_model=DuolingoProcessingReport)
def process_stored_data(config: ProcessConfig):
    """Validate and clean the stored data using the data_pipeline functions."""
    df = storage.get()
    if df.empty:
        logger.warning("Cannot process: no data stored")
        raise HTTPException(status_code=400, detail="No data is stored. Upload a CSV first.")

    config_dict = config.model_dump()
    validation = config_dict["validation"]
    if config_dict["processing"]["missing"]["axis"] != "rows":
        raise HTTPException(status_code=400, detail="Missing values can only be dropped by rows.")

    missing_numeric = [c for c in validation["numeric_columns"] if c not in df.columns]
    if missing_numeric:
        logger.warning(f"Missing numeric columns: {missing_numeric}")
        raise HTTPException(status_code=400, detail=f"Missing required numeric columns: {missing_numeric}")

    rows_before_validation = len(df)
    try:
        validated_df = validate_dataframe(
            df,
            validation["required_columns"],
            validation["numeric_columns"],
        )
        validation_removed = rows_before_validation - len(validated_df)
        validated_copy = validated_df.copy()
        processed_df = process_data(validated_df, config_dict)
        report = create_cleaning_report(validated_copy, processed_df)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    storage.save(processed_df)
    cache.invalidate()
    logger.info(
        f"Processed data: validation_removed={validation_removed}, "
        f"rows_before={report['rows_before']}, rows_after={report['rows_after']}"
    )
    return {
        "validation_rows_removed": validation_removed,
        "cleaning_report": report,
    }


@app.get("/data", response_model=DuolingoDataResponse)
def get_data(limit: int = Query(default=100, ge=1, le=1000)):
    """Return up to limit stored rows and the total row count."""

    # Caching
    key = cache.make_key("data", limit=limit)
    cached = cache.get(key)
    if cached is not None:
        logger.info(f"Retrieved data: returned_rows={len(cached.get('data'))} | total_rows={cached.get('total_rows')}")
        return cached

    data = storage.select_columns(DATA_COLUMNS, limit)
    total_rows = storage.count_data()
    logger.info(f"Retrieved data: returned_rows={len(data)}, total_rows={total_rows}")

    response = {"data": data, "total_rows": total_rows}
    cache.set(key, response)
    return response


@app.get("/data/search", response_model=list[dict])
def search_data(
    lang: str = Query(
        ...,
        description="Learning language code",
        json_schema_extra={"enum": ["de", "en", "es", "fr", "it", "pt"]},
    ),
    columns: list[str] = Query(default=["lexeme_string", "p_recall"]),
    limit: int = Query(default=100, ge=1, le=1000),
):
    """Return selected columns for rows in one learning language."""

    # Caching
    key = cache.make_key("search", lang=lang, columns=columns, limit=limit)
    cached = cache.get(key)

    if cached is not None:
        logger.info(f"Searched data: lang={lang}, columns={columns}, returned_rows={len(cached)}")
        return cached
    try:
        results = storage.query_data(columns, lang, limit)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    logger.info(f"Searched data: lang={lang}, columns={columns}, returned_rows={len(results)}")
    cache.set(key, results)
    return results

@app.get("/stats/recall-by-day-of-week", response_model=RecallByDayOfWeekResponse)
def recall_by_day_of_week():
    """Mean recall by day of week, per learning language and overall."""

    # Caching
    key = cache.make_key("recall-by-day-of-week")
    cached = cache.get(key)
    if cached is not None:
        return cached

    if storage.count_data() == 0:
        raise HTTPException(status_code=404, detail="No data is stored. Upload a CSV first.")

    result = storage.recall_by_day_of_week()
    cache.set(key, result)
    logger.info(f"Computed recall by DOW: lang_rows={len(result['by_language'])}")
    return result


@app.get("/languages/recall-by-practice", response_model=list[dict])
def get_recall_by_practice(
    lang: str = Query(
        ...,
        description="Learning language code",
        json_schema_extra={"enum": ["de", "en", "es", "fr", "it", "pt"]},
    ),
):
    """Average recall grouped by how many times the word was practiced before."""
    key = cache.make_key("recall-by-practice", lang=lang)
    cached = cache.get(key)
    if cached is not None:
        return cached

    results = storage.recall_by_practice(lang)
    if not results:
        logger.warning(f"Language not found: {lang}")
        raise HTTPException(status_code=404, detail=f"Language '{lang}' not found")
    logger.info(f"Retrieved recall by practice: lang={lang}, buckets={len(results)}")
    cache.set(key, results)
    return results

@app.get("/data/stats", response_model=dict)
def get_language_stats(
    lang: str = Query(
        ...,
        description="Learning language code",
        json_schema_extra={"enum": ["de", "en", "es", "fr", "it", "pt"]},
    ),
):
    # Caching
    key = cache.make_key("data/stats", lang=lang)
    cached = cache.get(key)
    
    if cached is not None:
        return cached
    # Query if Miss
    try:
        stats = storage.query_stats(lang)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    logger.info("Stats: lang=%s, record_count=%d", lang, stats["record_count"])
    cache.set(key, stats)
    return stats


@app.get("/languages/accuracy-by-interface", response_model=list[dict])
def get_accuracy_by_interface(
    lang: str = Query(
        ...,
        description="Learning language code",
        json_schema_extra={"enum": ["de", "en", "es", "fr", "it", "pt"]},
    ),
):
    """Return historical and session accuracy and counts by interface language."""
    key = cache.make_key("accuracy-by-interface", lang=lang)
    cached = cache.get(key)
    if cached is not None:
        return cached

    results = storage.accuracy_by_interface(lang)
    cache.set(key, results)
    logger.info("Retrieved interface accuracy: lang=%s, groups=%d", lang, len(results))
    return results


def check_language(lang):
    """Raise a 404 if there are no rows for this learning language."""
    if not storage.query_data(["learning_language"], lang, 1):
        logger.warning(f"Language not found: {lang}")
        raise HTTPException(status_code=404, detail=f"Language '{lang}' not found")

@app.get("/languages/words", response_model=list[dict])
def get_words(
    lang: str = Query(
        ...,
        description="Learning language code",
        json_schema_extra={"enum": ["de", "en", "es", "fr", "it", "pt"]},
    ),
    limit: int = Query(default=10, ge=1, le=100),
    min_records: int = Query(default=20, ge=1),
    order: str = Query(default="asc", pattern="^(asc|desc)$"),
):
    """Words ranked by average recall: asc = hardest first, desc = easiest first."""
    key = cache.make_key("words", lang=lang, limit=limit, min_records=min_records, order=order)
    cached = cache.get(key)
    if cached is not None:
        logger.info(f"Retrieved words from cache: lang={lang}, order={order}")
        return cached

    check_language(lang)
    results = storage.word_recall(lang, limit, min_records, order)
    cache.set(key, results)
    logger.info(f"Retrieved words: lang={lang}, order={order}, returned_rows={len(results)}")
    return results

@app.get("/languages/recall-by-time", response_model=list[dict])
def get_recall_by_time(
    lang: str = Query(
        ...,
        description="Learning language code",
        json_schema_extra={"enum": ["de", "en", "es", "fr", "it", "pt"]},
    ),
):
    """Average recall grouped by time since the word was last practiced."""
    key = cache.make_key("recall_by_time", lang=lang)
    cached = cache.get(key)
    if cached is not None:
        logger.info(f"Retrieved recall by time from cache: lang={lang}")
        return cached

    check_language(lang)
    results = storage.recall_by_time(lang)
    cache.set(key, results)
    logger.info(f"Retrieved recall by time: lang={lang}, buckets={len(results)}")
    return results

@app.get("/game/words", response_model=list[dict])
def get_game_words(n: int = Query(default=5, ge=2, le=20)):
    """Return n random Spanish-English pairs for one matching round."""
    if not WORD_PAIRS:
        raise HTTPException(status_code=503, detail="Word list is not available.")
    words = random.sample(list(WORD_PAIRS), k=min(n, len(WORD_PAIRS)))
    return [{"word": w, "translation": WORD_PAIRS[w]} for w in words]


@app.post("/game/score", response_model=dict)
def score_game(payload: GameAnswers):
    """Grade a round and compare the score with Duolingo learners on the same words."""
    words = [w.strip().lower() for w in payload.answers]
    unknown = [w for w in words if w not in WORD_PAIRS]
    if not words or unknown:
        raise HTTPException(status_code=400, detail=f"Unknown words: {unknown}")

    results = []
    for word, chosen in payload.answers.items():
        key = word.strip().lower()
        correct_answer = WORD_PAIRS[key]
        results.append({
            "word": key,
            "your_answer": chosen,
            "correct_answer": correct_answer,
            "correct": chosen.strip().lower() == correct_answer.lower(),
        })

    correct = sum(r["correct"] for r in results)
    score = correct / len(results)

    accuracies = storage.learner_accuracies(GAME_LANG, words)
    if len(accuracies) >= MIN_LEARNERS:
        percentile = sum(acc < score for acc in accuracies) / len(accuracies)
    else:
        percentile = None

    logger.info("Game scored: correct=%d/%d, learners=%d, percentile=%s",
                correct, len(results), len(accuracies), percentile)
    return {
        "correct": correct,
        "total": len(results),
        "score": score,
        "percentile": percentile,
        "learners_compared": len(accuracies),
        "results": results,
    }