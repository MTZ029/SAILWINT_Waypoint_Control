"""SAILWINT demonstration: modelled wind at a fixed offshore location."""
import argparse
import json
import math
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import urlopen
from api_handler import fetch_with_cache

LATITUDE, LONGITUDE = 54.19, 12.10
SOURCE = f'open_meteo_wind:{LATITUDE:.5f},{LONGITUDE:.5f}'
MAX_AGE = 300  # provisional receipt-age limit, seconds


def fetch_wind():
    # Request wind at 10 m above ground, in metres per second, UTC.
    query = urlencode({'latitude': LATITUDE, 'longitude': LONGITUDE,
                       'current': 'wind_speed_10m,wind_direction_10m',
                       'wind_speed_unit': 'ms', 'timezone': 'GMT'})
    with urlopen('https://api.open-meteo.com/v1/forecast?' + query, timeout=8) as response:
        raw = json.load(response)
    try:
        current = raw['current']
        if raw['current_units']['wind_speed_10m'] != 'm/s':
            raise ValueError('Unexpected wind speed unit')
        return {'wind_speed_mps': current['wind_speed_10m'],
                'wind_direction_deg': current['wind_direction_10m'],
                'model_time_utc': current['time'], 'raw_response': raw}
    except (KeyError, TypeError) as exc:
        raise ValueError('Missing wind fields') from exc


def valid_wind(p):
    return (isinstance(p, dict) and
            all(type(p.get(k)) in (int, float) and math.isfinite(p[k])
                for k in ('wind_speed_mps', 'wind_direction_deg')) and
            p['wind_speed_mps'] >= 0 and 0 <= p['wind_direction_deg'] <= 360)


def offline():
    raise ConnectionError('Forced offline test')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true', help='Test persistent cache without network')
    parser.add_argument('--watch', action='store_true', help='Poll every 60 seconds')
    args = parser.parse_args()
    while True:
        sample = fetch_with_cache(SOURCE, offline if args.offline else fetch_wind, valid_wind, MAX_AGE)
        print('Source:', SOURCE, '|', sample['origin'].upper(), flush=True)
        if sample['data'] is not None:
            p = sample['data']
            print(f"Wind: {p['wind_speed_mps']} m/s | From: {p['wind_direction_deg']} deg")
            print('Model time (UTC):', p['model_time_utc'])
            print('Received at:', sample['received_at'], '| Cache age:', sample['age_seconds'], 's | Stale:', sample['stale'])
        else:
            print('No valid cached wind data available.')
        if not args.watch:
            break
        time.sleep(60)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nWind API monitoring stopped.')
