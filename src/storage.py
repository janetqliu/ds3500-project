import logging
import sqlite3

import pandas as pd

from .database import get_connection, initialize_database

logger = logging.getLogger(__name__)
DATA_COLUMNS = ["p_recall", "timestamp", "delta", "user_id", "learning_language",
                "ui_language", "lexeme_id", "lexeme_string", "history_seen", "history_correct",
                "session_seen", "session_correct"]

class DuolingoStorage:
    def __init__(self, db_path="data/duoling_data.db"):
        self.db_path = db_path
        initialize_database(self.db_path)

    def save(self, df):
        """Replace all movie rows in one transaction."""
        clean = df.astype(object).where(pd.notna(df), None)
        rows = clean[DATA_COLUMNS].itertuples(index=False, name=None)
        # DELETE the old rows, then INSERT all rows from df.

        connection = get_connection(self.db_path)

        sql_statement_del = "DELETE FROM duoling_data"
        sql_statement_insert = "INSERT INTO duoling_data (title, release_year, rating, genre) VALUES (?, ?, ?, ?)"

        try:
            connection.execute(sql_statement_del)
            connection.executemany(sql_statement_insert, rows)
            connection.commit()
            logger.debug("Stored duoling_data in SQLite: rows=%d", len(df))
        except sqlite3.Error:
            connection.rollback()
            raise
        finally:
            # Commit only after all inserts succeed; roll back on SQLite errors.
            # Close the connection in finally. Log the saved row count at DEBUG.
            connection.close()

    def get(self):
        """Return the four movie columns as a DataFrame, ordered by id."""
        connection = get_connection(self.db_path)
        try:
            fields = ", ".join(DATA_COLUMNS)
            rows = connection.execute(f"SELECT {fields} FROM duoling_data ORDER BY id").fetchall()
            return pd.DataFrame(rows, columns=DATA_COLUMNS)
        finally:
            connection.close()

    def select_columns(self, columns, limit=5):
        """Return id plus the requested movie columns, ordered by id."""
        if not columns:
            logger.error("Select at least one column")
            raise ValueError("Select at least one column")

        for column in columns:
            if column not in DATA_COLUMNS:
                logger.error(f"Unsupported column: {column}")
                raise ValueError(f"Unsupported column: {column}")

        selected_columns = ", ".join(["id"] + columns)
        connection = get_connection(self.db_path)
        try:
            rows = connection.execute(f'SELECT {selected_columns} FROM duoling_data ORDER BY id LIMIT ?',
                               (limit,)).fetchall()
            # Use a placeholder for limit; fetch the rows.
            # Return a list of dictionaries and log at DEBUG.
            logger.debug("Selected data: columns=%s, returned_rows=%d", columns, len(rows))
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def count_data(self):
        """Return the number of stored duolingo data rows using SQL COUNT(*)."""
        connection = get_connection(self.db_path)
        sql_statement = "SELECT COUNT(*) FROM duoling_data"
        try:
            count = connection.execute(sql_statement).fetchone()[0]
            return count
        finally:
            connection.close()

    def query_data(self, columns, min_rating, limit):
        """Return selected fields from matching duoling_data using SQL."""
        # TODO: validate columns as in select_columns().
        if not columns:
            logger.error("Select at least one column")
            raise ValueError("Select at least one column")

        for column in columns:
            if column not in DATA_COLUMNS:
                logger.error(f"Unsupported column: {column}")
                raise ValueError(f"Unsupported column: {column}")

        # SELECT id plus those columns and filter by minimum rating.
        connection = get_connection(self.db_path)
        selected_columns = ", ".join(["id"] + columns)
        # Sort by rating DESC then id ASC, and apply limit.
        sql_statement = (f"SELECT {selected_columns} FROM duoling_data "
                         "WHERE rating >= ? "
                         "ORDER BY rating DESC, id ASC "
                         "LIMIT ?")
        try:
            rows = connection.execute(sql_statement, (min_rating, limit)).fetchall()
            logger.debug("Queried duoling_data: columns=%s, returned_rows=%d", columns, len(rows))
            return [dict(row) for row in rows]
        finally:
            connection.close()
