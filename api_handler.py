"""SAILWINT API fallback adapter. Run directly for an offline simulation test."""
import json
from urllib.error import URLError
import data_buffer


def fetch_with_cache(source, fetch, validate, max_age_seconds=300):
    """Fetch a validated sample or return the last saved sample on API failure.

    Call from a separate API worker, not the navigation control loop.
    The fetch callback must enforce a network timeout in real deployments.
    Use a distinct source key for each API and geographic query.
    """
    data_buffer.initialize()
    try:
        payload = fetch()
        if not validate(payload):
            raise ValueError('Invalid API response')
        json.dumps(payload, allow_nan=False)
    except (OSError, URLError, ValueError, TypeError) as exc:
        sample = data_buffer.get_latest(source, max_age_seconds)
        if sample is None:
            return {'source': source, 'data': None, 'origin': 'unavailable',
                    'stale': True, 'age_seconds': None, 'received_at': None}
        return sample
    # Database failures are not network failures: let the caller handle them.
    data_buffer.save_data(source, payload)
    sample = data_buffer.get_latest(source, max_age_seconds)
    sample['origin'] = 'live'
    return sample


def demo():
    import math
    import tempfile
    from pathlib import Path

    def valid_wind(p):
        return (isinstance(p, dict) and
                all(type(p.get(k)) in (int, float) and math.isfinite(p[k])
                    for k in ('wind_speed_mps', 'wind_direction_deg')) and
                p['wind_speed_mps'] >= 0 and 0 <= p['wind_direction_deg'] < 360)

    def offline():
        raise ConnectionError('Simulated connection loss')

    # Isolate test samples from the real telemetry database.
    original_path = data_buffer.DB_PATH
    try:
        with tempfile.TemporaryDirectory() as tmp:
            data_buffer.DB_PATH = Path(tmp) / 'test.db'
            source = 'demo_wind'
            def run(label, fetch, age=300):
                sample = fetch_with_cache(source, fetch, valid_wind, age)
                print(label, '|', sample['origin'].upper(), '|', sample['data'], '| stale:', sample['stale'])
                return sample
            assert run('NO CACHE', offline)['origin'] == 'unavailable'
            first = run('ONLINE', lambda: {'wind_speed_mps': 7.5, 'wind_direction_deg': 270})
            assert first['origin'] == 'live'
            cached = run('OFFLINE', offline)
            assert cached['origin'] == 'cache' and cached['received_at'] == first['received_at']
            assert run('EXPIRED CACHE', offline, 0)['stale']
            assert run('INVALID RESPONSE', lambda: {})['origin'] == 'cache'
            recovered = run('RECONNECTED', lambda: {'wind_speed_mps': 8.2, 'wind_direction_deg': 285})
            assert recovered['origin'] == 'live' and recovered['data']['wind_speed_mps'] == 8.2
    finally:
        data_buffer.DB_PATH = original_path
    print('API FALLBACK TEST COMPLETE')


if __name__ == '__main__':
    demo()
