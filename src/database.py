import sqlite3
from pathlib import Path


def get_connection(db_path):
    """Return a fresh connection with rows accessible by column name."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database(db_path):
    """Create the Duolingo Table if it does not exist."""

    connection = get_connection(db_path)

    sql_statement = """
    CREATE TABLE IF NOT EXISTS duo_table (
        id INTEGER PRIMARY KEY,
        p_recall TEXT,
        timestamp TIMESTAMP,
        delta,
        user_id,
        learning_language,
        ui_language,
        lexeme_id,
        lexeme_string,
        history_seen,
        history_correct,
        session_seen,
        session_correct
    )
    """

    try:
        connection.execute(sql_statement)
        connection.commit()
    finally:
        connection.close()


