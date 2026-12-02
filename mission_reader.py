
import json
from pathlib import Path

from navigation_controller import (
    calculate_distance,
    calculate_bearing
)


def load_mission(filename):

    with open(filename, "r", encoding="utf-8") as file:
        data = json.load(file)

    mission = data["mission"]

    # Extract home position
    home = mission["plannedHomePosition"]

    home_lat = home[0]
    home_lon = home[1]

    # Extract GPS waypoints
    waypoints = []

    for item in mission["items"]:

        if item["command"] == 16:

            latitude = item["params"][4]
            longitude = item["params"][5]

            waypoints.append((latitude, longitude))

    return home_lat, home_lon, waypoints


if __name__ == "__main__":

    filename = Path(__file__).with_name(
        "test_mission.plan"
    )

    home_lat, home_lon, waypoints = load_mission(
        filename
    )

    print("SAILWINT Mission Reader")
    print("=" * 60)

    print(f"Home latitude:  {home_lat}")
    print(f"Home longitude: {home_lon}")

    print(f"\nTotal waypoints: {len(waypoints)}")

    previous_lat = home_lat
    previous_lon = home_lon

    total_distance = 0

    for index, (lat, lon) in enumerate(waypoints):

        distance = calculate_distance(
            previous_lat,
            previous_lon,
            lat,
            lon
        )

        bearing = calculate_bearing(
            previous_lat,
            previous_lon,
            lat,
            lon
        )

        total_distance += distance

        print(f"\nWAYPOINT {index + 1}")
        print(f"Latitude:  {lat}")
        print(f"Longitude: {lon}")
        print(f"Distance:  {distance:.2f} m")
        print(f"Bearing:   {bearing:.2f} degrees")

        previous_lat = lat
        previous_lon = lon

    print("\n" + "=" * 60)
    print(f"Total mission distance: {total_distance:.2f} m")
    print("MISSION LOADED SUCCESSFULLY")
