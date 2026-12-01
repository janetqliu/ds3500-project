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
    CREATE TABLE IF NOT EXISTS duo_data (
        id INTEGER PRIMARY KEY,
        p_recall REAL,
        timestamp INTEGER,
        delta INTEGER,
        user_id TEXT,
        learning_language TEXT,
        ui_language TEXT,
        lexeme_id TEXT,
        lexeme_string TEXT,
        history_seen INTEGER,
        history_correct INTEGER,
        session_seen INTEGER,
        session_correct INTEGER
    )
    """

    try:
        connection.execute(sql_statement)
        connection.commit()
    finally:
        connection.close()


