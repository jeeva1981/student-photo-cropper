from flask import Flask, request, send_file, render_template_string
import fitz
from PIL import Image
import io
import re
import os
import shutil
import tempfile

app = Flask(__name__)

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

    temp_dir = tempfile.mkdtemp()
    output_dir = os.path.join(temp_dir, "passport_photos")
    os.makedirs(output_dir, exist_ok=True)

    pdf_bytes = file.read()
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")

    count = 0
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
                output_filename = os.path.join(output_dir, f"{safe_name}.jpg")
                passport_img.convert("RGB").save(output_filename, "JPEG", quality=95)
                count += 1
                break

    if count == 0:
        shutil.rmtree(temp_dir, ignore_errors=True)
        return "இந்த PDF-ல் மாணவர் போட்டோக்கள் எதுவும் கிடைக்கவில்லை!", 400

    zip_path = os.path.join(temp_dir, "passport_photos")
    shutil.make_archive(zip_path, "zip", output_dir)

    return send_file(f"{zip_path}.zip", as_attachment=True, download_name="passport_photos.zip")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
