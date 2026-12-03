"""Loopback-only web console for the existing PQC laboratory tools."""
import argparse
import base64
import csv
import io
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from scripts.analyse_results import summarise

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "web"
MAX_BODY = 400000


def run_info(folder):
    manifest_path = folder / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    summary = folder / "summary.json"
    rows = json.loads(summary.read_text()) if summary.exists() else list(summarise(sorted(folder.glob("*.jsonl"))))
    if rows and "stage" not in rows[0]:
        rows = list(summarise(sorted(folder.glob("*.jsonl"))))
    return dict(id=folder.name, source=manifest.get("measurement_source", "unknown"),
                legacy_folder=manifest.get("legacy_folder"), date=manifest.get("timestamp", manifest_path.stat().st_mtime),
                samples=sum(r["attempts"] for r in rows),
                failures=manifest.get("failed_events", 0) + sum(r["failures"] + r["warmup_failures"] for r in rows),
                summary=rows, profile=manifest.get("profile_name") or manifest.get("profile", {}).get("name", manifest.get("simulator", "Experiment")))


def result_runs():
    folders = sorted((ROOT / "results/raw").glob("*/manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    runs = []
    for path in folders:
        try:
            runs.append(run_info(path.parent))
        except (ValueError, KeyError, OSError, TypeError):
            continue
    migrated = {run["legacy_folder"] for run in runs}
    return sorted((r for r in runs if r["id"] not in migrated), key=lambda r: r["date"], reverse=True)[:20]


def validate_action(body):
    action = body.get("action")
    if action in ("demo", "tests"):
        return {"action": action}
    if action == "benchmark":
        reps, boots = body.get("repetitions", 100), body.get("boots", 1)
        if type(reps) is not int or reps not in (10, 100, 1000) or type(boots) is not int or boots not in (1, 3):
            raise ValueError("Choose 10, 100 or 1,000 repetitions and one or three processes.")
        return dict(action=action, repetitions=reps, boots=boots)
    if action in ("session", "firmware"):
        tamper = body.get("tamper", False)
        if type(tamper) is not bool:
            raise ValueError("Invalid tamper option.")
        if action == "session":
            payload = body.get("payload", "")
            if not isinstance(payload, str) or not 1 <= len(payload.encode()) <= 2048:
                raise ValueError("Enter a message between 1 and 2,048 UTF-8 bytes.")
            return dict(action=action, payload=payload, tamper=tamper)
        encoded = body.get("data", "")
        if not isinstance(encoded, str):
            raise ValueError("Invalid image data.")
        try:
            data = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise ValueError("Invalid image encoding.")
        if not 1 <= len(data) <= 256 * 1024:
            raise ValueError("Choose a nonempty image up to 256 KiB.")
        return dict(action=action, data=encoded, tamper=tamper)
    raise ValueError("Unknown action.")


class Console:
    def __init__(self):
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.jobs = []

    def start(self, request):
        request = validate_action(request)
        with self.lock:
            if any(j["status"] == "running" for j in self.jobs):
                raise RuntimeError("An experiment is running. Wait for it to finish before starting another.")
            job = dict(id=uuid.uuid4().hex, action=request["action"], status="running", started=time.time(), output="", finished=None)
            self.jobs.append(job)
            self.jobs = self.jobs[-30:]
        threading.Thread(target=self.execute, args=(job, request), daemon=True).start()
        return dict(job)

    def execute(self, job, request):
        action = request["action"]
        stdin = None
        if action == "demo":
            command = [sys.executable, "-u", "-m", "host.demo"]
        elif action == "tests":
            command = [sys.executable, "-u", "-m", "unittest", "discover", "-s", "tests", "-v"]
        elif action == "benchmark":
            profile = ROOT / "build/web" / (job["id"] + ".json")
            profile.parent.mkdir(parents=True, exist_ok=True)
            profile.write_text(json.dumps(dict(name="web-host-pilot", measurement_source="host", warmup=10,
                                               repetitions=request["repetitions"], boots=request["boots"])))
            command = [sys.executable, "-u", "scripts/run_matrix.py", "--profile", str(profile)]
        else:
            command = [sys.executable, "-u", "-m", "host.web_actions"]
            stdin = json.dumps(request)
        try:
            env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONPYCACHEPREFIX=str(ROOT / "build/pycache"))
            with subprocess.Popen(command, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, env=env, start_new_session=True) as proc:
                try:
                    output, _ = proc.communicate(stdin, timeout=180)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    output, _ = proc.communicate()
                    output += "\nExperiment exceeded the three-minute limit.\n"
                with self.lock:
                    job.update(output=output[-64000:], status="passed" if proc.returncode == 0 else "failed", finished=time.time())
        except Exception as exc:
            with self.lock:
                job.update(output="Unable to run experiment: " + str(exc), status="failed", finished=time.time())

    def state(self):
        with self.lock:
            jobs = [dict(j) for j in self.jobs]
        return dict(token=self.token, crypto_ready=(ROOT / "build/libpqc.so").exists(),
                    jobs=jobs, runs=result_runs(), algorithms=["ML-KEM-512", "ML-DSA-44", "AES-256-GCM"],
                    hardware_connected=False)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_content(self, status, content, kind="application/json; charset=utf-8", download=None):
        data = json.dumps(content).encode() if isinstance(content, (dict, list)) else content
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % download)
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        return self.headers.get("Host") in ("127.0.0.1:%d" % self.server.server_port, "localhost:%d" % self.server.server_port)

    def do_GET(self):
        if not self.valid_host():
            return self.send_content(403, {"error": "Use the local console address."})
        path = urlparse(self.path).path
        if path == "/api/state":
            return self.send_content(200, self.server.console.state())
        match = re.fullmatch(r"/api/results/([a-zA-Z0-9_-]+)\.csv", path)
        if match:
            folder = ROOT / "results/raw" / match[1]
            if not folder.is_dir() or folder.is_symlink():
                return self.send_content(404, {"error": "Run not found."})
            try:
                rows = run_info(folder)["summary"]
                if not rows:
                    return self.send_content(404, {"error": "No measurements available."})
                stream = io.StringIO()
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader(); writer.writerows(rows)
                return self.send_content(200, stream.getvalue().encode(), "text/csv; charset=utf-8", match[1]+".csv")
            except (OSError, ValueError, KeyError):
                return self.send_content(404, {"error": "Run unavailable."})
        assets = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                  "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in assets:
            filename, kind = assets[path]
            return self.send_content(200, (STATIC / filename).read_bytes(), kind)
        hardware_assets = {
            "/hardware/": ("hardware-lab/index.html", "text/html; charset=utf-8"),
            "/hardware/style.css": ("hardware-lab/style.css", "text/css; charset=utf-8"),
            "/hardware/esp32.defaults": ("hardware-lab/esp32.defaults", "text/plain; charset=utf-8"),
            "/docs/ESP32_HARDWARE_GUIDE.md": ("docs/ESP32_HARDWARE_GUIDE.md", "text/plain; charset=utf-8"),
        }
        if path in hardware_assets:
            filename, kind = hardware_assets[path]
            return self.send_content(200, (ROOT / filename).read_bytes(), kind)
        return self.send_content(404, {"error": "Not found."})

    def do_POST(self):
        expected = "http://" + self.headers.get("Host", "")
        if (not self.valid_host() or self.headers.get("Origin", expected) != expected or
                not secrets.compare_digest(self.headers.get("X-Console-Token", ""), self.server.console.token)):
            return self.send_content(403, {"error": "Reload the local console and try again."})
        if self.path != "/api/jobs":
            return self.send_content(404, {"error": "Not found."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                return self.send_content(413, {"error": "Request too large or empty."})
            self.connection.settimeout(10)
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Expected an action object.")
            job = self.server.console.start(body)
            return self.send_content(202, job)
        except (ValueError, TypeError) as exc:
            return self.send_content(400, {"error": str(exc)})
        except RuntimeError as exc:
            return self.send_content(409, {"error": str(exc)})
        except TimeoutError:
            return self.send_content(408, {"error": "Request timed out."})


def create_server(port=8080):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.console = Console()
    return server


def main():
    parser = argparse.ArgumentParser(description="Local PQC IoT web console")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    server = create_server(args.port)
    print("PQC IoT console: http://127.0.0.1:%d" % server.server_port, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
