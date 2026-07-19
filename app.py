from flask import Flask, request, render_template_string, send_file
import requests
import sqlite3
from datetime import datetime
import os

from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

app = Flask(__name__)

# ---------------- DATABASE ---------------- #

def init_db():
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS investigations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT,
        type TEXT,
        result TEXT,
        created_at TEXT
    )
    """)

    conn.commit()
    conn.close()


def save_result(query, type_, result):
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("""
    INSERT INTO investigations (query, type, result, created_at)
    VALUES (?, ?, ?, ?)
    """, (query, type_, result, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

    conn.commit()
    conn.close()


def get_history():
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("""
    SELECT id, query, type, created_at
    FROM investigations
    ORDER BY id DESC
    LIMIT 5
    """)

    rows = cursor.fetchall()
    conn.close()
    return rows


# ---------------- OSINT ---------------- #

def check_email(email):
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        res = requests.get(
            f"https://haveibeenpwned.com/unifiedsearch/{email}",
            headers=headers
        )

        if res.status_code == 200:
            return "⚠️ Found in breaches"
        elif res.status_code == 404:
            return "✅ No breaches found"
        else:
            return "⚠️ Could not check"
    except Exception as e:
        return f"❌ Error: {str(e)}"


def check_username(username):
    sites = [
        f"https://github.com/{username}",
        f"https://twitter.com/{username}",
        f"https://instagram.com/{username}",
        f"https://reddit.com/user/{username}"
    ]

    output = []

    for site in sites:
        try:
            r = requests.get(site)
            if r.status_code == 200:
                output.append(f"[+] Found: {site}")
            else:
                output.append(f"[-] Not found: {site}")
        except:
            output.append(f"[!] Error: {site}")

    return "\n".join(output)


# ---------------- PDF ---------------- #

def generate_pdf(query, type_, result, created_at):
    file_path = f"/tmp/report_{query.replace('@','_')}.pdf"

    doc = SimpleDocTemplate(file_path)
    styles = getSampleStyleSheet()

    content = []

    content.append(Paragraph("OSINT INVESTIGATION REPORT", styles["Title"]))
    content.append(Spacer(1, 10))

    content.append(Paragraph(f"<b>Query:</b> {query}", styles["Normal"]))
    content.append(Paragraph(f"<b>Type:</b> {type_}", styles["Normal"]))
    content.append(Paragraph(f"<b>Date:</b> {created_at}", styles["Normal"]))
    content.append(Spacer(1, 10))

    content.append(Paragraph("<b>Results:</b>", styles["Heading2"]))
    content.append(Spacer(1, 10))

    for line in result.split("\n"):
        content.append(Paragraph(line, styles["Normal"]))

    doc.build(content)

    return file_path


# ---------------- UI ---------------- #

HTML = """
<!DOCTYPE html>
<html>
<head>
<title>OSINT Dashboard</title>
<style>
body {
    margin:0;
    font-family:'Segoe UI', sans-serif;
    background:linear-gradient(135deg,#0f172a,#020617);
    color:#e2e8f0;
}
.container {
    width:90%;
    max-width:1000px;
    margin:auto;
    padding:20px;
}
h1 {
    text-align:center;
    color:#38bdf8;
}
.card {
    background:rgba(30,41,59,0.6);
    padding:20px;
    border-radius:16px;
    margin-top:20px;
}
input {
    width:70%;
    padding:12px;
    border:none;
    border-radius:8px;
}
button {
    padding:12px 20px;
    border:none;
    border-radius:8px;
    background:#22c55e;
    color:white;
}
</style>
</head>
<body>

<div class="container">
<h1>🔍 OSINT Dashboard</h1>

<div class="card">
<form method="POST">
<input name="query" placeholder="Enter email or username" required>
<button>Investigate</button>
</form>
</div>

{% if result %}
<div class="card">
<h2>Results</h2>
<pre>{{ result }}</pre>
</div>
{% endif %}

{% if history %}
<div class="card">
<h2>Recent</h2>
<table border="1">
<tr><th>Query</th><th>Type</th><th>Date</th><th>Action</th></tr>
{% for h in history %}
<tr>
<td>{{ h[1] }}</td>
<td>{{ h[2] }}</td>
<td>{{ h[3] }}</td>
<td><a href="/download/{{ h[0] }}">PDF</a></td>
</tr>
{% endfor %}
</table>
</div>
{% endif %}

</div>
</body>
</html>
"""

# ---------------- ROUTES ---------------- #

@app.route("/", methods=["GET", "POST"])
def home():
    result = None

    if request.method == "POST":
        query = request.form.get("query")

        if "@" in query:
            result = check_email(query)
            save_result(query, "email", result)
        else:
            result = check_username(query)
            save_result(query, "username", result)

    history = get_history()

    return render_template_string(HTML, result=result, history=history)


@app.route("/download/<int:id>")
def download(id):
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("SELECT query, type, result, created_at FROM investigations WHERE id=?", (id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return "No data"

    file_path = generate_pdf(row[0], row[1], row[2], row[3])

    return send_file(file_path, as_attachment=True)


# ---------------- START ---------------- #

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
