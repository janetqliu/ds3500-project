# Duolingo Language Learning Data Explorer

## Application Description

This application explores Duolingo's spaced-repetition learning traces: about 13 million records of learners practicing words in six languages (English, Spanish, French, German, Italian, Portuguese). Each record shows how often a learner had seen and answered a word correctly before a session, and what share of the word's appearances they recalled in that session (`p_recall`).

The project has two parts:

- **Backend (FastAPI, `main.py`):** accepts a CSV upload, stores it in a SQLite database, validates and cleans it through a configurable pipeline, and serves query and analysis endpoints. Responses are cached with `fakeredis` for 90 seconds, and the cache is cleared whenever the data changes. A middleware logs every request with its status and duration and adds an `X-Request-ID` header to each response.
- **Frontend (Streamlit, `streamlit_app.py`):** calls the API and shows interactive Altair charts of the analysis results.

The analysis features answer 5 questions:

1. Does recall change by day of the week?
2. How accurate are learners in each language, historically and within a session?
3. Does recall improve the more times a learner has practiced a word?
4. Which words are the hardest and easiest to remember, and how much do learners forget the longer they go without practicing?
5. Does English practice accuracy vary by interface language?

The app also includes an interactive word game: users match Spanish words to their English translations, and the app tells them what percentage of Duolingo learners in the dataset they outperformed on those same words.

## Project Structure

```
ds3500-project/
├── main.py                 # FastAPI app and all endpoints
├── streamlit_app.py        # Streamlit dashboard
├── api_client.py           # Helper for calling the API from Streamlit
├── charts.py               # Altair chart builders
├── requirements.txt
├── .gitignore
├── src/
│   ├── __init__.py
│   ├── models.py           # Pydantic request/response models
│   ├── storage.py          # DuoStorage: SQLite reads, writes, and SQL aggregations
│   ├── database.py         # Connection and table creation
│   ├── cache.py            # DuoCache (fakeredis, 90 s TTL)
│   ├── middleware.py       # Request logging and X-Request-ID
│   └── utils.py            # Logging setup
├── data_pipeline/
│   ├── __init__.py
│   ├── make_sample.py      # Builds the working sample from the full data file
│   ├── data_loaders.py
│   ├── data_validator.py
│   ├── data_processor.py   # Duplicates, missing values, outliers, cleaning report
│   └── data_output.py
├── tests/
│   ├── conftest.py         # Fixtures: test client, temp database, sample data
│   └── test_api.py
└── data/       
│   ├── dataset.csv         # A randomized sample of the full dataset
│   └── word_pairs.csv   # Spanish–English word pairs for the word game
└── team/ 
│   ├── isha.md             # Starter files of our planned features
│   ├── janet.md  
│   ├── jasmine.md     
│   └── richy.md        
```

## Setup

Requires **Python 3.10 or newer** (3.12 recommended). The macOS system Python 3.9 is not supported.

```bash
git clone https://github.com/janetqliu/ds3500-project.git
cd ds3500-project

python3.12 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

## Running the App

The backend and frontend must run at the same time, in two separate terminals.

**Terminal 1 (backend):**

```bash
source venv/bin/activate
python -m uvicorn main:app --reload
```

Wait for `Application startup complete`. The API is at http://127.0.0.1:8000 and the interactive docs are at http://127.0.0.1:8000/docs.

**Terminal 2 (frontend):**

```bash
source venv/bin/activate
python -m streamlit run streamlit_app.py
```

Open http://localhost:8501. On startup, the API loads `data/dataset.csv` into the database if it is empty, so the dashboard has data right away. If the dashboard says it can't load data, check that Terminal 1 is still running.


### Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | App status and version |
| POST | `/upload` | Upload a CSV (replaces stored data and clears the cache) |
| GET | `/data?limit=` | Stored rows (1–1000) and the total row count |
| GET | `/data/search?lang=&columns=&limit=` | Selected columns for one learning language |
| POST | `/data/process` | Validate and clean stored data (duplicates, missing values, outliers) |
| GET | `/stats/recall-by-day-of-week` | Mean recall by weekday, per language and overall |
| GET | `/data/stats?lang=` | Record count and historical and session accuracy for one language |
| GET | `/languages/accuracy-by-interface?lang=` | Session accuracy, word attempts, and learner counts by interface language |
| GET | `/languages/recall-by-practice?lang=` | Average recall grouped by how many times the word was seen before |
| GET | `/languages/words?lang=&limit=&min_records=&order=` | Hardest or easiest words for one language, ranked by average recall |
| GET | `/languages/recall-by-time?lang=` | Average recall grouped by time since the word was last practiced |
| GET | `/game/words?n=` | `n` random Spanish–English word pairs (2–20) for one game round |
| POST | `/game/score` | Grade a round's answers and compare the score with Duolingo learners on the same words |

## Running Tests

Run these from the project root, so that `main` and `src` can be imported:

```bash
python -m pytest                            
```

## Team Contributions

### Shared base features

The team built the core API together: CSV upload and validation, SQLite storage, `/data` and `/data/search`, the validation and cleaning pipeline (`/data/process`), request-logging middleware, and caching.

**Tests:** the `/health`, `/upload`, `/data`, `/data/search`, and `/data/process` sections of `tests/test_api.py`.

### Janet Liu: Recall by Day of Week

**Question:** Does learners' recall change depending on the day of the week they practice?

**Implementation:**

- `GET /stats/recall-by-day-of-week` (`main.py`): returns mean `p_recall` and observation counts for each weekday, broken down by learning language and overall. It returns `400` if no data is stored, and results are cached.
- `DuoStorage.recall_by_day_of_week()` (`src/storage.py`): converts Unix timestamps to a weekday in SQL (`strftime('%w', timestamp, 'unixepoch')`, UTC) and runs two `GROUP BY` aggregations, one per language and one overall.
- `DayOfWeekRecall`, `LanguageDayOfWeekRecall`, and `RecallByDayOfWeekResponse` (`src/models.py`): response models.
- `recall_by_dow_chart()` (`charts.py`) and a Streamlit section: an interactive line chart with one line per language, ordered Monday to Sunday, a dashed "All languages" overlay, and a clickable legend that highlights one language.

**Tests** (`tests/test_api.py`):

| Test | What it checks |
|---|---|
| `test_recall_by_dow_requires_data` | Returns 404 when no data has been uploaded |
| `test_recall_by_dow_overall` | All 7 weekdays are present, counts total 9, and the duplicate row is counted. `AVG` skips the missing `p_recall` while `COUNT(*)` still counts that row |
| `test_recall_by_dow_per_language` | Per-language means are correct (e.g. French on Monday = 0.75), and no row appears for a language/day pair with no data |
| `test_recall_by_day_of_week_storage` | Storage-level test: 5 rows sharing one Thursday timestamp give a single Thursday group with mean 0.68 |

### Richy: Practice Accuracy by Learning Language

**Question:** How accurate are learners in each language, across all past practice and within a session?

**Implementation:**

- `GET /data/stats?lang=` (`main.py`): returns the record count, historical accuracy, and session accuracy for one learning language. Results are cached.
- `DuoStorage.query_stats()` (`src/storage.py`): computes `SUM(history_correct) / SUM(history_seen)` and `SUM(session_correct) / SUM(session_seen)` in SQL. `NULLIF` prevents division by zero, so a language with no data returns `null` instead of an error.
- `streamlit_app.py` displays a dot plot and a table by learning language. The Historical Accuracy / Session Accuracy selector also controls the English interface chart.

**Tests** (`tests/test_api.py`):

| Test | What it checks |
|---|---|
| `test_stats_for_language` | For Spanish: 5 records, historical accuracy 13/15, session accuracy 5/6 |
| `test_stats_unknown_language` | An unknown language returns 0 records and `null` accuracies, not an error |

#### Richy: English Practice Accuracy by Interface Language

**Question**

Does English practice accuracy vary by interface language?

**Implementation**

- `GET /languages/accuracy-by-interface?lang=` (`main.py`) returns historical and session accuracy, word attempts, and distinct learner counts for each interface language. Results are cached by learning language.
- `DuoStorage.accuracy_by_interface()` (`src/storage.py`) divides total correct attempts by total attempts for each measure within each interface group. Each calculation uses rows with valid counts for that measure.
- `accuracy_by_interface_chart()` (`charts.py`) uses the same accuracy measure and scale as the learning-language chart. The dashed line shows overall English accuracy for that measure, and each dot shows the group's accuracy, word attempts, and learner count on hover.

### Jasmine: Recall by Practice

**Question:** Does recall improve the more times a learner has seen a word?

**Implementation:**

- `GET /languages/recall-by-practice?lang=` (`main.py`): returns average recall per practice bucket for one language. It returns `404` for a language with no data and `422` if `lang` is missing. Results are cached.
- `DuoStorage.recall_by_practice()` (`src/storage.py`): groups rows into buckets by `history_seen` (`1`, `2-3`, `4-7`, `8-15`, `16+`) with a SQL `CASE` expression, and returns each bucket's record count and average recall (rounded to 3 decimals), ordered from least to most practiced.

**Tests** (`tests/test_api.py`):

| Test | What it checks |
|---|---|
| `test_recall_by_practice_endpoint` | Spanish sample data gives the correct buckets, counts, and averages (`2-3`: 3 records, 1.0; `4-7`: 2 records, 0.75) |
| `test_recall_by_practice_endpoint_unknown_language` | Returns 404 for a language with no data |
| `test_recall_by_practice_endpoint_requires_lang` | Returns 422 when `lang` is missing |
| `test_recall_by_practice_groups_and_averages` | Storage-level test: buckets appear in practice order (`1`, `4-7`, `16+`) with the correct counts and averages |
| `test_recall_by_practice_unknown_language` | Storage returns an empty list for a language with no data |

### Isha Hassan: Word Difficulty and Forgetting Curve

**Question:** Which words are the hardest and easiest to remember in each language, and how much do learners forget the longer they go without practicing?

**Implementation:**

- `GET /languages/words?lang=&limit=&min_records=&order=` (`main.py`): returns words ranked by average `p_recall` for one learning language (`asc` = hardest first, `desc` = easiest first), counting only words with at least `min_records` rows. It returns `404` for a language with no data and `422` for an invalid `order` or a missing `lang`. Results are cached under a key that includes every parameter.
- `GET /languages/recall-by-time?lang=` (`main.py`): returns average recall grouped by time since the word was last practiced (`under 1 day`, `1-7 days`, `1-4 weeks`, `1 month+`). It returns `404` for a language with no data. Results are cached.
- `DuoStorage.word_recall()` and `DuoStorage.recall_by_time()` (`src/storage.py`): SQL `GROUP BY` aggregations. The word is taken from `lexeme_string` (the part before `/`) with `substr` and `instr`, and `HAVING COUNT(*) >= min_records` drops rarely practiced words. Time buckets come from a `CASE` expression on `delta` (seconds since last practice), ordered from shortest to longest.
- `word_recall_chart()` and `recall_by_time_chart()` (`charts.py`) and a Streamlit section: a language selector shared by both charts, a horizontal bar chart of the hardest or easiest words with a toggle and a slider for how many words to show, and a forgetting-curve line chart ordered from shortest to longest time since practice.

**Tests** (`tests/test_api.py`, with `word_storage` and `word_client` fixtures in `tests/conftest.py`):

| Test | What it checks |
|---|---|
| `test_words_and_recall_by_time_unknown_language` | Both endpoints return 404 for a language with no data |
| `test_words_rejects_invalid_order` | Returns 422 when `order` is not `asc` or `desc` |
| `test_words_cached_with_all_params` | The response is cached under a key that includes every parameter, and a different `limit` uses a different key |
| `test_word_recall_hardest_first_skips_rare_words` | Storage-level test: hardest words come first with the correct averages, and a word with fewer than `min_records` rows is left out |
| `test_word_recall_easiest_first` | Storage-level test: `order="desc"` flips the ranking |
| `test_recall_by_time_buckets_in_order` | Storage-level test: rows are grouped into time buckets from shortest to longest, with the correct counts and averages |

#### Janet Liu: Word Matching Game

**Question:** How does a user's knowledge of common Spanish words compare with Duolingo learners'?

**Implementation:**

- `GET /game/words?n=` (`main.py`): returns `n` random Spanish–English pairs from `data/word_pairs_es.csv`. It returns `503` if the word list is missing and `422` if `n` is outside 2–20.
- `POST /game/score` (`main.py`): takes the user's answers as `{spanish_word: chosen_translation}` and grades them on the server, so the answer key never goes to the browser. Matching ignores case. It returns the number correct, per-word feedback, and a percentile. It returns `400` for empty answers or words not in the word list.
- `DuoStorage.learner_accuracies()` (`src/storage.py`): for the round's words, computes each Duolingo learner's session accuracy (`SUM(session_correct) / SUM(session_seen)`, grouped by `user_id`) in SQL. The word is taken from `lexeme_string` (the part before `/`). Rows with no session attempts or invalid counts are excluded.
- **Percentile:** the share of learners whose accuracy is strictly lower than the user's score. Ties don't count as "better," so a perfect score doesn't automatically mean 100%. If fewer than `MIN_LEARNERS` (20) learners practiced the round's words, no percentile is shown.
- `streamlit_app.py`: a game card with one dropdown per word, per-word ✅/❌ feedback, the percentile message, and a "New round" button. Each round has its own ID in `st.session_state`, so a new round never shows the previous round's selections.

**Limitation:** the comparison is approximate. The game is a multiple-choice match, while Duolingo sessions mix exercise types, and a learner counts even if they practiced only some of the round's words.

**Tests** (`tests/test_api.py`, with `game_storage` and `game_client` fixtures in `tests/conftest.py`):

| Test | What it checks |
|---|---|
| `test_learner_accuracies_per_user` | Storage-level test: one accuracy per learner, pooled across words. Other languages, rows with `session_seen = 0`, and words outside the round are excluded |
| `test_learner_accuracies_no_words` | Storage returns an empty list when no words are given |
| `test_game_words_returns_n_pairs` | Returns `n` distinct pairs with the correct translations |
| `test_game_words_rejects_out_of_range_n` | Returns 422 for `n` = 1 or 21 |
| `test_game_words_without_word_list` | Returns 503 when the word list is missing |
| `test_game_score_grades_and_computes_percentile` | 2/3 correct gives the right per-word results and beats 2 of 3 learners |
| `test_game_score_is_case_insensitive_and_ties_dont_count` | `"El"`/`"THE"` is graded correct, and a perfect score doesn't beat a learner tied at 1.0 |
| `test_game_score_too_few_learners` | No percentile is shown when fewer than `MIN_LEARNERS` learners match |
| `test_game_score_rejects_unknown_word` | Returns 400 for a word not in the list |
| `test_game_score_rejects_empty_answers` | Returns 400 for an empty round |
| `test_game_score_requires_answers_field` | Returns 422 when `answers` is missing |