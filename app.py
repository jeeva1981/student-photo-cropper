from flask import Flask, request, send_file, render_template_string, jsonify, session, redirect, url_for
import fitz
from PIL import Image
import io
import re
import os
import shutil
import tempfile
import base64
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "umis_admin_secret_2026")

ADMIN_PIN = "ADMIN2026"

# ஆரம்ப நிலை Access Codes
ALLOWED_PINS = {
    "ADMIN2026": "Kasi Jeeva (Admin)",
    "FAC01": "Faculty 1",
    "FAC02": "Faculty 2",
    "FAC03": "Faculty 3",
    "FAC04": "Faculty 4",
    "FAC05": "Faculty 5"
}

# பயன்பாட்டு விவரங்களைச் சேமிக்க
USAGE_LOGS = []

def get_ist_time():
    ist = datetime.utcnow() + timedelta(hours=5, minutes=30)
    return ist.strftime("%d-%m-%Y %I:%M:%S %p")

def add_log(user, pin, action, status="SUCCESS"):
    USAGE_LOGS.insert(0, {
        "time": get_ist_time(),
        "user": user,
        "pin": pin,
        "action": action,
        "status": status
    })
    if len(USAGE_LOGS) > 200:
        USAGE_LOGS.pop()

@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "POST, GET, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response

HTML_PAGE = """
<!DOCTYPE html>
<html lang="ta">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Student Photo Cropper</title>
    <style>
        body { font-family: Arial, sans-serif; background: #f4f7f6; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
        .card { background: #fff; padding: 30px; border-radius: 12px; box-shadow: 0 4px 15px rgba(0,0,0,0.1); width: 100%; max-width: 400px; text-align: center; }
        h2 { color: #0d6efd; margin-bottom: 20px; }
        input[type="file"] { margin: 15px 0; width: 100%; padding: 10px; border: 1px dashed #0d6efd; border-radius: 6px; box-sizing: border-box; }
        button { background: #198754; color: #fff; border: none; padding: 12px 20px; border-radius: 6px; font-size: 16px; cursor: pointer; width: 100%; font-weight: bold; }
        button:hover { background: #157347; }
        .note { font-size: 12px; color: #666; margin-top: 15px; }
        .admin-link { display: inline-block; margin-top: 15px; font-size: 13px; color: #0d6efd; text-decoration: none; }
    </style>
</head>
<body>
    <div class="card">
        <h2>Student Photo Cropper</h2>
        <p>Student Profile PDF-ஐ அப்லோட் செய்யவும்</p>
        <form action="/upload" method="post" enctype="multipart/form-data">
            <input type="file" name="pdf_file" accept=".pdf" required>
            <button type="submit">Photos Extract & Download ZIP</button>
        </form>
        <p class="note">அனைத்துப் படங்களும் 413x531 (Passport Size) அளவில் மாணவர் பெயரில் ZIP-ஆக டவுன்லோட் ஆகும்.</p>
        <a href="/admin" class="admin-link">Admin Dashboard →</a>
    </div>
</body>
</html>
"""

ADMIN_LOGIN_HTML = """
<!DOCTYPE html>
<html lang="ta">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Admin Login - UMIS Auto</title>
    <style>
        body { font-family: Arial, sans-serif; background: #eef2f5; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
        .card { background: #fff; padding: 30px; border-radius: 10px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); width: 320px; text-align: center; }
        h2 { color: #0d6efd; margin-bottom: 15px; }
        input { width: 100%; padding: 10px; margin: 10px 0; border: 1px solid #ccc; border-radius: 5px; box-sizing: border-box; }
        button { width: 100%; padding: 10px; background: #0d6efd; color: #fff; border: none; border-radius: 5px; font-weight: bold; cursor: pointer; }
        .err { color: #dc3545; font-size: 13px; margin-bottom: 10px; }
    </style>
</head>
<body>
    <div class="card">
        <h2>Admin Dashboard</h2>
        {% if error %}<div class="err">{{ error }}</div>{% endif %}
        <form method="post">
            <input type="password" name="admin_pin" placeholder="Admin PIN (ADMIN2026)" required>
            <button type="submit">Login</button>
        </form>
    </div>
</body>
</html>
"""

ADMIN_DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="ta">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>UMIS Admin Dashboard</title>
    <style>
        body { font-family: Arial, sans-serif; background: #f4f7f6; margin: 0; padding: 20px; }
        .container { max-width: 950px; margin: 0 auto; }
        .header { display: flex; justify-content: space-between; align-items: center; background: #0d6efd; color: #fff; padding: 15px 20px; border-radius: 8px; margin-bottom: 20px; }
        .header h2 { margin: 0; font-size: 20px; }
        .logout-btn { background: #dc3545; color: #fff; padding: 8px 14px; text-decoration: none; border-radius: 5px; font-size: 13px; font-weight: bold; }
        .box { background: #fff; padding: 20px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); margin-bottom: 20px; }
        h3 { margin-top: 0; color: #333; border-bottom: 2px solid #f0f0f0; padding-bottom: 8px; }
        .form-row { display: flex; gap: 10px; flex-wrap: wrap; }
        input { padding: 8px 12px; border: 1px solid #ccc; border-radius: 5px; flex: 1; min-width: 150px; }
        .add-btn { background: #198754; color: #fff; border: none; padding: 9px 18px; border-radius: 5px; cursor: pointer; font-weight: bold; }
        table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 14px; }
        th, td { border: 1px solid #e0e0e0; padding: 10px; text-align: left; }
        th { background: #f8f9fa; color: #333; }
        .del-btn { background: #dc3545; color: #fff; border: none; padding: 5px 10px; border-radius: 4px; cursor: pointer; font-size: 12px; }
        .badge-ok { background: #d1e7dd; color: #0f5132; padding: 3px 8px; border-radius: 4px; font-size: 12px; font-weight: bold; }
        .badge-err { background: #f8d7da; color: #842029; padding: 3px 8px; border-radius: 4px; font-size: 12px; font-weight: bold; }
        .note { font-size: 12px; color: #666; margin-top: 8px; }
    </style>
</head>
<body>
<div class="container">
    <div class="header">
        <h2>UMIS Auto Bus Pass - Admin Dashboard</h2>
        <a href="/admin?logout=1" class="logout-btn">Logout</a>
    </div>

    <div class="box">
        <h3>1. புதிய Faculty PIN சேர்க்க</h3>
        <form method="post" class="form-row">
            <input type="hidden" name="action" value="add_pin">
            <input type="text" name="new_pin" placeholder="புதிய PIN (உ-ம்: FAC06)" required>
            <input type="text" name="new_name" placeholder="பேராசிரியர் பெயர் (உ-ம்: Prof. Kumar)" required>
            <button type="submit" class="add-btn">+ சேர்க்கவும்</button>
        </form>
        <p class="note">குறிப்பு: Render Free Server 15 நிமிடம் பயன்படுத்தாமல் இருந்தால் தூங்கிவிடும்; அப்போது தற்காலிகமாகச் சேர்த்த PIN-கள் `app.py`-ல் உள்ள ஆரம்ப நிலைக்குத் திரும்பும்.</p>
    </div>

    <div class="box">
        <h3>2. அனுமதிக்கப்பட்ட PIN பட்டியல் ({{ pins|length }})</h3>
        <table>
            <tr>
                <th>Access Code (PIN)</th>
                <th>பெயர் (Faculty Name)</th>
                <th>செயல் (Action)</th>
            </tr>
            {% for p, name in pins.items() %}
            <tr>
                <td><strong>{{ p }}</strong></td>
                <td>{{ name }}</td>
                <td>
                    {% if p != admin_pin %}
                    <form method="post" style="display:inline;">
                        <input type="hidden" name="action" value="delete_pin">
                        <input type="hidden" name="del_pin" value="{{ p }}">
                        <button type="submit" class="del-btn">நிறுத்து (Block)</button>
                    </form>
                    {% else %}
                    <span style="color:#0d6efd; font-weight:bold;">Admin (Protected)</span>
                    {% endif %}
                </td>
            </tr>
            {% endfor %}
        </table>
    </div>

    <div class="box">
        <h3>3. பயன்பாட்டு விவரம் (Usage Logs)</h3>
        {% if logs %}
        <table>
            <tr>
                <th>நேரம் (IST)</th>
                <th>பயனர் (User)</th>
                <th>PIN</th>
                <th>விவரம் (Action)</th>
                <th>நிலை</th>
            </tr>
            {% for log in logs %}
            <tr>
                <td>{{ log.time }}</td>
                <td>{{ log.user }}</td>
                <td>{{ log.pin }}</td>
                <td>{{ log.action }}</td>
                <td>
                    {% if log.status == "SUCCESS" %}
                    <span class="badge-ok">Success</span>
                    {% else %}
                    <span class="badge-err">Denied</span>
                    {% endif %}
                </td>
            </tr>
            {% endfor %}
        </table>
        {% else %}
        <p style="color:#666;">இதுவரை எந்தப் பயன்பாடும் பதிவாகவில்லை.</p>
        {% endif %}
    </div>
</div>
</body>
</html>
"""

def extract_photos_from_pdf(pdf_bytes):
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    photos = []
    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text")
        match = re.search(r"Name of the Student\s*:\s*(.+)", text)
        if match:
            student_name = match.group(1).strip()
            safe_name = re.sub(r'[\\/*?:"<>|]', "", student_name)
        else:
            continue

        img_list = page.get_image_info(xrefs=True)
        for img_info in img_list:
            bbox = img_info["bbox"]
            w = bbox[2] - bbox[0]
            h = bbox[3] - bbox[1]
            if bbox[0] > 300 and bbox[1] < 350 and h > w:
                xref = img_info["xref"]
                base_image = doc.extract_image(xref)
                image = Image.open(io.BytesIO(base_image["image"]))
                passport_img = image.resize((413, 531), Image.Resampling.LANCZOS)
                
                img_byte_arr = io.BytesIO()
                passport_img.convert("RGB").save(img_byte_arr, format="JPEG", quality=95)
                photos.append((safe_name, img_byte_arr.getvalue()))
                break
    return photos

@app.route("/")
def index():
    return render_template_string(HTML_PAGE)

@app.route("/admin", methods=["GET", "POST"])
def admin_panel():
    if request.args.get("logout"):
        session.pop("is_admin", None)
        return redirect(url_for("admin_panel"))

    if not session.get("is_admin"):
        error = None
        if request.method == "POST":
            entered_pin = request.form.get("admin_pin", "").strip()
            if entered_pin == ADMIN_PIN:
                session["is_admin"] = True
                return redirect(url_for("admin_panel"))
            else:
                error = "தவறான Admin PIN!"
        return render_template_string(ADMIN_LOGIN_HTML, error=error)

    if request.method == "POST":
        action = request.form.get("action")
        if action == "add_pin":
            new_pin = request.form.get("new_pin", "").strip()
            new_name = request.form.get("new_name", "").strip()
            if new_pin and new_name:
                ALLOWED_PINS[new_pin] = new_name
                add_log("Admin", ADMIN_PIN, f"Added PIN: {new_pin} ({new_name})", "SUCCESS")
        elif action == "delete_pin":
            del_pin = request.form.get("del_pin", "").strip()
            if del_pin in ALLOWED_PINS and del_pin != ADMIN_PIN:
                removed_name = ALLOWED_PINS.pop(del_pin)
                add_log("Admin", ADMIN_PIN, f"Blocked PIN: {del_pin} ({removed_name})", "SUCCESS")
        return redirect(url_for("admin_panel"))

    return render_template_string(ADMIN_DASHBOARD_HTML, pins=ALLOWED_PINS, logs=USAGE_LOGS, admin_pin=ADMIN_PIN)

@app.route("/upload", methods=["POST"])
def upload_pdf():
    if "pdf_file" not in request.files:
        return "PDF ஃபைல் இல்லை!", 400
    file = request.files["pdf_file"]
    if file.filename == "":
        return "ஃபைல் தேர்ந்தெடுக்கப்படவில்லை!", 400

    photos = extract_photos_from_pdf(file.read())
    if not photos:
        return "இந்த PDF-ல் மாணவர் போட்டோக்கள் எதுவும் கிடைக்கவில்லை!", 400

    temp_dir = tempfile.mkdtemp()
    output_dir = os.path.join(temp_dir, "passport_photos")
    os.makedirs(output_dir, exist_ok=True)

    for name, img_bytes in photos:
        with open(os.path.join(output_dir, f"{name}.jpg"), "wb") as f:
            f.write(img_bytes)

    zip_path = os.path.join(temp_dir, "passport_photos")
    shutil.make_archive(zip_path, "zip", output_dir)
    return send_file(f"{zip_path}.zip", as_attachment=True, download_name="passport_photos.zip")

@app.route("/api/verify", methods=["POST", "OPTIONS"])
def api_verify():
    if request.method == "OPTIONS":
        return "", 204
    data = request.get_json(silent=True) or {}
    pin = str(data.get("pin", "")).strip()
    if pin not in ALLOWED_PINS:
        add_log("Unknown", pin, "Attempted Start with invalid PIN", "DENIED")
        return jsonify({"error": "Invalid Access Code"}), 403
    
    user_name = ALLOWED_PINS[pin]
    add_log(user_name, pin, "Started UMIS Automation", "SUCCESS")
    return jsonify({"status": "ok", "user": user_name})

@app.route("/api/extract", methods=["POST", "OPTIONS"])
def api_extract():
    if request.method == "OPTIONS":
        return "", 204
    pin = str(request.form.get("pin", "")).strip()
    if pin not in ALLOWED_PINS:
        add_log("Unknown", pin, "Attempted PDF upload with invalid PIN", "DENIED")
        return jsonify({"error": "Invalid Access Code"}), 403

    if "pdf_file" not in request.files:
        return jsonify({"error": "No PDF file"}), 400
    file = request.files["pdf_file"]
    photos = extract_photos_from_pdf(file.read())
    if not photos:
        return jsonify({"error": "No photos found in PDF"}), 400

    user_name = ALLOWED_PINS[pin]
    add_log(user_name, pin, f"Extracted {len(photos)} photos from PDF", "SUCCESS")

    result = {}
    for name, img_bytes in photos:
        result[name] = base64.b64encode(img_bytes).decode("utf-8")
    return jsonify({"count": len(result), "photos": result})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
