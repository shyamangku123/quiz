import html
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

DB_PATH = "quiz_club.db"
HOST = "127.0.0.1"
PORT = 8081


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def ensure_schema() -> None:
    conn = get_db()
    cur = conn.cursor()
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


def clean_lower_or_none(val: str) -> str | None:
    s = re.sub(r"\s+", " ", (val or "").strip()).lower()
    return s if s != "" else None


def clean_lower_req(val: str) -> str:
    return re.sub(r"\s+", " ", (val or "").strip()).lower()


def render_page(status: str | None = None, error: str | None = None) -> str:
    conn = get_db()
    rows = [dict(r) for r in conn.execute("SELECT * FROM questions ORDER BY id ASC;").fetchall()]
    conn.close()

    banner = ""
    if error:
        banner = f'<div class="banner err">{html.escape(error)}</div>'
    elif status:
        banner = f'<div class="banner ok">{html.escape(status)}</div>'

    cards_html = []
    for r in rows:
        qid = r["id"]
        q_val = html.escape(str(r["question"] or ""))
        m1 = html.escape(str(r["mcq_1"] or ""))
        m2 = html.escape(str(r["mcq_2"] or ""))
        m3 = html.escape(str(r["mcq_3"] or ""))
        m4 = html.escape(str(r["mcq_4"] or ""))
        ans = int(r["answer_key"])
        diff_val = html.escape("" if r["difficulty"] is None else str(r["difficulty"]))
        bucket_val = html.escape("" if r["bucket"] is None else str(r["bucket"]))
        topic_val = html.escape("" if r["topic"] is None else str(r["topic"]))

        ans_opts = "".join(
            f'<option value="{i}"{" selected" if ans == i else ""}>{i}</option>'
            for i in range(1, 5)
        )

        cards_html.append(f"""
        <div class="card" id="row-{qid}">
          <div class="card-head">
            <span class="badge">ID #{qid}</span>
            <span class="meta-tag">diff: <code>{diff_val or "NULL"}</code> · bucket: <code>{bucket_val or "NULL"}</code></span>
            <form method="POST" action="/delete" class="inline-form" onsubmit="return confirm('Delete question #{qid}?');">
              <input type="hidden" name="id" value="{qid}" />
              <button type="submit" class="btn-del">Delete</button>
            </form>
          </div>

          <form method="POST" action="/update" class="edit-form">
            <input type="hidden" name="id" value="{qid}" />

            <label>Question</label>
            <input type="text" name="question" value="{q_val}" required />

            <div class="grid4">
              <div>
                <label>MCQ 1</label>
                <input type="text" name="mcq_1" value="{m1}" required />
              </div>
              <div>
                <label>MCQ 2</label>
                <input type="text" name="mcq_2" value="{m2}" required />
              </div>
              <div>
                <label>MCQ 3</label>
                <input type="text" name="mcq_3" value="{m3}" required />
              </div>
              <div>
                <label>MCQ 4</label>
                <input type="text" name="mcq_4" value="{m4}" required />
              </div>
            </div>

            <div class="grid4">
              <div>
                <label>Answer Key (1-4)</label>
                <select name="answer_key">{ans_opts}</select>
              </div>
              <div>
                <label>Difficulty (blank = NULL)</label>
                <input type="text" name="difficulty" value="{diff_val}" placeholder="easy / medium / hard" />
              </div>
              <div>
                <label>Bucket (blank = NULL)</label>
                <input type="text" name="bucket" value="{bucket_val}" placeholder="hook / competitive" />
              </div>
              <div>
                <label>Topic</label>
                <input type="text" name="topic" value="{topic_val}" placeholder="general" />
              </div>
            </div>

            <div class="actions">
              <button type="submit" class="btn-save">Save Changes</button>
            </div>
          </form>
        </div>
        """)

    all_cards = "\n".join(cards_html) if cards_html else '<p class="empty">No rows found in <code>questions</code>.</p>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Quiz DB Viewer &amp; Editor</title>
  <style>
    body {{ font-family: system-ui, sans-serif; max-width: 980px; margin: 1.5rem auto; padding: 0 1rem 4rem; background: #0f1115; color: #e5e7eb; }}
    .topbar {{ position: sticky; top: 0; z-index: 10; background: #0f1115f2; backdrop-filter: blur(6px); padding: 0.75rem 0; border-bottom: 1px solid #262b36; margin-bottom: 1rem; display: flex; justify-content: space-between; align-items: center; gap: 1rem; }}
    .scroll-list {{ max-height: 78vh; overflow-y: auto; padding-right: 0.4rem; }}
    .card {{ background: #161a22; border: 1px solid #282f3d; border-radius: 10px; padding: 1rem; margin-bottom: 1rem; }}
    .card-head {{ display: flex; align-items: center; gap: 0.75rem; margin-bottom: 0.75rem; flex-wrap: wrap; }}
    .badge {{ background: #1e293b; color: #93c5fd; padding: 0.2rem 0.55rem; border-radius: 6px; font-weight: 700; font-size: 0.85rem; }}
    .meta-tag {{ color: #9ca3af; font-size: 0.85rem; }}
    .inline-form {{ margin-left: auto; }}
    label {{ display: block; font-size: 0.78rem; color: #9ca3af; margin-bottom: 0.2rem; }}
    input, select {{ width: 100%; padding: 0.48rem 0.6rem; border-radius: 6px; border: 1px solid #323b4d; background: #0d1015; color: #f3f4f6; box-sizing: border-box; margin-bottom: 0.65rem; }}
    .grid4 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 0.65rem; }}
    .actions {{ display: flex; justify-content: flex-end; }}
    button {{ border: none; border-radius: 6px; padding: 0.5rem 0.9rem; font-weight: 600; cursor: pointer; }}
    .btn-save {{ background: #2563eb; color: #fff; }}
    .btn-save:hover {{ background: #1d4ed8; }}
    .btn-del {{ background: #991b1b; color: #fecaca; padding: 0.35rem 0.7rem; font-size: 0.82rem; }}
    .btn-del:hover {{ background: #b91c1c; }}
    .banner {{ padding: 0.75rem 1rem; border-radius: 8px; margin-bottom: 1rem; font-size: 0.92rem; }}
    .ok {{ background: #12261a; border: 1px solid #22c55e; color: #bbf7d0; }}
    .err {{ background: #2b1414; border: 1px solid #ef4444; color: #fecaca; }}
    .empty {{ color: #9ca3af; text-align: center; padding: 2rem; }}
  </style>
</head>
<body>
  <div class="topbar">
    <div>
      <strong>Questions Database Viewer</strong> · <span>{len(rows)} total rows</span>
    </div>
    <div style="font-size:0.85rem;color:#9ca3af;">Everything saved is normalized lowercase; empty diff/bucket = <code>NULL</code></div>
  </div>

  {banner}

  <div class="scroll-list">
    {all_cards}
  </div>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def _send_html(self, code: int, body_str: str) -> None:
        raw = body_str.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_form(self) -> dict[str, list[str]]:
        length = int(self.headers.get("Content-Length", "0"))
        data = self.rfile.read(length).decode("utf-8", errors="replace")
        return parse_qs(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path != "/":
            self._send_html(404, "Not found")
            return
        self._send_html(200, render_page())

    def do_POST(self):
        path = self.path.split("?")[0]
        form = self._read_form()

        if path == "/update":
            try:
                qid = int(form.get("id", ["0"])[0])
                answer_key = int(form.get("answer_key", ["0"])[0])
                if answer_key not in (1, 2, 3, 4):
                    raise ValueError("Answer key must be 1, 2, 3, or 4.")
            except ValueError as e:
                self._send_html(400, render_page(error=f"Invalid input: {e}"))
                return

            question = clean_lower_req(form.get("question", [""])[0])
            mcq_1 = clean_lower_req(form.get("mcq_1", [""])[0])
            mcq_2 = clean_lower_req(form.get("mcq_2", [""])[0])
            mcq_3 = clean_lower_req(form.get("mcq_3", [""])[0])
            mcq_4 = clean_lower_req(form.get("mcq_4", [""])[0])
            difficulty = clean_lower_or_none(form.get("difficulty", [""])[0])
            bucket = clean_lower_or_none(form.get("bucket", [""])[0])
            topic = clean_lower_or_none(form.get("topic", [""])[0]) or "general"

            if not all([question, mcq_1, mcq_2, mcq_3, mcq_4]):
                self._send_html(400, render_page(error="Question and all 4 MCQ options cannot be empty."))
                return

            conn = get_db()
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE questions
                SET question = ?, mcq_1 = ?, mcq_2 = ?, mcq_3 = ?, mcq_4 = ?,
                    answer_key = ?, difficulty = ?, bucket = ?, topic = ?
                WHERE id = ?;
                """,
                (question, mcq_1, mcq_2, mcq_3, mcq_4, answer_key, difficulty, bucket, topic, qid),
            )
            conn.commit()
            updated = cur.rowcount
            conn.close()

            if updated == 0:
                self._send_html(404, render_page(error=f"Row #{qid} not found."))
            else:
                self._send_html(200, render_page(status=f"Updated question #{qid}."))
            return

        if path == "/delete":
            try:
                qid = int(form.get("id", ["0"])[0])
            except ValueError:
                self._send_html(400, render_page(error="Invalid row ID."))
                return

            conn = get_db()
            cur = conn.cursor()
            cur.execute("DELETE FROM questions WHERE id = ?;", (qid,))
            conn.commit()
            deleted = cur.rowcount
            conn.close()

            if deleted == 0:
                self._send_html(404, render_page(error=f"Row #{qid} not found."))
            else:
                self._send_html(200, render_page(status=f"Deleted question #{qid}."))
            return

        self._send_html(404, "Not found")

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    ensure_schema()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"DB viewer running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()