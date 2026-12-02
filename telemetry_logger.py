"""Local CSV recording for the SAILWINT simulator; no network required."""
import csv
import re
import time
from datetime import datetime, timezone
from pathlib import Path

FIELDS = ('timestamp_utc','latitude_deg','longitude_deg','speed_mps','heading_deg',
          'desired_heading_deg','heading_error_deg','rudder_deg','distance_m',
          'waypoint_index','mode','armed','wind_speed_mps','wind_direction_deg',
          'wind_status','cache_age_s','model_age_s','model_time_utc')

class TelemetryLogger:
    def __init__(self, directory=None):
        self.file = None
        self.last = float('-inf')
        try:
            folder = Path(directory) if directory else Path(__file__).parent / 'data' / 'logs'
            folder.mkdir(parents=True, exist_ok=True)
            self.path = folder / datetime.now(timezone.utc).strftime('mission_%Y%m%d_%H%M%S_%fZ.csv')
            self.file = self.path.open('x', newline='', encoding='utf-8')
            self.writer = csv.DictWriter(self.file, fieldnames=FIELDS)
            self.writer.writeheader()
            self.file.flush()
            print(f'TELEMETRY LOG: {self.path}')
        except OSError as exc:
            print(f'Telemetry logging unavailable: {exc}')
            self.close()

    def record(self, wind_data, wind_status, **values):
        # Throttle even if QGC commands trigger extra telemetry messages.
        now = time.monotonic()
        if self.file is None or now - self.last < 0.95:
            return
        self.last = now
        data = wind_data or {}
        def age(label):
            match = re.search(label + r' (-?\d+)s', wind_status)
            return int(match.group(1)) if match else None
        row = dict(values, timestamp_utc=datetime.now(timezone.utc).isoformat(),
                   wind_speed_mps=data.get('wind_speed_mps'),
                   wind_direction_deg=data.get('wind_direction_deg'),
                   wind_status=wind_status.split(' | ')[0], cache_age_s=age('receipt age'),
                   model_age_s=age('model age'), model_time_utc=data.get('model_time_utc'))
        try:
            self.writer.writerow(row)
            self.file.flush()
        except OSError as exc:
            print(f'Telemetry logging stopped: {exc}')
            self.close()

    def close(self):
        if self.file is not None:
            try:
                self.file.close()
            except OSError as exc:
                print(f'Telemetry close error: {exc}')
            finally:
                self.file = None
