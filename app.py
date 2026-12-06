from flask import Flask, request, send_file, render_template_string, jsonify
import fitz
from PIL import Image
import io
import re
import os
import shutil
import tempfile
import base64
from datetime import datetime

app = Flask(__name__)

# அனுமதிக்கப்பட்ட Access Codes (இங்கே நீங்கள் யாருக்கு வேண்டுமானாலும் Code சேர்க்கலாம் / நீக்கலாம்)
ALLOWED_PINS = {
    "ADMIN2026": "Kasi Jeeva (Admin)",
    "FAC01": "Faculty 1",
    "FAC02": "Faculty 2",
    "FAC03": "Faculty 3",
    "FAC04": "Faculty 4",
    "FAC05": "Faculty 5"
}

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
        print(f"[DENIED] Invalid PIN attempt: {pin} at {datetime.now()}", flush=True)
        return jsonify({"error": "Invalid Access Code"}), 403
    
    user_name = ALLOWED_PINS[pin]
    print(f"[START] User: {user_name} ({pin}) started automation at {datetime.now()}", flush=True)
    return jsonify({"status": "ok", "user": user_name})

@app.route("/api/extract", methods=["POST", "OPTIONS"])
def api_extract():
    if request.method == "OPTIONS":
        return "", 204
    pin = str(request.form.get("pin", "")).strip()
    if pin not in ALLOWED_PINS:
        print(f"[DENIED] Invalid PIN on PDF upload: {pin} at {datetime.now()}", flush=True)
        return jsonify({"error": "Invalid Access Code"}), 403

    if "pdf_file" not in request.files:
        return jsonify({"error": "No PDF file"}), 400
    file = request.files["pdf_file"]
    photos = extract_photos_from_pdf(file.read())
    if not photos:
        return jsonify({"error": "No photos found in PDF"}), 400

    user_name = ALLOWED_PINS[pin]
    print(f"[PDF EXTRACT] User: {user_name} ({pin}) extracted {len(photos)} photos at {datetime.now()}", flush=True)

    result = {}
    for name, img_bytes in photos:
        result[name] = base64.b64encode(img_bytes).decode("utf-8")
    return jsonify({"count": len(result), "photos": result})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
