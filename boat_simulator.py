
import math
import time

from navigation_controller import (
    calculate_distance,
    calculate_bearing,
    calculate_rudder,
    WAYPOINT_RADIUS,
    EARTH_RADIUS
)

# Initial vessel state
latitude = 54.1800
longitude = 12.0900
heading = 270.0

# Simulation parameters
SPEED = 2.0          # m/s
DT = 1.0             # Simulation time step (s)
TURN_GAIN = 0.4      # Simplified turning response

# Predefined GPS waypoints
waypoints = [
    (54.1805, 12.0905),
    (54.1810, 12.0910),
    (54.1815, 12.0905)
]

waypoint_index = 0
simulation_time = 0

print("SAILWINT Waypoint Navigation Simulator")
print("=" * 70)

try:

    while waypoint_index < len(waypoints):

        target_lat, target_lon = waypoints[waypoint_index]

        # 1. Calculate distance to current waypoint
        distance = calculate_distance(
            latitude, longitude,
            target_lat, target_lon
        )

        # 2. Check waypoint acceptance radius
        if distance <= WAYPOINT_RADIUS:

            print("\n" + "=" * 70)
            print(f"WAYPOINT {waypoint_index + 1} REACHED!")
            print("=" * 70 + "\n")

            waypoint_index += 1
            continue

        # 3. Calculate desired heading
        desired_heading = calculate_bearing(
            latitude, longitude,
            target_lat, target_lon
        )

        # 4. Calculate rudder command
        error, rudder = calculate_rudder(
            heading, desired_heading
        )

        # Display current vessel state
        print(
            f"Time: {simulation_time:4.0f}s | "
            f"WP: {waypoint_index + 1} | "
            f"Dist: {distance:6.1f}m | "
            f"Heading: {heading:6.1f} | "
            f"Target: {desired_heading:6.1f} | "
            f"Error: {error:6.1f} | "
            f"Rudder: {rudder:6.1f}"
        )

        # 5. Simulate vessel turning
        heading = (
            heading + TURN_GAIN * rudder * DT
        ) % 360

        # 6. Simulate forward movement
        heading_rad = math.radians(heading)

        north = SPEED * math.cos(heading_rad) * DT
        east = SPEED * math.sin(heading_rad) * DT

        latitude += math.degrees(
            north / EARTH_RADIUS
        )

        longitude += math.degrees(
            east / (
                EARTH_RADIUS *
                math.cos(math.radians(latitude))
            )
        )

        simulation_time += DT

        # Prevent endless simulation
        if simulation_time >= 1800:
            print("Simulation time limit reached.")
            break

        # Accelerated simulation
        time.sleep(0.1)

    if waypoint_index == len(waypoints):
        print("\nALL WAYPOINTS REACHED!")
        print("MISSION COMPLETE")
        print("Rudder command: 0 degrees")
        print("Thrust command: OFF")

except KeyboardInterrupt:
    print("\nSimulation stopped by user.")
