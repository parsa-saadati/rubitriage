"""Migrate the selected database and index the current product catalog."""

from . import db
from .retrieval import seed

if __name__ == "__main__":
    db.migrate()
    seed()
