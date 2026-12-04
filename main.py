import io
import logging
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Query, UploadFile

from src import (
    DuoCache,
    DuoStorage,
    DuolingoDataResponse,
    DuolingoUploadInfo,
    HealthResponse,
    log_requests,
    setup_logging,
)
from src.storage import DATA_COLUMNS

from src import DuolingoProcessingReport, ProcessConfig
from data_pipeline import create_cleaning_report, process_data, validate_dataframe

setup_logging(verbose=True)
logger = logging.getLogger(__name__)

app = FastAPI(title="Duolingo Learning API", version="1.0.0")
app.middleware("http")(log_requests)
storage = DuoStorage()
cache = DuoCache()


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


@app.get("/data", response_model=DuolingoDataResponse)
def get_data(limit: int = Query(default=100, ge=1, le=1000)):
    """Return up to limit stored rows and the total row count."""
    # TODO: implement caching after DuoCache keys are udated to include limit parameter

    data = storage.select_columns(DATA_COLUMNS, limit)
    total_rows = storage.count_data()
    logger.info(f"Retrieved data: returned_rows={len(data)}, total_rows={total_rows}")
    return {"data": data, "total_rows": total_rows}


@app.get("/data/search", response_model=list[dict])
def search_data(
    lang: str = Query(..., description="Learning language code, e.g. es, fr, de"),
    columns: list[str] = Query(default=["lexeme_string", "p_recall"]),
    limit: int = Query(default=100, ge=1, le=1000),
):
    """Return selected columns for rows in one learning language."""
    try:
        results = storage.query_data(columns, lang, limit)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    logger.info(f"Searched data: lang={lang}, columns={columns}, returned_rows={len(results)}")
    return results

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

def check_language(lang):
    """Raise a 404 if there are no rows for this learning language."""
    if not storage.query_data(["learning_language"], lang, 1):
        logger.warning(f"Language not found: {lang}")
        raise HTTPException(status_code=404, detail=f"Language '{lang}' not found")


@app.get("/languages", response_model=list[dict])
def get_languages():
    """Record count, learner count, and average recall for each learning language."""
    # TODO: add caching once the cache PR is merged
    results = storage.language_summary()
    logger.info(f"Retrieved language summary: languages={len(results)}")
    return results


@app.get("/languages/{lang}/stats", response_model=dict)
def get_language_stats(lang: str):
    """Summary numbers for one learning language."""
    check_language(lang)
    # TODO: add caching once the cache PR is merged
    result = storage.language_stats(lang)
    logger.info(f"Retrieved language stats: lang={lang}")
    return result


@app.get("/languages/{lang}/words", response_model=list[dict])
def get_words(
    lang: str,
    limit: int = Query(default=10, ge=1, le=100),
    min_records: int = Query(default=20, ge=1),
    order: str = Query(default="asc", pattern="^(asc|desc)$"),
):
    """Words ranked by average recall: asc = hardest first, desc = easiest first."""
    check_language(lang)
    # TODO: add caching once the cache PR is merged
    results = storage.word_recall(lang, limit, min_records, order)
    logger.info(f"Retrieved words: lang={lang}, order={order}, returned_rows={len(results)}")
    return results


@app.get("/languages/{lang}/recall-by-time", response_model=list[dict])
def get_recall_by_time(lang: str):
    """Average recall grouped by time since the word was last practiced."""
    check_language(lang)
    # TODO: add caching once the cache PR is merged
    results = storage.recall_by_time(lang)
    logger.info(f"Retrieved recall by time: lang={lang}, buckets={len(results)}")
    return results