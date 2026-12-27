import os, sqlite3, secrets
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory, abort
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash
from urllib.parse import quote

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-deploying")
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(__file__), "uploads")
DB = os.path.join(os.path.dirname(__file__), "global.db")
ALLOWED = {"pdf"}

SERVICES = [
    ("translation", "ترجمه و ترجمانی", "Translation & Interpretation", "ترجمه دری و انگلیسی، اسناد اداری، رزومه و ترجمانی آنلاین."),
    ("database", "ساخت دیتابیس", "Database Development", "طراحی دیتابیس شاگردان، مشتریان، پرداخت‌ها، حاضری و سیستم‌های مدیریتی."),
    ("web", "طراحی وب‌سایت", "Website Development", "وب‌سایت شرکتی، آموزشی، فروشگاهی و صفحات سازگار با موبایل."),
    ("cv", "ساخت CV و رزومه", "CV & Resume", "ساخت و اصلاح CV، نامه درخواست کار و پروفایل حرفه‌ای."),
    ("design", "طراحی گرافیک", "Graphic Design", "طراحی لوگو، بنر، پوستر و محتوای شبکه‌های اجتماعی."),
    ("english", "آموزش زبان انگلیسی", "English Education", "آموزش انگلیسی از مبتدی تا پیشرفته و تقویت مکالمه و شنیداری."),
    ("it", "خدمات کمپیوتر و IT", "Computer & IT Services", "نصب نرم‌افزار، Microsoft Office و رفع مشکلات نرم‌افزاری."),
]
TEXT = {
"fa": {"home":"صفحه اصلی","services":"خدمات ما","jobs":"یافتن کار","about":"درباره ما","contact":"تماس با ما","hero":"مهارت‌ها و فرصت‌ها، در یکجا","sub":"خدمات دیجیتال، ترجمه، آموزش و فرصت‌های کاری","order":"درخواست خدمات","find":"درخواست یافتن کار","name":"نام کامل","email":"ایمیل","phone":"شماره واتساپ","details":"توضیحات","skill":"مهارت‌ها","experience":"سابقه کاری","position":"وظیفه موردنظر","cvfile":"آپلود CV (PDF)","send":"ارسال درخواست","required":"این بخش الزامی است.","success":"درخواست شما ثبت شد. با شما تماس گرفته می‌شود.","abouttext":"GLOBAL یک پلتفرم خدمات دیجیتال، آموزشی و کاریابی است. درخواست‌ها بررسی می‌شوند و ثبت درخواست به معنی تضمین استخدام نیست."},
"en": {"home":"Home","services":"Our Services","jobs":"Find a Job","about":"About","contact":"Contact","hero":"Skills and opportunities, connected","sub":"Digital services, translation, education and career opportunities","order":"Request a Service","find":"Apply for a Job","name":"Full name","email":"Email","phone":"WhatsApp number","details":"Details","skill":"Skills","experience":"Work experience","position":"Desired position","cvfile":"Upload CV (PDF)","send":"Submit request","required":"This field is required.","success":"Your request was received.","abouttext":"GLOBAL is a digital services, education and job application platform. Applications are reviewed; submission does not guarantee employment."},
"ps": {"home":"کور","services":"زموږ خدمتونه","jobs":"د کار موندل","about":"زموږ په اړه","contact":"اړیکه","hero":"مهارتونه او فرصتونه، په یوه ځای کې","sub":"ډیجیټلي خدمتونه، ژباړه، زده کړه او کاري فرصتونه","order":"د خدمت غوښتنه","find":"د کار غوښتنلیک","name":"بشپړ نوم","email":"برېښنالیک","phone":"د واټساپ شمېره","details":"جزیات","skill":"مهارتونه","experience":"کاري تجربه","position":"غوښتل شوې دنده","cvfile":"CV پورته کړئ (PDF)","send":"غوښتنه ولېږئ","required":"دا برخه اړینه ده.","success":"ستاسو غوښتنه ثبت شوه.","abouttext":"GLOBAL د ډیجیټلي خدمتونو، زده کړو او د کار غوښتنلیکونو پلاتفورم دی. غوښتنلیک د دندې تضمین نه کوي."}
}

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS requests(
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, name TEXT NOT NULL,
            email TEXT, phone TEXT NOT NULL, service TEXT, position TEXT, skills TEXT,
            experience TEXT, details TEXT, cv_file TEXT, created_at TEXT NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS admins(
            id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL)""")
        if not con.execute("SELECT 1 FROM admins LIMIT 1").fetchone():
            user = os.environ.get("ADMIN_USERNAME", "admin")
            pw = os.environ.get("ADMIN_PASSWORD", "ChangeMe123!")
            con.execute("INSERT INTO admins(username,password_hash) VALUES(?,?)",
                        (user, generate_password_hash(pw)))

init_db()

def lang():
    value = request.args.get("lang") or session.get("lang") or "fa"
    if value not in TEXT: value = "fa"
    session["lang"] = value
    return value

@app.context_processor
def inject():
    l = session.get("lang", "fa")
    if l not in TEXT: l = "fa"
    return {"t": TEXT[l], "current_lang": l, "services": SERVICES}

@app.route("/")
def home():
    lang()
    return render_template("index.html")

@app.route("/language/<code>")
def set_language(code):
    if code in TEXT: session["lang"] = code
    return redirect(request.referrer or url_for("home"))

def save_request(kind):
    l = lang()
    name = request.form.get("name","").strip()
    phone = request.form.get("phone","").strip()
    if not name or not phone:
        flash(TEXT[l]["required"], "error")
        return False
    cv_name = None
    if kind == "job":
        f = request.files.get("cv")
        if f and f.filename:
            safe = secure_filename(f.filename)
            if not safe.lower().endswith(".pdf"):
                flash("CV must be a PDF file.", "error")
                return False
            cv_name = secrets.token_hex(8) + "_" + safe
            f.save(os.path.join(app.config["UPLOAD_FOLDER"], cv_name))
    with db() as con:
        con.execute("""INSERT INTO requests(kind,name,email,phone,service,position,skills,experience,details,cv_file,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (kind,name,request.form.get("email","").strip(),phone,
        request.form.get("service",""),request.form.get("position",""),request.form.get("skills",""),
        request.form.get("experience",""),request.form.get("details",""),cv_name,datetime.utcnow().isoformat()))
    flash(TEXT[l]["success"], "success")
    return True

@app.route("/request", methods=["POST"])
def service_request():
    if save_request("service"):
        return redirect(url_for("home") + "#contact")
    return redirect(url_for("home") + "#contact")

@app.route("/apply", methods=["POST"])
def apply():
    # Save the application in the database first, then open WhatsApp with
    # all text details pre-filled for the applicant to send to the site owner.
    if not save_request("job"):
        return redirect(url_for("home") + "#jobs")

    fields = [
        ("نام کامل", request.form.get("name", "").strip()),
        ("شماره واتساپ متقاضی", request.form.get("phone", "").strip()),
        ("ایمیل", request.form.get("email", "").strip() or "ارائه نشده"),
        ("وظیفه موردنظر", request.form.get("position", "").strip() or "مشخص نشده"),
        ("مهارت‌ها", request.form.get("skills", "").strip() or "ارائه نشده"),
        ("سابقه کاری", request.form.get("experience", "").strip() or "ارائه نشده"),
    ]
    message = "درخواست جدید کاریابی - GLOBAL\\n" + "\\n".join(
        f"{label}: {value}" for label, value in fields
    )
    cv = request.files.get("cv")
    if cv and cv.filename:
        message += "\\nCV: فایل PDF در سیستم سایت ثبت شده است؛ لطفاً از پنل مدیریت دریافت شود."
    whatsapp_url = "https://wa.me/93728420863?text=" + quote(message)
    return redirect(whatsapp_url)

def admin_required(fn):
    @wraps(fn)
    def wrapped(*a, **kw):
        if not session.get("admin"): return redirect(url_for("login"))
        return fn(*a, **kw)
    return wrapped

@app.route("/admin/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        with db() as con:
            row = con.execute("SELECT * FROM admins WHERE username=?", (request.form.get("username",""),)).fetchone()
        if row and check_password_hash(row["password_hash"], request.form.get("password","")):
            session["admin"] = True
            return redirect(url_for("dashboard"))
        flash("نام کاربری یا رمز عبور نادرست است.", "error")
    return render_template("login.html")

@app.route("/admin")
@admin_required
def dashboard():
    with db() as con:
        rows = con.execute("SELECT * FROM requests ORDER BY id DESC").fetchall()
    return render_template("admin.html", rows=rows)

@app.route("/admin/cv/<path:filename>")
@admin_required
def download_cv(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename, as_attachment=True)

@app.route("/admin/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.errorhandler(413)
def too_large(e):
    return "File too large. Maximum size is 8 MB.", 413

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
