"""Persistent API response cache and history for SAILWINT."""
from contextlib import closing
import json
import sqlite3
import time
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = Path(__file__).resolve().parent / 'data' / 'telemetry.db'


def connect():
    """Open a short-lived connection; safe to use from an API worker."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH, timeout=5)


def initialize():
    # Commit or roll back the transaction, then explicitly close the connection.
    with closing(connect()) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS api_samples (
            id INTEGER PRIMARY KEY,
            source TEXT NOT NULL,
            received_at REAL NOT NULL,
            payload TEXT NOT NULL
        )''')
        db.execute('''CREATE INDEX IF NOT EXISTS idx_samples
                      ON api_samples(source, id DESC)''')


def save_data(source, payload):
    """Call only after a successful, validated API response."""
    encoded = json.dumps(payload, allow_nan=False)
    # Commit or roll back the transaction, then explicitly close the connection.
    with closing(connect()) as db, db:
        db.execute('INSERT INTO api_samples(source, received_at, payload) VALUES (?, ?, ?)',
                   (source, time.time(), encoded))


def get_latest(source, max_age_seconds=300):
    """Return the last saved sample and its receipt age, or None."""
    # Commit or roll back the transaction, then explicitly close the connection.
    with closing(connect()) as db, db:
        row = db.execute('SELECT received_at, payload FROM api_samples WHERE source=? ORDER BY id DESC LIMIT 1',
                         (source,)).fetchone()
    if row is None:
        return None
    received_at, payload = row
    age = max(0, time.time() - received_at)
    return {'source': source, 'data': json.loads(payload),
            'received_at': datetime.fromtimestamp(received_at, timezone.utc).isoformat(),
            'age_seconds': round(age, 2), 'stale': age >= max_age_seconds,
            'origin': 'cache'}


if __name__ == '__main__':
    initialize()
    # Separate test source: never overwrite the real wind API cache.
    save_data('test_wind', {'wind_speed_mps': 7.5, 'wind_direction_deg': 270})
    print('Database:', DB_PATH)
    print('Saved test sample:', get_latest('test_wind'))
    print('BUFFER TEST COMPLETE')
