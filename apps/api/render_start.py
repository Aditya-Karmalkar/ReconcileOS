"""Run the API and database worker together for the Render demo instance."""
import os
import signal
import subprocess
import sys
import time


def main():
    subprocess.run([sys.executable,"-m","alembic","upgrade","head"],check=True)
    children = []

    def stop(*_):
        for child in children:
            if child.poll() is None:
                child.terminate()

    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)
    try:
        children.append(subprocess.Popen([sys.executable,"-m","apps.worker.main"]))
        children.append(subprocess.Popen([
            sys.executable,"-m","uvicorn","apps.api.main:app",
            "--host","0.0.0.0","--port",os.getenv("PORT","10000"),
        ]))
        while all(child.poll() is None for child in children):
            time.sleep(1)
        return next((child.returncode for child in children if child.returncode is not None),1) or 1
    finally:
        stop()
        for child in children:
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    raise SystemExit(main())
