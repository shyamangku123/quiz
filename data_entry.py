import html
import json
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

DB_PATH = "quiz_club.db"
HOST = "127.0.0.1"
PORT = 8080


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def ensure_schema() -> None:
    conn = get_db()
    cur = conn.cursor()

    # Check if `questions` exists and whether `difficulty` is NOT NULL
    info = cur.execute("PRAGMA table_info(questions);").fetchall()
    if info:
        diff_col = next((c for c in info if c["name"] == "difficulty"), None)
        if diff_col and diff_col["notnull"] == 1:
            cur.execute("ALTER TABLE questions RENAME TO questions_old_strict;")
            cur.execute("""
                CREATE TABLE questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    question TEXT NOT NULL,
                    mcq_1 TEXT NOT NULL,
                    mcq_2 TEXT NOT NULL,
                    mcq_3 TEXT NOT NULL,
                    mcq_4 TEXT NOT NULL,
                    answer_key INTEGER NOT NULL CHECK (answer_key BETWEEN 1 AND 4),
                    difficulty TEXT,
                    bucket TEXT,
                    topic TEXT DEFAULT 'general'
                );
            """)
            cur.execute("""
                INSERT INTO questions (id, question, mcq_1, mcq_2, mcq_3, mcq_4, answer_key, difficulty, bucket, topic)
                SELECT id, question, mcq_1, mcq_2, mcq_3, mcq_4, answer_key, difficulty, bucket, topic
                FROM questions_old_strict;
            """)
            cur.execute("DROP TABLE questions_old_strict;")
    else:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                mcq_1 TEXT NOT NULL,
                mcq_2 TEXT NOT NULL,
                mcq_3 TEXT NOT NULL,
                mcq_4 TEXT NOT NULL,
                answer_key INTEGER NOT NULL CHECK (answer_key BETWEEN 1 AND 4),
                difficulty TEXT,
                bucket TEXT,
                topic TEXT DEFAULT 'general'
            );
        """)

    cur.execute("CREATE INDEX IF NOT EXISTS idx_questions_mode ON questions(bucket, difficulty);")
    conn.commit()
    conn.close()


def normalize_text(text: str) -> str:
    # Collapse whitespace and lowercase everything before saving
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    return cleaned.lower()


def render_page(saved_row: dict | None = None, error: str | None = None) -> str:
    conn = get_db()
    recent_rows = [
        dict(r)
        for r in conn.execute("SELECT * FROM questions ORDER BY id DESC LIMIT 8;").fetchall()
    ]
    total_count = conn.execute("SELECT COUNT(*) AS c FROM questions;").fetchone()["c"]
    conn.close()

    alert_html = ""
    if error:
        alert_html = f'<div class="box err"><strong>Error:</strong> {html.escape(error)}</div>'
    elif saved_row is not None:
        saved_json = html.escape(json.dumps(saved_row, indent=2))
        alert_html = f"""
        <div class="box ok">
            <strong>Saved to SQLite (ID #{saved_row['id']})</strong> — <code>difficulty</code> &amp; <code>bucket</code> left as <code>NULL</code>.
            <pre>{saved_json}</pre>
        </div>
        """

    recent_items = ""
    for r in recent_rows:
        recent_items += (
            f"<li><strong>#{r['id']}</strong> [{html.escape(str(r['topic']))}] "
            f"{html.escape(r['question'])} "
            f"<em>(ans: {r['answer_key']}, diff: {r['difficulty']}, bucket: {r['bucket']})</em></li>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Quiz Question Data Entry</title>
  <style>
    body {{ font-family: system-ui, sans-serif; max-width: 760px; margin: 2rem auto; padding: 0 1rem; background: #111; color: #eee; }}
    input, select, button {{ width: 100%; padding: 0.6rem; margin: 0.35rem 0 0.9rem; border-radius: 6px; border: 1px solid #333; background: #1c1c1c; color: #fff; box-sizing: border-box; }}
    button {{ background: #2563eb; border: none; font-weight: 600; cursor: pointer; }}
    button:hover {{ background: #1d4ed8; }}
    .grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; }}
    .box {{ padding: 1rem; border-radius: 8px; margin-bottom: 1.2rem; border: 1px solid #333; }}
    .ok {{ background: #12261a; border-color: #22c55e; }}
    .err {{ background: #2b1414; border-color: #ef4444; }}
    pre {{ background: #0a0a0a; padding: 0.75rem; border-radius: 6px; overflow-x: auto; font-size: 0.85rem; }}
    .meta {{ color: #9ca3af; font-size: 0.9rem; }}
    ul {{ padding-left: 1.2rem; }}
    li {{ margin-bottom: 0.45rem; }}
  </style>
</head>
<body>
  <h1>Question Bank Entry</h1>
  <p class="meta">Total rows in <code>{DB_PATH}</code>: <strong>{total_count}</strong></p>

  {alert_html}

  <form method="POST" action="/add">
    <label>Question</label>
    <input type="text" name="question" required placeholder="e.g. What is the SI unit of electric current?" />

    <div class="grid2">
      <div>
        <label>MCQ Option 1</label>
        <input type="text" name="mcq_1" required />
      </div>
      <div>
        <label>MCQ Option 2</label>
        <input type="text" name="mcq_2" required />
      </div>
      <div>
        <label>MCQ Option 3</label>
        <input type="text" name="mcq_3" required />
      </div>
      <div>
        <label>MCQ Option 4</label>
        <input type="text" name="mcq_4" required />
      </div>
    </div>

    <div class="grid2">
      <div>
        <label>Answer Key (1–4)</label>
        <select name="answer_key" required>
          <option value="1">1 (Option 1)</option>
          <option value="2">2 (Option 2)</option>
          <option value="3">3 (Option 3)</option>
          <option value="4">4 (Option 4)</option>
        </select>
      </div>
      <div>
        <label>Topic (optional, defaults to general)</label>
        <input type="text" name="topic" placeholder="physics, chemistry, tech..." />
      </div>
    </div>

    <button type="submit">Normalize &amp; Save</button>
  </form>

  <h2>Recent Saved Rows</h2>
  <ul>{recent_items or "<li>No questions saved yet.</li>"}</ul>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] != "/":
            self.send_response(404)
            self.end_headers()
            return
        body = render_page().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.split("?")[0] != "/add":
            self.send_response(404)
            self.end_headers()
            return

        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length).decode("utf-8", errors="replace")
        form = parse_qs(raw_body)

        question = normalize_text(form.get("question", [""])[0])
        mcq_1 = normalize_text(form.get("mcq_1", [""])[0])
        mcq_2 = normalize_text(form.get("mcq_2", [""])[0])
        mcq_3 = normalize_text(form.get("mcq_3", [""])[0])
        mcq_4 = normalize_text(form.get("mcq_4", [""])[0])
        topic = normalize_text(form.get("topic", [""])[0]) or "general"

        try:
            answer_key = int(form.get("answer_key", ["0"])[0])
            if answer_key not in (1, 2, 3, 4):
                raise ValueError()
        except ValueError:
            body = render_page(error="Answer key must be an integer between 1 and 4.").encode("utf-8")
            self.send_response(400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if not all([question, mcq_1, mcq_2, mcq_3, mcq_4]):
            body = render_page(error="Question and all 4 MCQ options are required.").encode("utf-8")
            self.send_response(400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO questions (question, mcq_1, mcq_2, mcq_3, mcq_4, answer_key, difficulty, bucket, topic)
            VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?);
            """,
            (question, mcq_1, mcq_2, mcq_3, mcq_4, answer_key, topic),
        )
        new_id = cur.lastrowid
        conn.commit()
        saved_row = dict(conn.execute("SELECT * FROM questions WHERE id = ?;", (new_id,)).fetchone())
        conn.close()

        body = render_page(saved_row=saved_row).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return  # Keep terminal clean


if __name__ == "__main__":
    ensure_schema()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Data entry server running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()