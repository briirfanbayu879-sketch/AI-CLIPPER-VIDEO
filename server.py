import os
import uuid
import json
import time
import shutil
import subprocess
import threading
from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

BASE = Path(__file__).resolve().parent.parent
WORK = BASE / "work"
UPLOADS = WORK / "uploads"
OUTPUTS = WORK / "outputs"
for p in (UPLOADS, OUTPUTS):
    p.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024 * 1024  # 20 GB

jobs = {}
jobs_lock = threading.Lock()

def ffmpeg_bin():
    return shutil.which("ffmpeg") or "ffmpeg"

def ffprobe_bin():
    return shutil.which("ffprobe") or "ffprobe"

def run(cmd):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def probe_media(path):
    cmd = [
        ffprobe_bin(), "-v", "error",
        "-show_entries", "format=duration,size:stream=index,codec_type,codec_name,width,height,r_frame_rate,channels,sample_rate",
        "-of", "json", str(path)
    ]
    p = run(cmd)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-3000:])
    return json.loads(p.stdout)

def validate_output(path):
    data = probe_media(path)
    streams = data.get("streams", [])
    has_video = any(s.get("codec_type") == "video" for s in streams)
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    duration = float(data.get("format", {}).get("duration") or 0)
    size = int(data.get("format", {}).get("size") or 0)
    return {
        "valid": bool(has_video and duration > 0 and size > 0),
        "has_video": has_video,
        "has_audio": has_audio,
        "duration": duration,
        "size": size,
        "streams": streams,
    }

def update_job(job_id, **kwargs):
    with jobs_lock:
        jobs[job_id].update(kwargs)

def process_clip(job_id, source, start, end, output):
    try:
        update_job(job_id, status="processing", progress=5, message="Mengecek video sumber...")
        probe_media(source)

        duration = max(0.1, end - start)
        # Re-encode for reliable seeking, audio preservation, browser compatibility,
        # and a clean MP4 with H.264/AAC.
        cmd = [
            ffmpeg_bin(), "-y",
            "-ss", f"{start:.3f}",
            "-i", str(source),
            "-t", f"{duration:.3f}",
            "-map", "0:v:0",
            "-map", "0:a?",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "48000",
            "-movflags", "+faststart",
            str(output)
        ]
        update_job(job_id, progress=15, message="Memotong dan meng-encode video...")
        p = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            text=True, bufsize=1
        )

        last_progress = 15
        for line in p.stderr:
            # FFmpeg's progress is not parsed here; the UI gets a safe indeterminate
            # progress stage so it never lies about exact percentage.
            if "frame=" in line:
                last_progress = min(90, last_progress + 1)
                update_job(job_id, progress=last_progress, message="Rendering clip...")

        rc = p.wait()
        if rc != 0:
            raise RuntimeError("FFmpeg gagal: " + (line[-2500:] if 'line' in locals() else "unknown error"))

        update_job(job_id, progress=95, message="Memvalidasi hasil...")
        validation = validate_output(output)
        if not validation["valid"]:
            raise RuntimeError("Hasil clip tidak lolos validasi video.")

        update_job(
            job_id,
            status="done",
            progress=100,
            message="Clip selesai.",
            result={
                "filename": output.name,
                "url": f"/media/{output.name}",
                "validation": validation
            }
        )
    except Exception as e:
        update_job(job_id, status="error", progress=0, message=str(e))

@app.get("/api/health")
def health():
    return jsonify({
        "ok": True,
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None
    })

@app.post("/api/upload")
def upload():
    file = request.files.get("video")
    if not file or not file.filename:
        return jsonify({"error": "File video belum dipilih."}), 400

    ext = Path(secure_filename(file.filename)).suffix.lower()
    allowed = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".ts"}
    if ext not in allowed:
        return jsonify({"error": f"Format {ext} belum didukung."}), 400

    file_id = uuid.uuid4().hex
    filename = f"{file_id}{ext}"
    path = UPLOADS / filename
    file.save(path)

    try:
        info = probe_media(path)
    except Exception as e:
        path.unlink(missing_ok=True)
        return jsonify({"error": f"Video tidak dapat dibaca FFmpeg: {e}"}), 400

    duration = float(info.get("format", {}).get("duration") or 0)
    streams = info.get("streams", [])
    has_video = any(s.get("codec_type") == "video" for s in streams)
    if not has_video or duration <= 0:
        path.unlink(missing_ok=True)
        return jsonify({"error": "File tidak memiliki video yang valid."}), 400

    return jsonify({
        "id": file_id,
        "filename": file.filename,
        "duration": duration,
        "size": path.stat().st_size,
        "url": f"/source/{filename}"
    })

@app.post("/api/clip")
def create_clip():
    data = request.get_json(silent=True) or {}
    source_id = str(data.get("source_id", ""))
    start = float(data.get("start", 0))
    end = float(data.get("end", 0))

    matches = list(UPLOADS.glob(source_id + ".*"))
    if not matches:
        return jsonify({"error": "Video sumber tidak ditemukan."}), 404

    source = matches[0]
    try:
        meta = probe_media(source)
        source_duration = float(meta.get("format", {}).get("duration") or 0)
    except Exception as e:
        return jsonify({"error": f"Gagal membaca metadata: {e}"}), 400

    if start < 0 or end <= start or end > source_duration + 0.05:
        return jsonify({"error": f"Rentang waktu tidak valid. Durasi video: {source_duration:.2f} detik."}), 400

    job_id = uuid.uuid4().hex
    output = OUTPUTS / f"clip_{job_id}.mp4"
    with jobs_lock:
        jobs[job_id] = {
            "status": "queued", "progress": 0,
            "message": "Menunggu proses...", "result": None
        }

    t = threading.Thread(
        target=process_clip,
        args=(job_id, source, start, min(end, source_duration), output),
        daemon=True
    )
    t.start()
    return jsonify({"job_id": job_id})

@app.get("/api/job/<job_id>")
def job_status(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job tidak ditemukan."}), 404
    return jsonify(job)

@app.get("/source/<filename>")
def source(filename):
    return send_from_directory(UPLOADS, filename, conditional=True)

@app.get("/media/<filename>")
def media(filename):
    return send_from_directory(OUTPUTS, filename, conditional=True)

@app.get("/")
def index():
    return send_from_directory(BASE / "frontend", "index.html")

@app.get("/<path:path>")
def frontend_files(path):
    file_path = BASE / "frontend" / path
    if file_path.exists() and file_path.is_file():
        return send_from_directory(BASE / "frontend", path)
    return send_from_directory(BASE / "frontend", "index.html")

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8787, debug=False, threaded=True)
