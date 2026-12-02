
import math

# Controller parameters
KP = 15.0 / 90.0
MAX_RUDDER = 15.0
WAYPOINT_RADIUS = 10.0
EARTH_RADIUS = 6371000.0


def calculate_distance(lat1, lon1, lat2, lon2):
    """Calculate distance to waypoint in metres."""

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)

    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = (
        math.sin(dphi / 2)**2
        + math.cos(phi1) * math.cos(phi2)
        * math.sin(dlambda / 2)**2
    )

    a = max(0.0, min(1.0, a))

    return 2 * EARTH_RADIUS * math.asin(math.sqrt(a))


def calculate_bearing(lat1, lon1, lat2, lon2):
    """Calculate desired heading towards waypoint."""

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)

    x = math.sin(dlambda) * math.cos(phi2)

    y = (
        math.cos(phi1) * math.sin(phi2)
        - math.sin(phi1) * math.cos(phi2)
        * math.cos(dlambda)
    )

    return math.degrees(math.atan2(x, y)) % 360


def calculate_rudder(current_heading, desired_heading):
    """Calculate heading error and rudder command."""

    error = (
        (desired_heading - current_heading + 180)
        % 360
    ) - 180

    rudder = KP * error

    rudder = max(-MAX_RUDDER, min(MAX_RUDDER, rudder))

    return error, rudder


# Independent controller test
if __name__ == "__main__":

    print("SAILWINT Navigation Controller")
    print("-" * 40)

    current_lat = 54.1800
    current_lon = 12.0900

    target_lat = 54.1805
    target_lon = 12.0905

    distance = calculate_distance(
        current_lat, current_lon,
        target_lat, target_lon
    )

    bearing = calculate_bearing(
        current_lat, current_lon,
        target_lat, target_lon
    )

    print(f"Distance to waypoint: {distance:.2f} m")
    print(f"Desired heading: {bearing:.2f} degrees")

    print("\nTesting rudder controller:")
    print("-" * 40)

    for heading_error in [-90, -45, -10, 0, 10, 45, 90]:

        current_heading = (bearing - heading_error) % 360

        error, rudder = calculate_rudder(
            current_heading, bearing
        )

        print(
            f"Error: {error:7.2f} deg | "
            f"Rudder: {rudder:6.2f} deg"
        )

    if distance <= WAYPOINT_RADIUS:
        print("\nWaypoint reached!")
    else:
        print("\nNavigating towards waypoint.")
