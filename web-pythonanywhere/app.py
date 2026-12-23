"""Website quản lý thư viện - Flask + SQLite, theo SRS_Website_Thu_vien_v2.

Chạy thử: python app.py  →  http://localhost:8000
Biến môi trường: ADMIN_EMAIL, ADMIN_PASSWORD (tài khoản thủ thư lần chạy đầu),
DEMO_LOGIN=0 để tắt nút "Tài khoản Demo", COOKIE_SECURE=1 khi chạy HTTPS.
"""
import os
import re
import secrets
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from flask import Flask, g, jsonify, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
DB_PATH = os.path.join(DATA_DIR, "thuvien_v2.db")
OLD_DB_PATH = os.path.join(DATA_DIR, "thuvien.db")
DEMO_LOGIN = os.environ.get("DEMO_LOGIN", "1") == "1"
SESSION_MINUTES = 30
LOCK_MINUTES = 15
MAX_OPEN_LOANS = 3
CATEGORIES = ["Văn học", "Khoa học – Kỹ thuật", "Kinh tế", "Thiếu nhi", "Lịch sử", "Ngoại ngữ", "Tin học", "Khác"]
OPEN = "('pending','borrowing')"
os.makedirs(DATA_DIR, exist_ok=True)

app = Flask(__name__, static_folder="static", static_url_path="/static")


def _secret_key():
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(DATA_DIR, ".secret_key")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
        os.chmod(path, 0o600)
    with open(path) as f:
        return f.read().strip()


app.config.update(
    SECRET_KEY=_secret_key(), SESSION_COOKIE_NAME="tv_session", SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
    MAX_CONTENT_LENGTH=1024 * 1024,
)

SCHEMA = """
CREATE TABLE users (
  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, email TEXT NOT NULL UNIQUE,
  full_name TEXT NOT NULL, phone TEXT NOT NULL DEFAULT '', password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('ADMIN','READER')), locked INTEGER NOT NULL DEFAULT 0,
  lock_reason TEXT NOT NULL DEFAULT '', failed INTEGER NOT NULL DEFAULT 0, locked_until TEXT,
  search TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE sessions (sid TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), last_seen TEXT NOT NULL);
CREATE TABLE books (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, author TEXT NOT NULL, category TEXT NOT NULL,
  publisher TEXT NOT NULL DEFAULT '', year INTEGER, copies INTEGER NOT NULL CHECK (copies BETWEEN 1 AND 999),
  shelf TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1,
  title_norm TEXT NOT NULL, author_norm TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE loans (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
  book_id INTEGER NOT NULL REFERENCES books(id), reader_name TEXT NOT NULL, phone TEXT NOT NULL, email TEXT NOT NULL,
  borrow_date TEXT NOT NULL, due_date TEXT NOT NULL, return_date TEXT, note TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL CHECK (status IN ('pending','borrowing','returned','cancelled')),
  reject_reason TEXT NOT NULL DEFAULT '', librarian_note TEXT NOT NULL DEFAULT '', processed_by TEXT NOT NULL DEFAULT '',
  approved_at TEXT, version INTEGER NOT NULL DEFAULT 1, search TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE lock_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id), action TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '', actor TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX idx_loans_user ON loans(user_id, status);
CREATE INDEX idx_loans_book ON loans(book_id, status);
CREATE INDEX idx_loans_status ON loans(status, due_date);
CREATE INDEX idx_books_title ON books(title_norm);
"""

SEED_BOOKS = [
    ("Mắt biếc", "Nguyễn Nhật Ánh", "Văn học", "NXB Trẻ", 2019, 5, "A2-05"),
    ("Cho tôi xin một vé đi tuổi thơ", "Nguyễn Nhật Ánh", "Văn học", "NXB Trẻ", 2018, 4, "A2-06"),
    ("Số đỏ", "Vũ Trọng Phụng", "Văn học", "NXB Văn học", 2015, 3, "A1-02"),
    ("Dế Mèn phiêu lưu ký", "Tô Hoài", "Thiếu nhi", "NXB Kim Đồng", 2020, 6, "B1-01"),
    ("Đất rừng phương Nam", "Đoàn Giỏi", "Thiếu nhi", "NXB Kim Đồng", 2019, 3, "B1-04"),
]
SAMPLE_OLD = [
    ("Giáo trình Lập trình Python", "Nguyễn Văn An", "Tin học", "NXB Đại học Quốc gia Hà Nội", 2022, 4, "Kệ A1"),
    ("Cơ sở dữ liệu", "Lê Hoàng Nam", "Tin học", "NXB Đại học Quốc gia Hà Nội", 2022, 3, "Kệ A2"),
    ("Kinh tế vi mô", "Nguyễn Thị Hoa", "Kinh tế", "NXB Kinh tế Quốc dân", 2019, 2, "Kệ C3"),
    ("Lịch sử Việt Nam", "Phan Huy Lê", "Lịch sử", "NXB Chính trị Quốc gia", 2018, 2, "Kệ D1"),
    ("Tiếng Nhật cho mọi người - Sơ cấp 1", "3A Corporation", "Ngoại ngữ", "NXB Trẻ", 2020, 6, "Kệ B2"),
    ("Xác suất thống kê", "Đặng Hùng Thắng", "Khoa học – Kỹ thuật", "NXB Giáo dục", 2020, 5, "Kệ E1"),
]
OLD_CATEGORY = {"Công nghệ thông tin": "Tin học", "Ngôn ngữ": "Ngoại ngữ", "Toán học": "Khoa học – Kỹ thuật"}
DEMO_EMAIL = {"ADMIN": "thuthu.demo@thuvien.vn", "READER": "an.nguyen@gmail.com"}


# ----------------------------------------------------------------- tiện ích
def now():
    return datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None, microsecond=0)


def now_str():
    return now().isoformat(sep=" ")


def today():
    return now().date()


def fold(s):
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").split())


def text(d, key):
    v = d.get(key)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        v = str(v)
    return unicodedata.normalize("NFC", v).strip() if isinstance(v, str) else ""


def body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def parse_date(s):
    if not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", s or ""):
        return None
    try:
        return datetime.strptime(s, "%d/%m/%Y").date()
    except ValueError:
        return None


def vn(iso):
    return date.fromisoformat(iso).strftime("%d/%m/%Y") if iso else ""


def like(q):
    return "%" + re.sub(r"([\\%_])", r"\\\1", fold(q)) + "%"


def page_args(per):
    try:
        page = min(max(int(request.args.get("page", 1)), 1), 100000)
    except ValueError:
        page = 1
    return page, per, (page - 1) * per


class Fail(Exception):
    """Lỗi nghiệp vụ: danh sách (mã lỗi, trường, thông báo)."""

    def __init__(self, *errors, status=400):
        self.errors, self.status = errors, status


def fail(code, message, status=400, field=""):
    raise Fail((code, field, message), status=status)


@app.errorhandler(Fail)
def on_fail(e):
    items = [{"code": c, "field": f, "message": m} for c, f, m in e.errors]
    return jsonify({"errors": items, "code": items[0]["code"], "error": items[0]["message"]}), e.status


# ----------------------------------------------------------------- CSDL
def connect():
    db = sqlite3.connect(DB_PATH, timeout=20, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_e):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def tx():
    """Giao dịch ghi có khóa ngay, để hai người không cùng giữ bản cuối cùng (NFR-08)."""
    db = get_db()
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


def next_code(db, role):
    prefix = "AD" if role == "ADMIN" else "BD"
    n = db.execute("SELECT COALESCE(MAX(CAST(SUBSTR(code,3) AS INTEGER)),0)+1 FROM users WHERE role=?", (role,)).fetchone()[0]
    return f"{prefix}{n:05d}"


def add_user(db, name, email, phone, pw_hash, role="READER", created=None, locked=0):
    code = next_code(db, role)
    return db.execute(
        "INSERT INTO users(code,email,full_name,phone,password_hash,role,locked,search,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (code, email.lower(), name, phone, pw_hash, role, locked, fold(f"{code} | {name} | {email} | {phone}"),
         created or now_str())).lastrowid


def add_book(db, title, author, category, publisher, year, copies, shelf):
    return db.execute(
        "INSERT INTO books(title,author,category,publisher,year,copies,shelf,title_norm,author_norm,created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        (title, author, category, publisher, year, copies, shelf, fold(title), fold(author), now_str())).lastrowid


def add_loan(db, uid, bid, borrow, due, status, returned=None, note="", contact=None, by=""):
    u = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    title = db.execute("SELECT title FROM books WHERE id=?", (bid,)).fetchone()[0]
    name, phone, email = contact or (u["full_name"], u["phone"], u["email"])
    lid = db.execute(
        "INSERT INTO loans(user_id,book_id,reader_name,phone,email,borrow_date,due_date,return_date,note,status,"
        "processed_by,approved_at,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (uid, bid, name, phone, email, borrow.isoformat(), due.isoformat(), returned.isoformat() if returned else None,
         note, status, by, f"{borrow} 08:00:00" if status in ("borrowing", "returned") else None, now_str())).lastrowid
    db.execute("UPDATE loans SET search=? WHERE id=?", (fold(f"PM{lid:06d} | {name} | {title}"), lid))
    return lid


def migrate_old(db):
    """Chép tài khoản, sách và phiếu từ CSDL bản cũ (chỉ đọc, không sửa tệp cũ)."""
    old = sqlite3.connect(f"file:{OLD_DB_PATH}?mode=ro", uri=True)
    old.row_factory = sqlite3.Row
    users, books = {}, {}
    for u in old.execute("SELECT * FROM users ORDER BY id"):
        role = "ADMIN" if u["role"] == "admin" else "READER"
        email = (u["email"] or "").strip().lower()
        if not email and role == "ADMIN":
            email = os.environ.get("ADMIN_EMAIL", "admin@thuvien.vn")
        if not email or db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            email = f"{u['username'].lower()}.{u['id']}@thuvien.vn"
        users[u["id"]] = add_user(db, u["full_name"], email, "", u["password_hash"], role, u["created_at"], 0 if u["active"] else 1)
    for b in old.execute("SELECT * FROM books ORDER BY id"):
        cat = OLD_CATEGORY.get(b["category"], b["category"])
        books[b["id"]] = add_book(db, b["title"][:200], (b["author"] or "Chưa rõ")[:100], cat if cat in CATEGORIES else "Khác",
                                  b["publisher"][:100], b["year"], min(max(b["copies"], 1), 999), b["location"][:20])
    for x in old.execute("SELECT * FROM loans ORDER BY id"):
        start = date.fromisoformat((x["approved_at"] or x["requested_at"])[:10])
        due = date.fromisoformat(x["due_date"]) if x["due_date"] else start + timedelta(days=14)
        back = date.fromisoformat(x["returned_at"][:10]) if x["returned_at"] else None
        status = "cancelled" if x["status"] in ("rejected", "cancelled") else x["status"]
        add_loan(db, users[x["user_id"]], books[x["book_id"]], start, due, status, back, (x["note"] or "")[:255])
    old.close()


def init_db():
    if os.path.exists(DB_PATH):
        return
    db = connect()
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("BEGIN EXCLUSIVE")
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='users'").fetchone():
        db.execute("ROLLBACK")
        db.close()
        return
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                db.execute(stmt)
        T, D = today(), lambda n: today() + timedelta(days=n)
        ids = [add_book(db, *b) for b in SEED_BOOKS]
        # Tài khoản mẫu theo dữ liệu trong testcase
        reader_pw = generate_password_hash("Thuvien123")
        an = add_user(db, "Nguyễn Văn An", DEMO_EMAIL["READER"], "0912345678", reader_pw)
        add_user(db, "Lê Thanh Bình", "binh.le@gmail.com", "0923456789", reader_pw)
        chi = add_user(db, "Trần Thị Chi", "chi.tran@gmail.com", "0934567890", reader_pw)
        if os.path.exists(OLD_DB_PATH):
            migrate_old(db)
        else:
            for b in SAMPLE_OLD:
                add_book(db, *b)
        add_user(db, "Thủ thư Demo", DEMO_EMAIL["ADMIN"], "", generate_password_hash(secrets.token_hex(24)), "ADMIN")
        if not db.execute("SELECT 1 FROM users WHERE role='ADMIN' AND email<>?", (DEMO_EMAIL["ADMIN"],)).fetchone():
            pw = os.environ.get("ADMIN_PASSWORD")
            if pw:
                add_user(db, "Quản trị viên", os.environ.get("ADMIN_EMAIL", "admin@thuvien.vn"), "", generate_password_hash(pw), "ADMIN")
        by = "Thủ thư Demo"
        for i in range(12):  # đủ 2 trang "Đã trả" cho bạn đọc An
            s = D(-160 + i * 10)
            add_loan(db, an, ids[[0, 1, 0, 2, 3, 0, 1, 4, 0, 1, 2, 3][i]], s, s + timedelta(days=14), "returned",
                     s + timedelta(days=17 if i == 4 else 9), by=by)
        add_loan(db, an, ids[3], D(-5), D(9), "borrowing", by=by)
        add_loan(db, chi, ids[0], D(-25), D(-4), "borrowing", by=by)
        add_loan(db, chi, ids[1], D(-3), D(11), "borrowing", by=by)
        add_loan(db, chi, ids[2], T, D(14), "pending")
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        db.close()
        os.remove(DB_PATH)
        raise
    db.close()


# ----------------------------------------------------------------- phiên và phân quyền
@app.before_request
def load_user():
    g.user = None
    if not request.path.startswith("/api/"):
        return None
    db = get_db()
    # BUS-28: phiếu Chờ duyệt quá Ngày mượn tự hủy; tính lại ở mỗi yêu cầu nên không cần tác vụ nền.
    if db.execute("SELECT 1 FROM loans WHERE status='pending' AND borrow_date<? LIMIT 1", (today().isoformat(),)).fetchone():
        db.execute("UPDATE loans SET status='cancelled',version=version+1,processed_by='Hệ thống',"
                   "reject_reason='Tự hủy: hết Ngày mượn mà chưa được duyệt' WHERE status='pending' AND borrow_date<?",
                   (today().isoformat(),))
    sid = session.get("sid")
    if not sid or request.path in ("/api/login", "/api/demo", "/api/register", "/api/logout"):
        return None
    row = db.execute("SELECT u.*, s.last_seen FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.sid=?", (sid,)).fetchone()
    if row is None:
        session.clear()
        return None
    idle = now() - datetime.fromisoformat(row["last_seen"])
    if row["locked"] or idle > timedelta(minutes=SESSION_MINUTES):
        end_session()
        if row["locked"]:
            fail("AUTH-12", "Tài khoản của bạn đã bị khóa. Phiên làm việc kết thúc.", 401)
        fail("AUTH-11", "Phiên làm việc đã hết hạn. Vui lòng đăng nhập lại.", 401)
    if idle > timedelta(seconds=20):
        db.execute("UPDATE sessions SET last_seen=? WHERE sid=?", (now_str(), sid))
    g.user = row
    return None


def end_session():
    if session.get("sid"):
        get_db().execute("DELETE FROM sessions WHERE sid=?", (session["sid"],))
    session.clear()


def start_session(u):
    end_session()
    db = get_db()
    db.execute("DELETE FROM sessions WHERE last_seen<?", ((now() - timedelta(days=1)).isoformat(sep=" "),))
    sid = secrets.token_urlsafe(32)
    db.execute("INSERT INTO sessions VALUES(?,?,?)", (sid, u["id"], now_str()))
    session["sid"] = sid
    return jsonify({"user": user_json(u)})


def need(role):
    if g.user is None:
        fail("AUTH-10", "Bạn không có quyền thực hiện thao tác này.", 401)
    if g.user["role"] != role:
        fail("AUTH-10", "Bạn không có quyền thực hiện thao tác này.", 403)
    return g.user


def user_json(u):
    return {k: u[k] for k in ("code", "email", "full_name", "phone", "role")}


@app.after_request
def headers(r):
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("X-Frame-Options", "DENY")
    r.headers.setdefault("Referrer-Policy", "same-origin")
    r.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:")
    if not request.path.startswith("/static/"):
        r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/")
def index():
    return send_from_directory(os.path.join(BASE_DIR, "static"), "index.html")


# ----------------------------------------------------------------- kiểm tra dữ liệu dùng chung
def ok_name(s):
    return 2 <= len(s) <= 100 and all(c.isalpha() or c == " " for c in s)


def ok_email(s):
    return len(s) <= 100 and re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}", s) is not None and ".." not in s


def ok_phone(s):
    return re.fullmatch(r"0[0-9]{9}", s) is not None


NAME_MSG = "Họ và tên phải từ 2 đến 100 ký tự, chỉ gồm chữ cái và khoảng trắng."


# ----------------------------------------------------------------- UC-01 → UC-03: tài khoản
@app.post("/api/register")
def register():
    d = body()
    name, email, phone = text(d, "full_name"), text(d, "email").lower(), text(d, "phone")
    pw = d.get("password") if isinstance(d.get("password"), str) else ""
    again = d.get("confirm") if isinstance(d.get("confirm"), str) else ""
    errs = [("AUTH-01", f, f"Vui lòng nhập {label}.") for f, label, v in (
        ("full_name", "Họ và tên", name), ("email", "Email", email), ("phone", "Số điện thoại", phone),
        ("password", "Mật khẩu", pw), ("confirm", "Nhập lại mật khẩu", again)) if not v]
    if name and not ok_name(name):
        errs.append(("", "full_name", NAME_MSG))
    if email and not ok_email(email):
        errs.append(("AUTH-02", "email", "Email không hợp lệ."))
    if phone and not ok_phone(phone):
        errs.append(("AUTH-04", "phone", "Số điện thoại phải gồm 10 chữ số và bắt đầu bằng số 0."))
    if pw and not (8 <= len(pw) <= 32 and any(c.isalpha() for c in pw) and any(c.isdigit() for c in pw)):
        errs.append(("AUTH-05", "password", "Mật khẩu phải từ 8 đến 32 ký tự, gồm cả chữ và số."))
    if pw and again and pw != again:
        errs.append(("AUTH-06", "confirm", "Mật khẩu nhập lại không khớp."))
    if email and get_db().execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
        errs.append(("AUTH-03", "email", "Email này đã được đăng ký."))
    if errs:
        raise Fail(*errs)
    pw_hash = generate_password_hash(pw)
    try:
        with tx() as db:
            add_user(db, name, email, phone, pw_hash)
    except sqlite3.IntegrityError:
        fail("AUTH-03", "Email này đã được đăng ký.", field="email")
    return jsonify({"message": "Đăng ký thành công. Vui lòng đăng nhập."}), 201


@app.post("/api/login")
def login():
    d = body()
    email, pw = text(d, "email").lower(), d.get("password") if isinstance(d.get("password"), str) else ""
    errs = [("AUTH-01", f, f"Vui lòng nhập {n}.") for f, n, v in (("email", "Email", email), ("password", "Mật khẩu", pw)) if not v]
    if email and not ok_email(email):
        errs.append(("AUTH-02", "email", "Email không hợp lệ."))
    if errs:
        raise Fail(*errs)
    msg08 = "Bạn đã nhập sai mật khẩu 5 lần liên tiếp. Vui lòng thử lại sau 15 phút."
    with tx() as db:
        u = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        result = None
        if u is None:
            result = "AUTH-07"
        elif u["locked"]:
            result = "AUTH-09"
        elif u["locked_until"] and u["locked_until"] > now_str():
            result = "AUTH-08"
        elif not check_password_hash(u["password_hash"], pw):
            n = u["failed"] + 1
            until = (now() + timedelta(minutes=LOCK_MINUTES)).isoformat(sep=" ") if n >= 5 else None
            db.execute("UPDATE users SET failed=?,locked_until=? WHERE id=?", (0 if n >= 5 else n, until, u["id"]))
            result = "AUTH-08" if n >= 5 else "AUTH-07"
        else:
            db.execute("UPDATE users SET failed=0,locked_until=NULL WHERE id=?", (u["id"],))
    if result == "AUTH-07":
        fail("AUTH-07", "Email hoặc mật khẩu không đúng.", 401)
    if result == "AUTH-08":
        fail("AUTH-08", msg08, 403)
    if result == "AUTH-09":
        fail("AUTH-09", "Tài khoản của bạn đã bị khóa. Vui lòng liên hệ thủ thư.", 403)
    return start_session(u)


@app.post("/api/password")
def change_password():
    """Đổi mật khẩu cho tài khoản đang đăng nhập; mật khẩu mới phải khác mật khẩu hiện tại."""
    if g.user is None:
        fail("AUTH-10", "Bạn không có quyền thực hiện thao tác này.", 401)
    d, uid = body(), g.user["id"]
    old, pw, again = (d.get(k) if isinstance(d.get(k), str) else "" for k in ("current", "password", "confirm"))
    errs = [("AUTH-01", f, f"Vui lòng nhập {n}.") for f, n, v in (
        ("current", "Mật khẩu hiện tại", old), ("password", "Mật khẩu mới", pw), ("confirm", "Nhập lại mật khẩu mới", again)) if not v]
    if pw and not (8 <= len(pw) <= 32 and any(c.isalpha() for c in pw) and any(c.isdigit() for c in pw)):
        errs.append(("AUTH-05", "password", "Mật khẩu phải từ 8 đến 32 ký tự, gồm cả chữ và số."))
    if pw and again and pw != again:
        errs.append(("AUTH-06", "confirm", "Mật khẩu nhập lại không khớp."))
    if errs:
        raise Fail(*errs)
    wrong = locked = same = False
    with tx() as db:
        u = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not check_password_hash(u["password_hash"], old):
            wrong, n = True, u["failed"] + 1
            locked = n >= 5
            until = (now() + timedelta(minutes=LOCK_MINUTES)).isoformat(sep=" ") if locked else None
            db.execute("UPDATE users SET failed=?,locked_until=? WHERE id=?", (0 if locked else n, until, uid))
            if locked:
                db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        elif old == pw:
            same = True
        else:
            db.execute("UPDATE users SET password_hash=?,failed=0,locked_until=NULL WHERE id=?", (generate_password_hash(pw), uid))
            db.execute("DELETE FROM sessions WHERE user_id=? AND sid<>?", (uid, session.get("sid")))
    if locked:
        session.clear()
        fail("AUTH-08", "Bạn đã nhập sai mật khẩu 5 lần liên tiếp. Vui lòng thử lại sau 15 phút.", 403)
    if wrong:
        fail("", "Mật khẩu hiện tại không đúng.", field="current")
    if same:
        fail("", "Mật khẩu mới phải khác mật khẩu hiện tại.", field="password")
    return jsonify({"message": "Đổi mật khẩu thành công."})


@app.post("/api/demo")
def demo():
    email = DEMO_EMAIL.get(str(body().get("role")))
    if not DEMO_LOGIN or not email:
        fail("", "Tài khoản demo không khả dụng.", 404)
    u = get_db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if u is None:
        fail("", "Tài khoản demo không khả dụng.", 404)
    if u["locked"]:
        fail("AUTH-09", "Tài khoản của bạn đã bị khóa. Vui lòng liên hệ thủ thư.", 403)
    return start_session(u)


@app.post("/api/logout")
def logout():
    end_session()
    return jsonify({"ok": True})


@app.get("/api/me")
def me():
    return jsonify({"user": user_json(g.user) if g.user else None, "demo": DEMO_LOGIN, "categories": CATEGORIES,
                    "today": today().strftime("%d/%m/%Y")})


# ----------------------------------------------------------------- UC-04 → UC-06: sách
BOOK_SQL = f"""SELECT b.*, (SELECT COUNT(*) FROM loans l WHERE l.book_id=b.id AND l.status IN {OPEN}) AS used FROM books b"""


def book_json(b):
    left = max(b["copies"] - b["used"], 0)
    return {"code": f"S{b['id']:05d}", "title": b["title"], "author": b["author"], "category": b["category"],
            "publisher": b["publisher"], "year": b["year"], "copies": b["copies"], "available": left, "shelf": b["shelf"],
            "status": "stopped" if not b["active"] else "available" if left else "out"}


def find_id(code, prefix, width):
    m = re.fullmatch(prefix + r"([0-9]{%d,9})" % width, code or "")
    return int(m.group(1)) if m else 0


def is_admin():
    return g.user is not None and g.user["role"] == "ADMIN"


@app.get("/api/books")
def books():
    q, cat = (request.args.get("q") or "").strip()[:100], request.args.get("category") or ""
    page, per, off = page_args(10)
    where, args = ["1=1"] if is_admin() else ["b.active=1"], []
    if fold(q):
        where.append("(b.title_norm LIKE ? ESCAPE '\\' OR b.author_norm LIKE ? ESCAPE '\\')")
        args += [like(q)] * 2
    if cat:
        where.append("b.category=?")
        args.append(cat)
    w = " WHERE " + " AND ".join(where)
    db = get_db()
    total = db.execute("SELECT COUNT(*) FROM books b" + w, args).fetchone()[0]
    rows = db.execute(BOOK_SQL + w + " ORDER BY b.title_norm, b.title, b.id LIMIT ? OFFSET ?", args + [per, off])
    return jsonify({"items": [book_json(r) for r in rows], "total": total, "page": page, "per": per})


@app.get("/api/books/<code>")
def book_detail(code):
    db = get_db()
    b = db.execute(BOOK_SQL + " WHERE b.id=?", (find_id(code, "S", 5),)).fetchone()
    if b is None or not (b["active"] or is_admin()):
        fail("BOOK-09", "Sách không tồn tại hoặc đã ngừng phục vụ.", 404)
    out = book_json(b)
    if out["status"] == "out":
        out["expected"] = vn(db.execute("SELECT MIN(due_date) FROM loans WHERE book_id=? AND status='borrowing' AND due_date>=?",
                                        (b["id"], today().isoformat())).fetchone()[0])
    return jsonify(out)


def parse_book(d):
    v = {k: text(d, k) for k in ("title", "author", "category", "publisher", "year", "copies", "shelf")}
    errs = [("BOOK-01", f, f"Vui lòng nhập {n}.") for f, n in (
        ("title", "Tên sách"), ("author", "Tác giả"), ("category", "Thể loại"), ("copies", "Tổng số bản")) if not v[f]]
    if len(v["title"]) > 200:
        errs.append(("BOOK-02", "title", "Tên sách không được vượt quá 200 ký tự."))
    for f in ("author", "publisher"):
        if len(v[f]) > 100:
            errs.append(("BOOK-11", f, "Tác giả và Nhà xuất bản không được vượt quá 100 ký tự."))
    if v["category"] and v["category"] not in CATEGORIES:
        errs.append(("BOOK-10", "category", "Vui lòng chọn thể loại trong danh sách."))
    if v["year"] and not (re.fullmatch(r"[0-9]{4}", v["year"]) and 1900 <= int(v["year"]) <= today().year):
        errs.append(("BOOK-04", "year", "Năm xuất bản phải từ 1900 đến năm hiện tại."))
    if v["copies"] and not (re.fullmatch(r"[0-9]{1,3}", v["copies"]) and int(v["copies"]) >= 1):
        errs.append(("BOOK-05", "copies", "Tổng số bản phải là số nguyên từ 1 đến 999."))
    if len(v["shelf"]) > 20:
        errs.append(("BOOK-12", "shelf", "Vị trí kệ không được vượt quá 20 ký tự."))
    if errs:
        raise Fail(*errs)
    v["year"], v["copies"] = int(v["year"]) if v["year"] else None, int(v["copies"])
    return v


def check_dup(db, v, skip=0):
    key = lambda s: " ".join(s.casefold().split())
    for r in db.execute("SELECT id,title,author FROM books WHERE title_norm=? AND year IS ? AND id<>?", (fold(v["title"]), v["year"], skip)):
        if key(r["title"]) == key(v["title"]) and key(r["author"]) == key(v["author"]):
            fail("BOOK-03", "Sách này đã tồn tại trong danh mục.", 409, "title")


@app.post("/api/admin/books")
def book_add():
    need("ADMIN")
    v = parse_book(body())
    with tx() as db:
        check_dup(db, v)
        bid = add_book(db, **v)
    return jsonify({"message": f"Đã thêm sách S{bid:05d}."}), 201


def lock_book(db, code):
    b = db.execute(BOOK_SQL + " WHERE b.id=?", (find_id(code, "S", 5),)).fetchone()
    if b is None:
        fail("BOOK-09", "Sách không tồn tại hoặc đã ngừng phục vụ.", 404)
    return b


@app.put("/api/admin/books/<code>")
def book_edit(code):
    need("ADMIN")
    v = parse_book(body())
    with tx() as db:
        b = lock_book(db, code)
        check_dup(db, v, b["id"])
        if v["copies"] < b["used"]:
            fail("BOOK-06", f"Tổng số bản không được nhỏ hơn số bản đang được mượn hoặc giữ chỗ ({b['used']}).", 409, "copies")
        db.execute("UPDATE books SET title=?,author=?,category=?,publisher=?,year=?,copies=?,shelf=?,title_norm=?,author_norm=? WHERE id=?",
                   (v["title"], v["author"], v["category"], v["publisher"], v["year"], v["copies"], v["shelf"],
                    fold(v["title"]), fold(v["author"]), b["id"]))
        if v["title"] != b["title"]:
            for x in db.execute("SELECT id,reader_name FROM loans WHERE book_id=?", (b["id"],)).fetchall():
                db.execute("UPDATE loans SET search=? WHERE id=?", (fold(f"PM{x['id']:06d} | {x['reader_name']} | {v['title']}"), x["id"]))
    return jsonify({"message": "Đã lưu thông tin sách."})


@app.post("/api/admin/books/<code>/<any(stop,reopen):action>")
def book_toggle(code, action):
    need("ADMIN")
    with tx() as db:
        b = lock_book(db, code)
        if action == "stop" and b["used"]:
            fail("BOOK-07", "Không thể ngừng phục vụ vì sách còn phiếu chờ duyệt, đang mượn hoặc quá hạn.", 409)
        db.execute("UPDATE books SET active=? WHERE id=?", (int(action == "reopen"), b["id"]))
    return jsonify({"message": "Đã ngừng phục vụ sách." if action == "stop" else "Đã mở lại phục vụ sách."})


# ----------------------------------------------------------------- UC-07 → UC-09: bạn đọc mượn sách
LOAN_SQL = "SELECT l.*, b.title, u.code AS reader_code FROM loans l JOIN books b ON b.id=l.book_id JOIN users u ON u.id=l.user_id"


def loan_json(x, admin=False):
    t = today()
    due = date.fromisoformat(x["due_date"])
    end = date.fromisoformat(x["return_date"]) if x["return_date"] else t
    late = max((end - due).days, 0) if x["status"] in ("borrowing", "returned") else 0
    o = {"code": f"PM{x['id']:06d}", "book_code": f"S{x['book_id']:05d}", "title": x["title"], "borrow_date": vn(x["borrow_date"]),
         "due_date": vn(x["due_date"]), "return_date": vn(x["return_date"]), "note": x["note"], "reject_reason": x["reject_reason"],
         "status": "overdue" if x["status"] == "borrowing" and late else x["status"], "overdue_days": late,
         "days_left": (due - t).days if x["status"] == "borrowing" and not late else None}
    if admin:
        o.update({k: x[k] for k in ("reader_code", "reader_name", "phone", "email", "librarian_note", "processed_by", "version")})
    return o


def status_where(where, args, s):
    t = today().isoformat()
    if s == "overdue":
        where.append("l.status='borrowing' AND l.due_date<?")
        args.append(t)
    elif s == "borrowing":
        where.append("l.status='borrowing' AND l.due_date>=?")
        args.append(t)
    elif s in ("pending", "returned", "cancelled"):
        where.append("l.status=?")
        args.append(s)


def loan_page(where, args, order, per, admin=False):
    page, per, off = page_args(per)
    w = " WHERE " + " AND ".join(where)
    db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM loans l{w}", args).fetchone()[0]
    rows = db.execute(f"{LOAN_SQL}{w} ORDER BY {order} LIMIT ? OFFSET ?", args + [per, off])
    return {"items": [loan_json(r, admin) for r in rows], "total": total, "page": page, "per": per}


@app.post("/api/loans")
def loan_add():
    if g.user is None:
        fail("BORR-01", "Vui lòng đăng nhập để đăng ký mượn sách.", 401)
    u, d = need("READER"), body()
    name, phone, email, note = text(d, "reader_name"), text(d, "phone"), text(d, "email").lower(), text(d, "note")
    s_from, s_due = text(d, "borrow_date"), text(d, "due_date")
    errs = [("BORR-02", f, f"Vui lòng nhập {n}.") for f, n, v in (
        ("reader_name", "Họ và tên", name), ("phone", "Số điện thoại", phone), ("email", "Email", email),
        ("borrow_date", "Ngày mượn", s_from), ("due_date", "Hạn trả", s_due)) if not v]
    if name and not ok_name(name):
        errs.append(("", "reader_name", NAME_MSG))
    contact = "Thông tin liên hệ không hợp lệ. Số điện thoại phải gồm 10 chữ số và bắt đầu bằng số 0."
    if phone and not ok_phone(phone):
        errs.append(("BORR-03", "phone", contact))
    if email and not ok_email(email):
        errs.append(("BORR-03", "email", contact))
    start, due = parse_date(s_from), parse_date(s_due)
    if s_from and not (start and today() <= start <= today() + timedelta(days=7)):
        errs.append(("BORR-05", "borrow_date", "Ngày mượn phải từ hôm nay và không quá 7 ngày sau."))
    if s_due and not (due and (start is None or 1 <= (due - start).days <= 30)):
        errs.append(("BORR-06", "due_date", "Hạn trả phải sau ngày mượn và không quá 30 ngày kể từ ngày mượn."))
    if len(note) > 255:
        errs.append(("", "note", "Ghi chú không được vượt quá 255 ký tự."))
    if errs:
        raise Fail(*errs)
    with tx() as db:
        b = db.execute(BOOK_SQL + " WHERE b.id=? AND b.active=1", (find_id(text(d, "book"), "S", 5),)).fetchone()
        if b is None:
            fail("BOOK-09", "Sách không tồn tại hoặc đã ngừng phục vụ.", 404)
        mine = db.execute(f"SELECT book_id,status,due_date FROM loans WHERE user_id=? AND status IN {OPEN}", (u["id"],)).fetchall()
        if any(m["book_id"] == b["id"] for m in mine):
            fail("BORR-09", "Bạn đã đăng ký mượn sách này và chưa hoàn tất.", 409)
        if b["used"] >= b["copies"]:
            fail("BORR-04", "Sách đã được mượn hết. Vui lòng chọn sách khác hoặc quay lại sau.", 409)
        if any(m["status"] == "borrowing" and m["due_date"] < today().isoformat() for m in mine):
            fail("BORR-08", "Bạn đang có sách quá hạn. Vui lòng trả sách trước khi mượn thêm.", 409)
        if len(mine) >= MAX_OPEN_LOANS:
            fail("BORR-07", "Bạn đang có 3 phiếu mượn chưa hoàn tất, không thể đăng ký thêm.", 409)
        lid = add_loan(db, u["id"], b["id"], start, due, "pending", note=note, contact=(name, phone, email))
    return jsonify({"code": f"PM{lid:06d}", "message": f"Đăng ký mượn sách thành công! Mã phiếu: PM{lid:06d}"}), 201


@app.get("/api/loans/mine")
def loans_mine():
    u = need("READER")
    where, args = ["l.user_id=?"], [u["id"]]
    status_where(where, args, request.args.get("status"))
    out = loan_page(where, args, "l.id DESC", 10)
    out["overdue"] = get_db().execute("SELECT COUNT(*) FROM loans WHERE user_id=? AND status='borrowing' AND due_date<?",
                                      (u["id"], today().isoformat())).fetchone()[0]
    return jsonify(out)


def own_loan(db, code):
    x = db.execute(LOAN_SQL + " WHERE l.id=?", (find_id(code, "PM", 6),)).fetchone()
    if x is None:
        fail("LOAN-01", "Không tìm thấy phiếu mượn.", 404)
    if x["user_id"] != g.user["id"]:
        fail("BORR-11", "Bạn không có quyền xem phiếu này.", 403)
    return x


@app.get("/api/loans/<code>")
def loan_view(code):
    need("READER")
    return jsonify(loan_json(own_loan(get_db(), code)))


@app.post("/api/loans/<code>/cancel")
def loan_cancel(code):
    need("READER")
    with tx() as db:
        x = own_loan(db, code)
        if x["status"] != "pending":
            fail("BORR-10", "Chỉ có thể hủy phiếu đang ở trạng thái Chờ duyệt.", 409)
        db.execute("UPDATE loans SET status='cancelled',version=version+1 WHERE id=?", (x["id"],))
    return jsonify({"message": f"Đã hủy đăng ký {code}."})


# ----------------------------------------------------------------- UC-10 → UC-12: quản lý mượn/trả
@app.get("/api/admin/loans")
def admin_loans():
    need("ADMIN")
    where, args, s = ["1=1"], [], request.args.get("status")
    status_where(where, args, s)
    q = (request.args.get("q") or "").strip()[:100]
    if fold(q):
        where.append("l.search LIKE ? ESCAPE '\\'")
        args.append(like(q))
    return jsonify(loan_page(where, args, "l.due_date, l.id" if s == "overdue" else "l.id DESC", 20, True))


@app.post("/api/admin/loans/<code>/<any(approve,reject,return,note):action>")
def loan_process(code, action):
    admin, d = need("ADMIN"), body()
    note, reason = text(d, "librarian_note"), text(d, "reject_reason")
    too_long = "Ghi chú và lý do từ chối không được vượt quá 255 ký tự."
    if len(note) > 255:
        fail("LOAN-07", too_long, field="librarian_note")
    if action == "reject" and not reason:
        fail("LOAN-03", "Vui lòng nhập lý do từ chối.", field="reject_reason")
    if len(reason) > 255:
        fail("LOAN-07", too_long, field="reject_reason")
    with tx() as db:
        x = db.execute("SELECT * FROM loans WHERE id=?", (find_id(code, "PM", 6),)).fetchone()
        if x is None:
            fail("LOAN-01", "Không tìm thấy phiếu mượn.", 404)
        if "version" in d and d["version"] != x["version"]:
            fail("LOAN-06", "Phiếu đã được cập nhật bởi người khác. Vui lòng tải lại trang.", 409)
        note = note if "librarian_note" in d else x["librarian_note"]
        upd = {"librarian_note": note}
        if action in ("approve", "reject"):
            if x["status"] != "pending":
                fail("LOAN-02", "Chỉ có thể duyệt hoặc từ chối phiếu đang ở trạng thái Chờ duyệt.", 409)
            upd["processed_by"] = admin["full_name"]
            upd.update({"status": "borrowing", "approved_at": now_str()} if action == "approve"
                       else {"status": "cancelled", "reject_reason": reason})
            msg = "Đã duyệt phiếu." if action == "approve" else "Đã từ chối phiếu."
        elif action == "return":
            if x["status"] != "borrowing":
                fail("LOAN-04", "Chỉ có thể đánh dấu đã trả cho phiếu đang mượn hoặc quá hạn.", 409)
            back = parse_date(text(d, "return_date")) if "return_date" in d else today()
            if back is None or not x["borrow_date"] <= back.isoformat() <= today().isoformat():
                fail("LOAN-05", "Ngày trả phải từ ngày mượn đến hôm nay.", field="return_date")
            upd.update({"status": "returned", "return_date": back.isoformat(), "processed_by": admin["full_name"]})
            msg = "Đã ghi nhận trả sách."
        else:
            msg = "Đã lưu ghi chú."
        db.execute(f"UPDATE loans SET {','.join(k + '=?' for k in upd)},version=version+1 WHERE id=?", [*upd.values(), x["id"]])
    return jsonify({"message": msg})


# ----------------------------------------------------------------- UC-13 → UC-15: bạn đọc
def reader_json(u):
    st = "locked" if u["locked"] else "temp" if u["locked_until"] and u["locked_until"] > now_str() else "active"
    return {**user_json(u), "created": vn(u["created_at"][:10]), "status": st, "lock_reason": u["lock_reason"]}


@app.get("/api/admin/readers")
def readers():
    need("ADMIN")
    where, args = "WHERE u.role='READER'", []
    q = (request.args.get("q") or "").strip()[:100]
    if fold(q):
        where += " AND u.search LIKE ? ESCAPE '\\'"
        args.append(like(q))
    page, per, off = page_args(20)
    db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM users u {where}", args).fetchone()[0]
    rows = db.execute(f"SELECT u.*,(SELECT COUNT(*) FROM loans l WHERE l.user_id=u.id AND l.status IN {OPEN}) AS open_loans"
                      f" FROM users u {where} ORDER BY u.created_at DESC,u.id DESC LIMIT ? OFFSET ?", args + [per, off])
    return jsonify({"items": [{**reader_json(r), "open_loans": r["open_loans"]} for r in rows], "total": total, "page": page, "per": per})


def find_reader(db, code):
    u = db.execute("SELECT * FROM users WHERE code=?", (code,)).fetchone()
    if u is None:
        fail("USER-01", "Không tìm thấy bạn đọc.", 404)
    return u


@app.get("/api/admin/readers/<code>")
def reader_detail(code):
    need("ADMIN")
    db = get_db()
    u = find_reader(db, code)
    if u["role"] != "READER":
        fail("USER-01", "Không tìm thấy bạn đọc.", 404)
    where, args = ["l.user_id=?"], [u["id"]]
    status_where(where, args, request.args.get("status"))
    t = today().isoformat()
    one = lambda cond, *a: db.execute(f"SELECT COUNT(*) FROM loans WHERE user_id=?{cond}", (u["id"], *a)).fetchone()[0]
    logs = db.execute("SELECT * FROM lock_logs WHERE user_id=? ORDER BY id DESC LIMIT 20", (u["id"],))
    return jsonify({
        "reader": reader_json(u), "history": loan_page(where, args, "l.borrow_date DESC,l.id DESC", 10),
        "all_loans": one(""), "borrow_count": one(" AND approved_at IS NOT NULL"),
        "overdue_count": one(" AND ((status='borrowing' AND due_date<?) OR (status='returned' AND return_date>due_date))", t),
        "logs": [{k: r[k] for k in ("action", "reason", "actor")} | {"at": vn(r["created_at"][:10]) + r["created_at"][10:16]} for r in logs]})


@app.post("/api/admin/readers/<code>/<any(lock,unlock):action>")
def reader_lock(code, action):
    admin, reason = need("ADMIN"), text(body(), "reason")
    with tx() as db:
        u = find_reader(db, code)
        if u["role"] == "ADMIN":
            fail("USER-04", "Không thể khóa tài khoản thủ thư.", 403)
        if action == "lock":
            if not reason:
                fail("USER-03", "Vui lòng nhập lý do khóa tài khoản.", field="reason")
            if len(reason) > 255:
                fail("USER-06", "Lý do khóa không được vượt quá 255 ký tự.", field="reason")
        else:
            reason = ""
        db.execute("UPDATE users SET locked=?,lock_reason=?,failed=0,locked_until=NULL WHERE id=?", (int(action == "lock"), reason, u["id"]))
        db.execute("INSERT INTO lock_logs(user_id,action,reason,actor,created_at) VALUES(?,?,?,?,?)",
                   (u["id"], "Khóa" if action == "lock" else "Mở khóa", reason, admin["full_name"], now_str()))
    return jsonify({"message": "Đã khóa tài khoản." if action == "lock" else "Đã mở khóa tài khoản."})


# ----------------------------------------------------------------- UC-16, UC-17: thống kê
@app.get("/api/admin/stats")
def stats():
    need("ADMIN")
    one = lambda sql, *a: get_db().execute(sql, a).fetchone()[0]
    return jsonify({
        "titles": one("SELECT COUNT(*) FROM books WHERE active=1"),
        "borrowed": one("SELECT COUNT(*) FROM loans WHERE status='borrowing'"),
        "overdue": one("SELECT COUNT(*) FROM loans WHERE status='borrowing' AND due_date<?", today().isoformat()),
        "pending": one("SELECT COUNT(*) FROM loans WHERE status='pending'"),
        "readers": one("SELECT COUNT(*) FROM users WHERE role='READER'")})


@app.get("/api/admin/top-books")
def top_books():
    need("ADMIN")
    a, t = request.args, today()
    start = parse_date(a["from"].strip()) if "from" in a else t.replace(day=1)
    end = parse_date(a["to"].strip()) if "to" in a else t
    bad = [("STAT-04", f, "Ngày không hợp lệ. Vui lòng nhập theo dạng dd/mm/yyyy.") for f, v in (("from", start), ("to", end)) if v is None]
    if bad:
        raise Fail(*bad)
    if end > t:
        fail("STAT-02", "Đến ngày không được sau hôm nay.", field="to")
    if start > end:
        fail("STAT-01", "Từ ngày phải nhỏ hơn hoặc bằng Đến ngày.", field="from")
    if (end - start).days + 1 > 366:
        fail("STAT-03", "Khoảng thời gian thống kê không được vượt quá 366 ngày.", field="from")
    n = int(a["top"]) if a.get("top") in ("5", "10", "20") else 10
    rows = get_db().execute(
        "SELECT b.title,b.author,COUNT(*) AS n FROM loans l JOIN books b ON b.id=l.book_id WHERE l.approved_at IS NOT NULL"
        " AND l.borrow_date BETWEEN ? AND ? GROUP BY b.id ORDER BY n DESC,b.title_norm LIMIT ?", (start.isoformat(), end.isoformat(), n))
    return jsonify({"items": [{"title": r["title"], "author": r["author"], "count": r["n"]} for r in rows]})


init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
