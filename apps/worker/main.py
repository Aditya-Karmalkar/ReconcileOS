import logging
import time
from sqlalchemy.exc import OperationalError

from reconcile.db import engine
from reconcile.workflow import process_one

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    while True:
        try:
            if not process_one(engine):
                time.sleep(0.4)
        except OperationalError:
            logging.warning("worker_database_unavailable")
            time.sleep(3)

