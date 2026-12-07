import os
import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path, PurePosixPath

from flask import Flask, abort, redirect, render_template, request, send_file, url_for


MAX_FILE_SIZE = 5_000_000
MAX_REQUEST_SIZE = 6_000_000
DEFAULT_DATABASE = Path(__file__).resolve().parent / "data" / "records.sqlite3"
DATABASE = Path(os.environ.get("UPLOAD_DEMO_DB", DEFAULT_DATABASE))

app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=MAX_REQUEST_SIZE,
    TRUSTED_HOSTS=["127.0.0.1", "localhost"],
)


def connect_database():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


DATABASE.parent.mkdir(parents=True, exist_ok=True)
with closing(connect_database()) as connection, connection:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            note TEXT NOT NULL,
            filename TEXT,
            file_data BLOB,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def render_home(*, title="", note="", error=None, status=200, saved_id=None):
    with closing(connect_database()) as connection:
        records = connection.execute(
            """
            SELECT id, title, note, filename, length(file_data) AS file_size,
                   strftime('%Y-%m-%d %H:%M', created_at, '+8 hours') AS display_time
            FROM records
            ORDER BY id DESC
            """
        ).fetchall()
    return render_template(
        "index.html",
        records=records,
        title=title,
        note=note,
        error=error,
        saved=any(record["id"] == saved_id for record in records),
    ), status


@app.get("/")
def index():
    return render_home(saved_id=request.args.get("saved", type=int))


@app.post("/records")
def save_record():
    origin = request.headers.get("Origin")
    if origin is not None and origin != request.host_url.rstrip("/"):
        abort(403)

    title = request.form.get("title", "").strip()
    note = request.form.get("note", "").strip()
    if not 1 <= len(title) <= 80 or len(note) > 1000:
        return render_home(
            title=title,
            note=note,
            error="请填写 1–80 字的标题，备注最多 1,000 字。",
            status=400,
        )

    filename = None
    file_data = None
    attachment = request.files.get("attachment")
    if attachment and attachment.filename:
        name = PurePosixPath(attachment.filename.replace("\\", "/")).name
        filename = "".join(char for char in name if char.isprintable()).strip()[:200]
        filename = filename or "attachment"
        file_data = attachment.stream.read(MAX_FILE_SIZE + 1)
        if len(file_data) > MAX_FILE_SIZE:
            return render_home(
                title=title, note=note, error="附件最多 5 MB，请换一个文件。", status=413
            )

    with closing(connect_database()) as connection, connection:
        saved_id = connection.execute(
            "INSERT INTO records (title, note, filename, file_data) VALUES (?, ?, ?, ?)",
            (title, note, filename, file_data),
        ).lastrowid

    return redirect(url_for("index", saved=saved_id, _anchor="records"), code=303)


@app.get("/records/<int:record_id>/attachment")
def download_attachment(record_id):
    with closing(connect_database()) as connection:
        record = connection.execute(
            "SELECT filename, file_data FROM records WHERE id = ?", (record_id,)
        ).fetchone()
    if record is None or record["file_data"] is None:
        abort(404)

    response = send_file(
        BytesIO(record["file_data"]),
        mimetype="application/octet-stream",
        as_attachment=True,
        download_name=record["filename"],
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.errorhandler(413)
def request_too_large(_error):
    return render_home(error="提交内容太大，附件最多 5 MB。", status=413)


if __name__ == "__main__":
    from waitress import serve

    print("资料簿正在监听 http://127.0.0.1:8000", flush=True)
    serve(app, listen="127.0.0.1:8000", max_request_body_size=MAX_REQUEST_SIZE)
