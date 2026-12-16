import os
import requests
import urllib.parse
from flask import Flask, render_template, request, redirect, send_from_directory
import secrets
import re
import psycopg2
from psycopg2.extras import RealDictCursor

app = Flask(__name__, template_folder='template')
from werkzeug.utils import secure_filename
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
DATABASE_URL = os.environ.get("DATABASE_URL")
MY_PHONE = "254740858853"
MY_APIKEY = "7791945"
SITE_URL = "https://botswana-smart-loan-rmcd.onrender.com"

def get_db():
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS applications (
            id SERIAL PRIMARY KEY,
            full_name TEXT,
            phone TEXT,
            amount TEXT,
            income TEXT,
            purpose TEXT,
            status TEXT DEFAULT 'Pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS income TEXT")
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS purpose TEXT")
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'Pending'")
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS dob TEXT")
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS employment_status TEXT")
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS income_file TEXT")
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS id_front_file TEXT")
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS id_back_file TEXT")
    cur.execute("""
    ALTER TABLE applications
    ADD COLUMN IF NOT EXISTS approval_token TEXT
    """)
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS months TEXT")
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS interest TEXT")
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS total_pay TEXT")
    cur.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS monthly_payment TEXT")
    conn.commit()
    cur.close()
    conn.close()

init_db()

def send_whatsapp(to_phone, message):
    try:
        clean = re.sub(r"\D", "", str(to_phone))
        if clean.startswith("0"):
            clean = "267" + clean[1:]
        elif len(clean) == 8:
            clean = "267" + clean
        url = "https://api.callmebot.com/whatsapp.php?phone=254740858853&text=This+is+a+test&apikey=7791945"
        response = requests.get(
            url,
            params={
                "phone": clean,
                "text": message,
                "apikey": MY_APIKEY
            },
            timeout=15
        )
        print("WhatsApp response:", response.status_code, response.text, flush=True)
        return response.ok
    except Exception as e:
        print("WhatsApp sending failed:", e, flush=True)
        return False

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/apply", methods=["GET", "POST"])
def apply():
    if request.method == "POST":
        full_name = request.form.get("full_name")
        phone = request.form.get("phone")
        amount = request.form.get("amount")
        months = request.form.get("months") or "1"
        try:
            amt_f = float(amount or 0)
            months_f = float(months or 1)
            interest_f = amt_f * 0.03 * months_f
            total_f = amt_f + interest_f
            monthly_f = total_f / months_f if months_f else total_f
        except:
            interest_f = 0
            total_f = 0
            monthly_f = 0
        income = request.form.get("income")
        purpose = request.form.get("purpose")
        dob = request.form.get("dob")
        employment_status = request.form.get("employment_status")
        income_doc = request.files.get("income_file")
        id_front = request.files.get("id_front_file")
        id_back = request.files.get("id_back_file")
        income_name = ""
        id_front_name = ""
        id_back_name = ""
        if income_doc and income_doc.filename and allowed_file(income_doc.filename):
            income_name = secrets.token_hex(8) + "_" + secure_filename(income_doc.filename)
            income_doc.save(os.path.join(app.config["UPLOAD_FOLDER"], income_name))
        if id_front and id_front.filename and allowed_file(id_front.filename):
            id_front_name = secrets.token_hex(8) + "_" + secure_filename(id_front.filename)
            id_front.save(os.path.join(app.config["UPLOAD_FOLDER"], id_front_name))
        if id_back and id_back.filename and allowed_file(id_back.filename):
            id_back_name = secrets.token_hex(8) + "_" + secure_filename(id_back.filename)
            id_back.save(os.path.join(app.config["UPLOAD_FOLDER"], id_back_name))
        print(f"NEW APPLICATION: {full_name}, {phone}, {amount}, {income}, {purpose}", flush=True)
        try:
            conn = get_db()
            cur = conn.cursor()
            cur.execute("INSERT INTO applications (full_name, phone, amount, income, purpose, status, dob, employment_status, income_file, id_front_file, id_back_file, months, interest, total_pay, monthly_payment) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", (full_name, phone, amount, income, purpose, 'Pending', dob, employment_status, income_name, id_front_name, id_back_name, months, str(round(interest_f,2)), str(round(total_f,2)), str(round(monthly_f,2))))
            conn.commit()
            cur.close()
            conn.close()
        except Exception as e:
            print(f"DB save failed: {e}", flush=True)
        msg = f"NEW LOAN APPLICATION\nName: {full_name}\nPhone: {phone}\nAmount: P{amount}\nMonths: {months}\nInterest: P{round(interest_f,2)}\nTotal: P{round(total_f,2)}\nMonthly: P{round(monthly_f,2)}\nPurpose: {purpose}\nTap to approve: {SITE_URL}/admin"
        send_whatsapp(MY_PHONE, msg)
        return redirect("/success")
    return render_template("apply.html")

@app.route("/requirements")
def requirements():
    return render_template("requirements.html")

@app.route("/admin")
def admin():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM applications ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("admin.html", applications=rows)

@app.route("/admin/approve/<int:app_id>", methods=["POST"])
def approve(app_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE applications SET status='Approved' WHERE id=%s", (app_id,))
    conn.commit()
    cur.close()
    conn.close()
    return redirect("/admin")

@app.route("/admin/decline/<int:app_id>", methods=["POST"])
def decline(app_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE applications SET status='Declined' WHERE id=%s", (app_id,))
    conn.commit()
    cur.close()
    conn.close()
    return redirect("/admin")

@app.route("/success")
def success():
    return render_template("success.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)
