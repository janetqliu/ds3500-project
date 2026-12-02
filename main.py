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