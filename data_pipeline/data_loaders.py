from pathlib import Path
import logging
import pandas as pd


# Do not call logging.basicConfig() here.
# Use the logging configuration from Part 1.
logger = logging.getLogger(__name__)


def load_csv(filepath: Path) -> pd.DataFrame:
    """Load a CSV file into a DataFrame."""
    df = pd.read_csv(filepath)
    logger.info(f"Loaded CSV file: {filepath} ({len(df)} rows)")
    return df



def load_data(filepath: str):
    """Load a CSV file."""
    path = Path(filepath)
    ext = path.suffix.lower()
    if ext == ".csv":
        return load_csv(path)
    logger.error(f"Unsupported file format: {ext}")
    raise ValueError(f"Unsupported file format: {ext}")