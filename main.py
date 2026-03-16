"""
StarterBot – Main entry point
==============================
Launches the bot as a subprocess (`python -m StarterBot`) and exposes
a lightweight FastAPI server for health checks and keep-alive pings.
The bot is automatically restarted on crash.
"""

import datetime
import os
import signal
import subprocess
import sys
import threading
import time

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
import uvicorn

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PORT = int(os.getenv("PORT", 8000))

app = FastAPI(title="StarterBot")

bot_process = None
bot_start_time = None
# Track health status to avoid excessive logging on repeated probes
last_health_status = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def log_message(message: str) -> None:
    """Print a timestamped log line."""
    timestamp = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] main: {message}")


def get_signal_name(signal_num: int) -> str:
    """Return a human-readable name for a process signal."""
    signal_names = {
        -signal.SIGTERM: "SIGTERM (Terminated)",
        -signal.SIGKILL: "SIGKILL (Killed)",
        -signal.SIGSEGV: "SIGSEGV (Segmentation Fault)",
        -signal.SIGABRT: "SIGABRT (Abort)",
    }
    return signal_names.get(signal_num, f"Signal {signal_num}")


# ---------------------------------------------------------------------------
# Bot subprocess management
# ---------------------------------------------------------------------------

def run_bot() -> None:
    """Spawn the bot and restart it on exit / crash."""
    global bot_process, bot_start_time

    while True:
        try:
            cmd = [sys.executable, "-m", "StarterBot"]
            log_message(f"Starting bot: {' '.join(cmd)}")

            bot_process = subprocess.Popen(
                cmd, stdout=sys.stdout, stderr=sys.stderr
            )
            bot_start_time = time.time()
            log_message(f"Bot started (PID {bot_process.pid})")

            # Poll until the process exits; log every 60 s
            last_alive_log = time.time()
            while bot_process.poll() is None:
                time.sleep(1)
                now = time.time()
                if now - last_alive_log >= 60:
                    uptime = int(now - bot_start_time)
                    log_message(f"Bot alive (uptime {uptime}s)")
                    last_alive_log = now

            return_code = bot_process.returncode
            uptime = int(time.time() - bot_start_time)

            if return_code < 0:
                sig = get_signal_name(return_code)
                log_message(
                    f"Bot crashed after {uptime}s — exit {return_code} ({sig})"
                )
            elif return_code > 0:
                log_message(
                    f"Bot exited with error code {return_code} after {uptime}s"
                )
            else:
                log_message(f"Bot exited normally after {uptime}s")

            log_message("Restarting in 5 s …")
            time.sleep(5)

        except Exception as exc:
            log_message(f"ERROR in run_bot: {type(exc).__name__}: {exc}")
            if bot_process:
                try:
                    bot_process.terminate()
                    bot_process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    bot_process.kill()
                    bot_process.wait()
                except Exception:
                    pass
            log_message("Restarting in 5 s …")
            time.sleep(5)


# ---------------------------------------------------------------------------
# FastAPI health / keep-alive endpoints
# ---------------------------------------------------------------------------

@app.get("/")
async def root():
    return {"message": "StarterBot is running"}


@app.get("/health")
async def health():
    global last_health_status

    if bot_process and bot_process.poll() is None and bot_start_time:
        uptime = int(time.time() - bot_start_time)
        if last_health_status != "healthy":
            log_message(f"Health probe: healthy (uptime {uptime}s)")
            last_health_status = "healthy"
        return {"status": "healthy", "uptime_seconds": uptime}

    if last_health_status != "unhealthy":
        log_message("Health probe: unhealthy")
        last_health_status = "unhealthy"
    raise HTTPException(status_code=503, detail="unhealthy")


@app.head("/ping")
async def ping_head():
    return Response(status_code=200)


@app.get("/ping")
async def ping_get():
    return {"pong": "ok"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    log_message("Starting StarterBot main process")
    bot_thread = threading.Thread(target=run_bot, daemon=True)
    bot_thread.start()
    log_message(f"Uvicorn listening on 0.0.0.0:{PORT}")
    uvicorn.run(app, host="0.0.0.0", port=PORT)
