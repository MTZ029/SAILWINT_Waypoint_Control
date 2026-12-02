"""Background modelled weather for simulation only; never drives navigation."""
import threading
import math
from datetime import datetime, timezone
from api_handler import fetch_with_cache
from wind_api import SOURCE, MAX_AGE, fetch_wind, valid_wind

class WindService:
    def __init__(self):
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._sample = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                sample = fetch_with_cache(SOURCE, fetch_wind, valid_wind, MAX_AGE)
            except Exception as exc:
                print(f'Wind worker error: {exc}', flush=True)
                sample = None
            with self._lock:
                self._sample = sample
            self._stop.wait(60)

    def snapshot(self):
        with self._lock:
            sample = self._sample
        if not sample or not valid_wind(sample.get('data')):
            return None, 'UNAVAILABLE'
        try:
            now = datetime.now(timezone.utc)
            received = datetime.fromisoformat(sample['received_at'])
            model = datetime.fromisoformat(sample['data']['model_time_utc'])
            if model.tzinfo is None:
                model = model.replace(tzinfo=timezone.utc)
            age = (now - received).total_seconds()
            model_age = (now - model).total_seconds()
        except (ValueError, TypeError, KeyError):
            return None, 'INVALID TIMESTAMP'
        status = f"{sample['origin'].upper()} | receipt age {age:.0f}s | model age {model_age:.0f}s"
        # Provisional model age limit: 30 minutes. Recheck on every read.
        if sample['stale'] or not 0 <= age <= MAX_AGE or not -900 <= model_age <= 1800:
            return None, 'STALE | ' + status
        return sample['data'], status

    def close(self):
        self._stop.set()
        self._thread.join(timeout=0.2)

    def publish(self, mav):
        # Called only by the existing MAVLink thread. Stock QGC cannot label
        # WIND_COV as cached/modelled, so publish fresh API responses only.
        data, status = self.snapshot()
        if data is not None and status.startswith('LIVE |'):
            speed = data['wind_speed_mps']
            angle = math.radians(data['wind_direction_deg'])
            nan = float('nan')
            mav.wind_cov_send(int(datetime.now(timezone.utc).timestamp()*1e6),
                              -speed*math.cos(angle), -speed*math.sin(angle),
                              nan, nan, nan, nan, nan, nan)
        print('MODEL WIND | ' + status + (f" | {data['wind_speed_mps']:.2f} m/s FROM {data['wind_direction_deg']:.0f} deg" if data else ''), flush=True)
