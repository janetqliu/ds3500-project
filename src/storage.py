import logging
import sqlite3

import pandas as pd

from .database import get_connection, initialize_database

logger = logging.getLogger(__name__)
DATA_COLUMNS = ["p_recall", "timestamp", "delta", "user_id", "learning_language",
                "ui_language", "lexeme_id", "lexeme_string", "history_seen", "history_correct",
                "session_seen", "session_correct"]
DOW_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday",
             "Thursday", "Friday", "Saturday"] 


class DuoStorage:
    def __init__(self, db_path="data/duo_data.db"):
        self.db_path = db_path
        initialize_database(self.db_path)

    def save(self, df):
        """Replace all duolingo rows in one transaction."""
        clean = df.astype(object).where(pd.notna(df), None)
        rows = clean[DATA_COLUMNS].itertuples(index=False, name=None)
        # DELETE the old rows, then INSERT all rows from df.

        connection = get_connection(self.db_path)

        sql_statement_del = "DELETE FROM duo_data"
        sql_statement_insert = """
                               INSERT INTO duo_data (p_recall, timestamp, delta, user_id, learning_language, \
                                                     ui_language, lexeme_id, lexeme_string, history_seen, \
                                                     history_correct, session_seen, session_correct) \
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) \
                               """

        try:
            connection.execute(sql_statement_del)
            connection.executemany(sql_statement_insert, rows)
            connection.commit()
            logger.debug("Stored duo_data in SQLite: rows=%d", len(df))
        except sqlite3.Error:
            connection.rollback()
            raise
        finally:
            # Commit only after all inserts succeed; roll back on SQLite errors.
            # Close the connection in finally. Log the saved row count at DEBUG.
            connection.close()

    def get(self):
        """Return the duolingo columns as a DataFrame, ordered by id."""
        connection = get_connection(self.db_path)
        try:
            fields = ", ".join(DATA_COLUMNS)
            rows = connection.execute(f"SELECT {fields} FROM duo_data ORDER BY id").fetchall()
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
            rows = connection.execute(f'SELECT {selected_columns} FROM duo_data ORDER BY id LIMIT ?',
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
        sql_statement = "SELECT COUNT(*) FROM duo_data"
        try:
            count = connection.execute(sql_statement).fetchone()[0]
            return count
        finally:
            connection.close()

    def query_data(self, columns, lang, limit):
        """Return selected fields from matching duolingo_data using SQL."""
        # TODO: validate columns as in select_columns().
        if not columns:
            logger.error("Select at least one column")
            raise ValueError("Select at least one column")

        for column in columns:
            if column not in DATA_COLUMNS:
                logger.error(f"Unsupported column: {column}")
                raise ValueError(f"Unsupported column: {column}")

        # SELECT id plus those columns and filter by language.
        connection = get_connection(self.db_path)
        selected_columns = ", ".join(["id"] + columns)
        # Sort by rating DESC then id ASC, and apply limit.
        sql_statement = (f"SELECT {selected_columns} FROM duo_data "
                         "WHERE learning_language = ? "
                         "ORDER BY id ASC "
                         "LIMIT ?")
        try:
            rows = connection.execute(sql_statement, (lang, limit)).fetchall()
            logger.debug("Queried duo_data: columns=%s, returned_rows=%d", columns, len(rows))
            return [dict(row) for row in rows]
        finally:
            connection.close()
            
    def recall_by_practice(self, lang):
        """Average recall grouped by how many times the word was seen before, for one language."""
        # group rows by how many tiems the learner had seen the word before
        sql_statement = """
            SELECT
                CASE
                    WHEN history_seen <= 1 THEN '1'
                    WHEN history_seen <= 3 THEN '2-3'
                    WHEN history_seen <= 7 THEN '4-7'
                    WHEN history_seen <= 15 THEN '8-15'
                    ELSE '16+'
                END AS times_seen,
                COUNT(*) AS records,
                ROUND(AVG(p_recall), 3) AS avg_recall
            FROM duo_data
            WHERE learning_language = ?
            GROUP BY times_seen
            ORDER BY MIN(history_seen)
        """
        connection = get_connection(self.db_path)
        try:
            rows = connection.execute(sql_statement, (lang,)).fetchall()
            logger.debug("Recall by practice: lang=%s, buckets=%d", lang, len(rows))
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def query_stats(self, lang):
        """Summarize accuracy across all records for one learning language."""
        sql_statement = """
                        SELECT COUNT(*) AS record_count, 
                               1.0 * SUM(history_correct) / NULLIF(SUM(history_seen), 0)
                                        AS historical_accuracy,
                               1.0 * SUM(session_correct) / NULLIF(SUM(session_seen), 0)
                                        AS session_accuracy
                        FROM duo_data
                        WHERE learning_language = ? \
                        """

        connection = get_connection(self.db_path)
        try:
            row = connection.execute(sql_statement, (lang,)).fetchone()
            return {"language": lang, **dict(row)}
        finally:
            connection.close()
            
    def accuracy_by_interface(self, lang):
        """Return historical and session accuracy grouped by interface language."""
        sql_statement = """
            WITH practice AS (
                SELECT *,
                       history_seen > 0 AND history_correct BETWEEN 0 AND history_seen AS valid_history,
                       session_seen > 0 AND session_correct BETWEEN 0 AND session_seen AS valid_session
                FROM duo_data
                WHERE learning_language = ? AND ui_language <> ''
            )
            SELECT ui_language,
                   1.0 * SUM(CASE WHEN valid_history THEN history_correct END)
                       / SUM(CASE WHEN valid_history THEN history_seen END) AS historical_accuracy,
                   1.0 * SUM(CASE WHEN valid_session THEN session_correct END)
                       / SUM(CASE WHEN valid_session THEN session_seen END) AS session_accuracy,
                   SUM(CASE WHEN valid_history THEN history_seen ELSE 0 END) AS historical_attempts,
                   COUNT(DISTINCT CASE WHEN valid_history THEN user_id END) AS historical_learners,
                   SUM(CASE WHEN valid_session THEN session_seen ELSE 0 END) AS attempts,
                   COUNT(DISTINCT CASE WHEN valid_session THEN user_id END) AS learners
            FROM practice
            WHERE valid_history OR valid_session
            GROUP BY ui_language
            ORDER BY session_accuracy DESC, ui_language
        """
        connection = get_connection(self.db_path)
        try:
            rows = connection.execute(sql_statement, (lang,)).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def recall_by_day_of_week(self):
            """Return mean p_recall and row counts by day of week, per language and overall."""
            dow_expr = "CAST(strftime('%w', timestamp, 'unixepoch') AS INTEGER)"
            by_lang_sql = f"""
                SELECT learning_language, {dow_expr} AS dow_num,
                    AVG(p_recall) AS mean_recall, COUNT(*) AS n_obs
                FROM duo_data
                WHERE timestamp IS NOT NULL
                GROUP BY learning_language, dow_num
                ORDER BY learning_language, dow_num
            """
            overall_sql = f"""
                SELECT {dow_expr} AS dow_num,
                    AVG(p_recall) AS mean_recall, COUNT(*) AS n_obs
                FROM duo_data
                WHERE timestamp IS NOT NULL
                GROUP BY dow_num
                ORDER BY dow_num
            """
            connection = get_connection(self.db_path)
            try:
                by_lang = connection.execute(by_lang_sql).fetchall()
                overall = connection.execute(overall_sql).fetchall()
            finally:
                connection.close()

            def to_dict(row, with_lang):
                d = {"day_of_week": DOW_NAMES[row["dow_num"]],
                    "mean_recall": row["mean_recall"],
                    "n_obs": row["n_obs"]}
                if with_lang:
                    d["learning_language"] = row["learning_language"]
                return d

            logger.debug("Aggregated recall by DOW: lang_rows=%d", len(by_lang))
            return {"by_language": [to_dict(r, True) for r in by_lang],
                    "overall": [to_dict(r, False) for r in overall]}

    def word_recall(self, lang, limit, min_records, order):
        """Return words ranked by average recall for one language (asc = hardest first)."""
        direction = "ASC" if order == "asc" else "DESC"
        sql_statement = f"""
            SELECT substr(lexeme_string, 1, instr(lexeme_string, '/') - 1) AS word,
                   ROUND(AVG(p_recall), 3) AS avg_recall,
                   COUNT(*)                AS records
            FROM duo_data
            WHERE learning_language = ?
            GROUP BY word
            HAVING COUNT(*) >= ?
            ORDER BY avg_recall {direction}, records DESC
            LIMIT ?
        """
        connection = get_connection(self.db_path)
        try:
            rows = connection.execute(sql_statement, (lang, min_records, limit)).fetchall()
            logger.debug("Word recall: lang=%s, order=%s, returned_rows=%d", lang, order, len(rows))
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def recall_by_time(self, lang):
        """Return average recall grouped by time since the word was last practiced, for one language."""
        sql_statement = """
            SELECT
                CASE
                    WHEN delta < 86400   THEN 'under 1 day'
                    WHEN delta < 604800  THEN '1-7 days'
                    WHEN delta < 2592000 THEN '1-4 weeks'
                    ELSE '1 month+'
                END AS time_since_practice,
                ROUND(AVG(p_recall), 3) AS avg_recall,
                COUNT(*)                AS records
            FROM duo_data
            WHERE learning_language = ?
            GROUP BY time_since_practice
            ORDER BY MIN(delta)
        """
        connection = get_connection(self.db_path)
        try:
            rows = connection.execute(sql_statement, (lang,)).fetchall()
            logger.debug("Recall by time: lang=%s, buckets=%d", lang, len(rows))
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def learner_accuracies(self, lang, words):
        """Return each learner's session accuracy on the given words (one float per user)."""
        if not words:
            return []
        placeholders = ", ".join("?" for _ in words)
        sql_statement = f"""
            SELECT 1.0 * SUM(session_correct) / SUM(session_seen) AS acc
            FROM duo_data
            WHERE learning_language = ?
              AND lower(substr(lexeme_string, 1, instr(lexeme_string, '/') - 1)) IN ({placeholders})
              AND session_seen > 0
              AND session_correct BETWEEN 0 AND session_seen
            GROUP BY user_id
        """
        connection = get_connection(self.db_path)
        try:
            rows = connection.execute(sql_statement, (lang, *words)).fetchall()
            logger.debug("Learner accuracies: lang=%s, words=%d, learners=%d",
                         lang, len(words), len(rows))
            return [row["acc"] for row in rows]
        finally:
            connection.close()

