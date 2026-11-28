import sqlite3

conn = sqlite3.connect("quiz_club.db")
conn.execute("PRAGMA journal_mode = WAL;")
conn.execute("PRAGMA synchronous = NORMAL;")
conn.execute("PRAGMA foreign_keys = ON;")

conn.executescript("""
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    mcq_1 TEXT NOT NULL,
    mcq_2 TEXT NOT NULL,
    mcq_3 TEXT NOT NULL,
    mcq_4 TEXT NOT NULL,
    answer_key INTEGER NOT NULL CHECK (answer_key BETWEEN 1 AND 4),
    difficulty TEXT NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    bucket TEXT NOT NULL CHECK (bucket IN ('hook', 'competitive')),
    topic TEXT DEFAULT 'general'
) STRICT;

-- Fast lookup when pulling questions for a specific mode
CREATE INDEX IF NOT EXISTS idx_questions_mode ON questions(bucket, difficulty);

-- Player & competitive run tracking
CREATE TABLE IF NOT EXISTS players (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nickname TEXT UNIQUE NOT NULL,
    best_wpm REAL DEFAULT 0,
    best_reaction_ms INTEGER DEFAULT 9999
) STRICT;

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL REFERENCES players(id),
    tier TEXT NOT NULL CHECK (tier IN ('free', 'normal_20', 'expert_50')),
    score INTEGER NOT NULL DEFAULT 0,
    total_time_ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
) STRICT;
""")

conn.commit()
conn.close()
print("Created unified schema in quiz_club.db")