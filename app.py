import os
import sqlite3
import secrets
import hashlib
import hmac
import re
from PIL import Image, UnidentifiedImageError
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "database.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    MAX_CONTENT_LENGTH=MAX_IMAGE_BYTES + 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

CATEGORIES = {"Electronics", "Books", "Clothing", "Accessories", "ID Cards",
              "Bags", "Keys", "Documents", "Stationery", "Water Bottles",
              "Sports Equipment", "Wallets & Purses", "Other"}


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    conn = get_db()
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        name TEXT NOT NULL,
        item_type TEXT NOT NULL,
        category TEXT NOT NULL,
        location TEXT NOT NULL,
        description TEXT,
        returned INTEGER DEFAULT 0,
        image_filename TEXT,
        claim_code_hash TEXT,
        claim_expires_at TEXT,
        claim_attempts INTEGER DEFAULT 0,
        claim_status TEXT DEFAULT 'None',
        created_at TEXT
    )""")
    # Add new fields safely to databases created by earlier Findora versions.
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(items)")}
    migrations = {
        "user_id": "INTEGER", "image_filename": "TEXT",
        "claim_code_hash": "TEXT", "claim_expires_at": "TEXT",
        "claim_attempts": "INTEGER DEFAULT 0",
        "claim_status": "TEXT DEFAULT 'None'", "created_at": "TEXT"
    }
    for column, definition in migrations.items():
        if column not in columns:
            conn.execute(f"ALTER TABLE items ADD COLUMN {column} {definition}")
    conn.commit()
    conn.close()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Please sign in to continue."}), 401
        return fn(*args, **kwargs)
    return wrapper


def security_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("security_admin"):
            return jsonify({"error": "Security Desk login required."}), 401
        return fn(*args, **kwargs)
    return wrapper


def allowed_image(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def item_public_dict(row):
    item = dict(row)
    # Never expose owner IDs, password material, or verification-code hashes.
    item.pop("claim_code_hash", None)
    item.pop("claim_expires_at", None)
    item.pop("claim_attempts", None)
    item.pop("user_id", None)
    item.pop("claim_status", None)
    item["returned"] = bool(item.get("returned"))
    if item.get("image_filename"):
        item["image_url"] = url_for("static", filename="uploads/" + item["image_filename"])
    else:
        item["image_url"] = None
    item.pop("image_filename", None)
    return item


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/login")
def login_page():
    if session.get("user_id"):
        return redirect("/")
    return render_template("login.html")


@app.route("/security", methods=["GET"])
def security_page():
    return render_template("security.html", logged_in=bool(session.get("security_admin")))


@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected a JSON object."}), 400
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")
    if not name or not email or not password:
        return jsonify({"error": "All fields are required."}), 400
    if not isinstance(password, str) or not 8 <= len(password) <= 256:
        return jsonify({"error": "Password must be 8–256 characters."}), 400
    if len(name) > 120 or len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return jsonify({"error": "Enter a valid name and email address."}), 400
    try:
        conn = get_db()
        conn.execute("INSERT INTO users (name,email,password) VALUES (?,?,?)",
                     (name, email, generate_password_hash(password)))
        conn.commit()
        conn.close()
        return jsonify({"message": "Registration successful. You can now sign in."}), 201
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "This email is already registered."}), 409


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected a JSON object."}), 400
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    conn.close()
    if isinstance(password, str) and len(password) <= 256 and user and check_password_hash(user["password"], password):
        session.clear()
        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        return jsonify({"message": "Login successful."})
    return jsonify({"error": "Invalid email or password."}), 401


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Signed out."})


@app.route("/api/me")
def current_user():
    if session.get("user_id"):
        return jsonify({"logged_in": True, "name": session.get("user_name")})
    return jsonify({"logged_in": False})


@app.route("/api/items", methods=["POST"])
@login_required
def add_item():
    name = request.form.get("name", "").strip()
    item_type = request.form.get("item_type", "")
    category = request.form.get("category", "")
    location = request.form.get("location", "").strip()
    description = request.form.get("description", "").strip()
    image = request.files.get("photo")
    if not name or not location or not description:
        return jsonify({"error": "Please complete the required fields."}), 400
    if len(name)>120 or len(location)>200 or len(description)>2000:
        return jsonify({"error": "Report fields exceed the allowed length."}), 400
    if item_type not in {"Lost", "Found"}:
        return jsonify({"error": "Choose Lost or Found."}), 400
    if category not in CATEGORIES:
        return jsonify({"error": "Choose a valid category."}), 400

    filename = None
    if image and image.filename:
        if not allowed_image(image.filename):
            return jsonify({"error": "Use a JPG, PNG or WEBP image."}), 400
        image.seek(0, os.SEEK_END)
        size = image.tell()
        image.seek(0)
        if size > MAX_IMAGE_BYTES:
            return jsonify({"error": "Image must be 5 MB or smaller."}), 400
        try:
            with Image.open(image.stream) as decoded:
                if decoded.format not in {"JPEG", "PNG", "WEBP"} or decoded.width * decoded.height > 20000000:
                    raise ValueError("Unsupported image")
                decoded.verify()
        except (OSError, ValueError, Image.DecompressionBombError):
            return jsonify({"error": "Choose a valid JPG, PNG or WEBP image."}), 400
        finally:
            image.seek(0)
        ext = image.filename.rsplit(".", 1)[1].lower()
        filename = secrets.token_hex(16) + "." + ext
        image.save(os.path.join(UPLOAD_FOLDER, filename))

    conn = get_db()
    conn.execute("""INSERT INTO items
        (user_id,name,item_type,category,location,description,image_filename,created_at)
        VALUES (?,?,?,?,?,?,?,?)""",
        (session["user_id"], name, item_type, category, location, description,
         filename, datetime.now(timezone.utc).isoformat()))
    conn.commit()
    conn.close()
    return jsonify({"message": "Report submitted successfully."}), 201


@app.route("/api/items")
def get_items():
    conn = get_db()
    rows = conn.execute("""SELECT id,user_id,name,item_type,category,location,description,
        returned,image_filename,created_at FROM items ORDER BY id DESC""").fetchall()
    conn.close()
    results = []
    for row in rows:
        item = item_public_dict(row)
        item["is_owner"] = bool(session.get("user_id") and row["user_id"] == session.get("user_id"))
        results.append(item)
    return jsonify(results)


@app.route("/api/my-items")
@login_required
def my_items():
    conn = get_db()
    rows = conn.execute("""SELECT id,name,item_type,category,location,description,
        returned,image_filename,created_at,claim_status FROM items
        WHERE user_id=? ORDER BY id DESC""", (session["user_id"],)).fetchall()
    conn.close()
    results = []
    for row in rows:
        item = dict(row)
        item["returned"] = bool(item["returned"])
        item["image_url"] = url_for("static", filename="uploads/" + item["image_filename"]) if item["image_filename"] else None
        item.pop("image_filename", None)
        results.append(item)
    return jsonify(results)


@app.route("/api/items/<int:item_id>/handover/start", methods=["POST"])
@login_required
def start_handover(item_id):
    conn = get_db()
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute("SELECT * FROM items WHERE id=? AND user_id=?",
                       (item_id, session["user_id"])).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "This report was not found in your account."}), 404
    if row["item_type"] != "Found":
        conn.close()
        return jsonify({"error": "A hand-over code can only be created for a Found report."}), 400
    if row["returned"]:
        conn.close()
        return jsonify({"error": "This item is already marked as returned."}), 400

    code = f"{secrets.randbelow(1000000):06d}"
    code_hash = hashlib.sha256(code.encode()).hexdigest()
    expires = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    conn.execute("""UPDATE items SET claim_code_hash=?, claim_expires_at=?,
        claim_attempts=0, claim_status='Code issued' WHERE id=?""",
        (code_hash, expires, item_id))
    conn.commit()
    conn.close()
    # The plaintext code is returned only once to the authenticated report owner.
    return jsonify({"message": "Code created. Share it only with the intended claimant.",
                    "code": code, "expires_in_minutes": 30})


@app.route("/api/security/login", methods=["POST"])
def security_login():
    configured_password = os.environ.get("ADMIN_PASSWORD")
    if not configured_password:
        return jsonify({"error": "Security Desk is not configured. Set ADMIN_PASSWORD in your terminal, then restart the app."}), 503
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected a JSON object."}), 400
    password = data.get("password", "")
    if hmac.compare_digest(str(password), configured_password):
        session.clear()
        session["security_admin"] = True
        return jsonify({"message": "Security Desk login successful."})
    return jsonify({"error": "Incorrect Security Desk password."}), 401


@app.route("/api/security/logout", methods=["POST"])
@security_required
def security_logout():
    session.clear()
    return jsonify({"message": "Security Desk signed out."})


@app.route("/api/security/items")
@security_required
def security_items():
    conn = get_db()
    rows = conn.execute("""SELECT i.id,i.name,i.item_type,i.category,i.location,i.description,
        i.returned,i.image_filename,i.claim_status,i.claim_expires_at,u.name AS reporter
        FROM items i LEFT JOIN users u ON u.id=i.user_id ORDER BY i.id DESC""").fetchall()
    conn.close()
    results = []
    for row in rows:
        item = dict(row)
        item["returned"] = bool(item["returned"])
        item["image_url"] = url_for("static", filename="uploads/" + item["image_filename"]) if item["image_filename"] else None
        item.pop("image_filename", None)
        results.append(item)
    return jsonify(results)


@app.route("/api/security/verify", methods=["POST"])
@security_required
def verify_handover():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected a JSON object."}), 400
    item_id = data.get("item_id")
    code = str(data.get("code", "")).strip()
    if not str(item_id).isdigit() or len(code) != 6 or not code.isdigit():
        return jsonify({"error": "Enter a valid report ID and six-digit code."}), 400
    conn = get_db()
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute("SELECT * FROM items WHERE id=?", (int(item_id),)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Report not found."}), 404
    if row["returned"]:
        conn.close()
        return jsonify({"error": "This report is already completed."}), 400
    if row["item_type"] != "Found" or not row["claim_code_hash"]:
        conn.close()
        return jsonify({"error": "No active hand-over code exists for this report."}), 400
    if row["claim_attempts"] >= 5:
        conn.close()
        return jsonify({"error": "Too many incorrect attempts. Ask the report owner to issue a new code."}), 429
    expiry = datetime.fromisoformat(row["claim_expires_at"]) if row["claim_expires_at"] else datetime.min.replace(tzinfo=timezone.utc)
    if expiry < datetime.now(timezone.utc):
        conn.execute("UPDATE items SET claim_code_hash=NULL, claim_status='Expired' WHERE id=?", (int(item_id),))
        conn.commit()
        conn.close()
        return jsonify({"error": "This code has expired. Ask the report owner to generate a new one."}), 400
    submitted_hash = hashlib.sha256(code.encode()).hexdigest()
    if not hmac.compare_digest(submitted_hash, row["claim_code_hash"]):
        conn.execute("UPDATE items SET claim_attempts=claim_attempts+1 WHERE id=?", (int(item_id),))
        conn.commit()
        conn.close()
        return jsonify({"error": "The code does not match."}), 400
    conn.execute("""UPDATE items SET returned=1, claim_code_hash=NULL,
        claim_expires_at=NULL, claim_status='Verified and returned' WHERE id=?""", (int(item_id),))
    conn.commit()
    conn.close()
    return jsonify({"message": "Verification successful. The report is now marked Returned."})


@app.errorhandler(413)
def too_large(_error):
    return jsonify({"error": "Upload is too large. Please use an image under 5 MB."}), 413


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

@app.before_request
def reject_cross_site_writes():
    if request.method == "POST":
        origin = request.headers.get("Origin")
        if request.headers.get("Sec-Fetch-Site") == "cross-site" or (origin and origin != request.host_url.rstrip("/")):
            return jsonify({"error": "Cross-origin request rejected."}), 403

# Initialize or upgrade the SQLite schema on startup, including when launched by a WSGI server.
create_tables()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
