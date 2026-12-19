#!/usr/bin/env python3
"""Cloud HTTP bridge for Tiny Country Tales FFmpeg.
No third-party packages. Files are ephemeral, and jobs are never auto-retried.
"""
import base64
import subprocess
import tempfile
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from render import render, validate

KEY = os.getenv("TCT_API_KEY", "")
if len(KEY) < 32:
    raise SystemExit("Set TCT_API_KEY to a secret with at least 32 characters")

BASE = Path("/tmp/tct-render-jobs")
BASE.mkdir(parents=True, exist_ok=True)
LOCK = threading.RLock()
JOBS = {}
FRAME_LOCK = threading.Lock()
EXPIRES = 2 * 60 * 60


def signed_url(handler, job_id):
    expires = int(time.time()) + EXPIRES
    data = f"{job_id}:{expires}".encode()
    sig = hmac.new(KEY.encode(), data, hashlib.sha256).hexdigest()
    host = handler.headers.get("Host", "")
    # In production, use the domain set by Render to avoid user-supplied Host headers.
    origin = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not origin:
        if not re.fullmatch(r"[a-z0-9-]+\.onrender\.com", host):
            origin = f"http://127.0.0.1:{handler.server.server_port}"
        else:
            origin = "https://" + host
    return f"{origin}/jobs/{job_id}/file?expires={expires}&sig={sig}"


def run_job(job_id, plan):
    with LOCK:
        JOBS[job_id]["status"] = "running"
    try:
        output = BASE / f"{job_id}.mp4"
        render(plan, output)
        with LOCK:
            JOBS[job_id].update(status="completed", bytes=output.stat().st_size, finished=time.time())
    except Exception as exc:
        with LOCK:
            JOBS[job_id].update(status="failed", error=type(exc).__name__, detail=(str(exc)[:120] if isinstance(exc, ValueError) else "Inspect server logs"), finished=time.time())


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Avoid logging signed video URLs and authentication secrets.
        pass

    def reply(self, code, data):
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def authorized(self):
        supplied = self.headers.get("X-TCT-Key", "")
        bearer = self.headers.get("Authorization", "")
        if bearer.startswith("Bearer "):
            supplied = bearer[7:]
        if not hmac.compare_digest(supplied, KEY):
            self.reply(401, {"error": "unauthorized"})
            return False
        return True

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/health":
            return self.reply(200, {"status": "ok", "engine": "ffmpeg", "service": "tiny-country-tales", "frame_extraction": True})
        match = re.fullmatch(r"/jobs/([a-f0-9]{24})(/file)?", parsed.path)
        if not match:
            return self.reply(404, {"error": "not_found"})
        job_id, is_file = match.groups()
        if is_file:
            query = urllib.parse.parse_qs(parsed.query)
            try:
                expires = int(query.get("expires", ["0"])[0])
            except ValueError:
                expires = 0
            signature = query.get("sig", [""])[0]
            expected = hmac.new(KEY.encode(), f"{job_id}:{expires}".encode(), hashlib.sha256).hexdigest()
            if expires < time.time() or expires > time.time() + EXPIRES + 30 or not hmac.compare_digest(signature, expected):
                return self.reply(403, {"error": "expired_or_invalid_signature"})
            with LOCK:
                status = JOBS.get(job_id, {}).get("status")
            file_path = BASE / f"{job_id}.mp4"
            if status != "completed" or not file_path.is_file():
                return self.reply(404, {"error": "file_not_available"})
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(file_path.stat().st_size))
            self.send_header("Cache-Control", "private, max-age=120")
            self.end_headers()
            try:
                with file_path.open("rb") as file:
                    while piece := file.read(1024 * 1024):
                        self.wfile.write(piece)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        if not self.authorized():
            return
        with LOCK:
            job = JOBS.get(job_id)
            if job is None:
                return self.reply(404, {"error": "not_found_or_restart"})
            result = {k: v for k, v in job.items() if k != "digest"}
        if result["status"] == "completed":
            result["output_url"] = signed_url(self, job_id)
        self.reply(200, result)

    def extract_frames(self):
        if not self.authorized():
            return
        if not FRAME_LOCK.acquire(blocking=False):
            return self.reply(429, {"error": "frame_extraction_busy"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1024 <= length <= 14000000:
                return self.reply(413, {"error": "invalid_video_length"})
            with tempfile.TemporaryDirectory(prefix="tct-frames-") as tmp:
                source = Path(tmp) / "input.mp4"
                data = self.rfile.read(length)
                if len(data) != length or data[4:8] != b"ftyp":
                    return self.reply(400, {"error": "invalid_mp4"})
                source.write_bytes(data)
                probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(source)], capture_output=True, check=True, timeout=15)
                duration = float(json.loads(probe.stdout)["format"]["duration"])
                if not 0 < duration <= 120:
                    return self.reply(400, {"error": "unsupported_duration"})
                count = min(12, max(2, int(duration * 2)))
                frames = []
                for i in range(count):
                    t = duration * (i + 0.5) / count
                    target = Path(tmp) / "frame.jpg"
                    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(t), "-i", str(source), "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "5", str(target)], capture_output=True, check=True, timeout=15)
                    frames.append({"requested_seconds": round(t, 3), "image_base64": base64.b64encode(target.read_bytes()).decode("ascii")})
                    target.unlink()
                return self.reply(200, {"duration_seconds": duration, "frames": frames, "timing": "requested_seek_approximate"})
        except (ValueError, KeyError, OSError, subprocess.SubprocessError):
            return self.reply(422, {"error": "frame_extraction_failed"})
        finally:
            FRAME_LOCK.release()

    def do_POST(self):
        if urllib.parse.urlsplit(self.path).path == "/frames":
            return self.extract_frames()
        if urllib.parse.urlsplit(self.path).path != "/jobs":
            return self.reply(404, {"error": "not_found"})
        if not self.authorized():
            return
        key = self.headers.get("Idempotency-Key", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,100}", key):
            return self.reply(400, {"error": "invalid_idempotency_key"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 2 <= length <= 120000:
                return self.reply(413, {"error": "invalid_body_length"})
            plan = json.loads(self.rfile.read(length))
            if not isinstance(plan, dict):
                raise ValueError("plan must be an object")
            validate(plan)
        except (ValueError, KeyError, json.JSONDecodeError, OSError) as exc:
            return self.reply(400, {"error": "invalid_plan", "detail": type(exc).__name__})
        digest = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        job_id = hashlib.sha256(key.encode()).hexdigest()[:24]
        with LOCK:
            old = JOBS.get(job_id)
            if old:
                if old["digest"] != digest:
                    return self.reply(409, {"error": "idempotency_key_conflict"})
                return self.reply(200, {"id": job_id, "status": old["status"], "deduplicated": True})
            if any(job["status"] in ("queued", "running") for job in JOBS.values()):
                return self.reply(429, {"error": "render_already_running"})
            if len(JOBS) > 24:
                return self.reply(507, {"error": "local_storage_limit"})
            JOBS[job_id] = {"id": job_id, "status": "queued", "digest": digest, "created": time.time()}
            thread = threading.Thread(target=run_job, args=(job_id, plan), daemon=True)
            thread.start()
        self.reply(202, {"id": job_id, "status": "queued", "deduplicated": False})


if __name__ == "__main__":
    port = int(os.getenv("PORT", "10000"))
    print(f"TCT FFmpeg API listening on port {port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
