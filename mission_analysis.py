"""SAILWINT offline mission analysis. Requires pandas and matplotlib."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', nargs='?', type=Path)
    parser.add_argument('--no-show', action='store_true')
    args = parser.parse_args()
    files = list((Path(__file__).resolve().parent / 'data/logs').glob('*.csv'))
    path = args.csv or (max(files, key=lambda p: p.stat().st_mtime) if files else None)
    if path is None:
        parser.error('No CSV found in data/logs; supply a CSV path.')
    d = pd.read_csv(path)
    if d.empty:
        parser.error('CSV is empty.')
    t = pd.to_datetime(d.timestamp_utc, utc=True)
    d = d.assign(time=t).sort_values('time').reset_index(drop=True)
    x = (d.time-d.time.iloc[0]).dt.total_seconds()
    lat, lon = np.radians(d.latitude_deg.to_numpy()), np.radians(d.longitude_deg.to_numpy())
    a = np.sin(np.diff(lat)/2)**2 + np.cos(lat[:-1])*np.cos(lat[1:])*np.sin(np.diff(lon)/2)**2
    distance = 6371000*2*np.arcsin(np.sqrt(np.clip(a,0,1))).sum()
    error = d.heading_error_deg.abs().mean()
    live = 100*d.wind_status.eq('LIVE').mean()
    print(f'Samples: {len(d)} | Duration: {x.iloc[-1]:.1f} s | Sampled distance: {distance:.1f} m')
    print(f'Mean absolute heading error: {error:.2f} deg | LIVE sample share: {live:.2f}%')
    print(d['mode'].value_counts().to_string()); print(d.wind_status.value_counts().to_string())
    fig, axes = plt.subplots(3, 2, figsize=(13, 10), constrained_layout=True)
    fig.suptitle(f'SAILWINT | Simulation mission analysis\n{path.name} | {distance:.1f} m sampled distance | {live:.1f}% LIVE samples')
    ax=axes[0,0]
    east=6371000*np.cos(lat[0])*(lon-lon[0]); north=6371000*(lat-lat[0])
    ax.plot(east,north); ax.scatter(east[0],north[0],label='Start'); ax.scatter(east[-1],north[-1],label='End'); ax.set_aspect('equal', adjustable='datalim'); ax.set(xlabel='East (m)',ylabel='North (m)',title='Recorded trajectory'); ax.legend()
    ax=axes[0,1]; ax.plot(x,d.heading_deg,label='Actual'); ax.plot(x,d.desired_heading_deg,label='Desired'); ax.set(title='Heading',ylabel='Degrees'); ax.legend()
    ax=axes[1,0]; ax.plot(x,d.heading_error_deg,label='Heading error'); ax.plot(x,d.rudder_deg,label='Rudder'); ax.set(title='Controller response',ylabel='Degrees'); ax.legend()
    ax=axes[1,1]; ax.plot(x,d.distance_m); ax.set(title='Distance to active target',ylabel='m')
    ax=axes[2,0]; ax.plot(x,d.wind_speed_mps,label='Model wind speed'); ax.set(title='Model wind',ylabel='m/s'); twin=ax.twinx(); twin.plot(x,d.wind_direction_deg,linestyle='--',label='Direction'); twin.set_ylabel('Direction (deg)'); ax.legend(loc='upper left'); twin.legend(loc='upper right')
    ax=axes[2,1]; states=['UNAVAILABLE','CACHE','LIVE']; states += sorted(set(d.wind_status.dropna())-set(states)); ax.step(x,d.wind_status.map({s:i for i,s in enumerate(states)}),where='post'); ax.set_yticks(range(len(states)),states); ax.set_title('Wind source status')
    for ax in axes.flat:
        ax.grid(alpha=.25)
        if ax is not axes[0,0]: ax.set_xlabel('Elapsed wall-clock time (s)')
    out=path.with_name(path.stem+'_analysis.png'); fig.savefig(out,dpi=150); print(f'Dashboard: {out}')
    if not args.no_show: plt.show()
    plt.close(fig)

if __name__=='__main__': main()
