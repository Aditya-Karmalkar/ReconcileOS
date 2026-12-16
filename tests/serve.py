import os
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

def main():
    with TemporaryDirectory() as directory:
        os.environ["DATABASE_URL"] = "sqlite:///" + Path(directory,"playwright.db").as_posix()
        from fixtures.generate import generate
        from fixtures.seed import seed
        from reconcile.db import engine
        from reconcile.workflow import process_one
        generate()
        seed(engine,"demo-e2e")

        def worker():
            while True:
                if not process_one(engine):
                    time.sleep(.2)

        threading.Thread(target=worker,daemon=True).start()
        uvicorn.run("apps.api.main:app",host="127.0.0.1",port=int(sys.argv[1]) if len(sys.argv)>1 else 8102)

if __name__ == "__main__":
    main()

