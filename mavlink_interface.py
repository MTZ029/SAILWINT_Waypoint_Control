import math
import msvcrt
import os
import time
from pathlib import Path

os.environ["MAVLINK20"] = "1"

from pymavlink import mavutil
from wind_service import WindService
from telemetry_logger import TelemetryLogger
from mission_protocol import MissionReceiver
from mission_reader import load_mission

from navigation_controller import (
    calculate_distance,
    calculate_bearing,
    calculate_rudder,
    WAYPOINT_RADIUS,
    EARTH_RADIUS
)

# ==========================================
# SIMULATION PARAMETERS
# ==========================================

SPEED = 2.0
DT = 1.0
TURN_GAIN = 0.4

# Accelerate simulation by 10 times
SIMULATION_FACTOR = 10

# ==========================================
# INITIAL VESSEL STATE
# ==========================================

mission_file = Path(__file__).with_name(
    "test_mission.plan"
)

latitude, longitude, _ = load_mission(mission_file)

# Initial fallback only; a successful QGC mission upload replaces this Home.
home_latitude, home_longitude = latitude, longitude
heading = 270.0
speed = 0.0
rudder = 0.0

waypoints = []
waypoint_index = 0
mission_active = False
last_uploaded_mission = None

# ArduPilot Rover mode IDs; simulated state only.
MODE_HOLD = 4
MODE_AUTO = 10
MODE_RTL = 11
MODE_GUIDED = 15

current_mode = MODE_HOLD
armed = False

# ==========================================
# MAVLINK CONNECTION
# ==========================================

connection = mavutil.mavlink_connection(
    "udpin:127.0.0.1:14551",
    source_system=42,
    source_component=1
)

connection.clients.add(("127.0.0.1", 14550))

connection.clients_last_alive[
    ("127.0.0.1", 14550)
] = time.time()

mission_receiver = MissionReceiver(connection)

# Minimal simulated Rover parameters, not real hardware configuration.
SIM_PARAMS = {"SYSID_THISMAV": 42, "FRAME_CLASS": 2, "ARMING_CHECK": 1}
M = mavutil.mavlink


def send_parameter(name):
    names = list(SIM_PARAMS)
    connection.mav.param_value_send(
        name.encode("ascii"), float(SIM_PARAMS[name]),
        M.MAV_PARAM_TYPE_REAL32, len(names), names.index(name))


def send_home():
    connection.mav.home_position_send(
        int(home_latitude * 1e7), int(home_longitude * 1e7),
        0, 0.0, 0.0, 0.0, [1.0, 0.0, 0.0, 0.0],
        0.0, 0.0, 0.0)


def send_extended_state():
    # Surface vessel: never report an airborne state.
    connection.mav.extended_sys_state_send(
        M.MAV_VTOL_STATE_UNDEFINED, M.MAV_LANDED_STATE_ON_GROUND)


def send_version():
    # Advertise only the mission protocol capabilities used here.
    connection.mav.autopilot_version_send(
        M.MAV_PROTOCOL_CAPABILITY_MISSION_INT | M.MAV_PROTOCOL_CAPABILITY_MAVLINK2,
        0, 0, 0, 0, [0]*8, [0]*8, [0]*8, 0, 0, 0)


def send_health():
    # Simulated sensors and pre-arm checks; no physical hardware is involved.
    sensors = (M.MAV_SYS_STATUS_SENSOR_3D_GYRO |
               M.MAV_SYS_STATUS_SENSOR_3D_ACCEL |
               M.MAV_SYS_STATUS_SENSOR_GPS |
               M.MAV_SYS_STATUS_PREARM_CHECK)
    healthy = sensors if waypoints and not mission_receiver.receiving else sensors & ~M.MAV_SYS_STATUS_PREARM_CHECK
    connection.mav.sys_status_send(sensors, sensors, healthy,
        0, 65535, -1, -1, 0, 0, 0, 0, 0, 0)


print("MAVLink protocol:",
      mavutil.mavlink.WIRE_PROTOCOL_VERSION)

print("=" * 60)
print("SAILWINT AUTONOMOUS NAVIGATION SIMULATOR")
print("=" * 60)
print("Waiting for mission upload from QGroundControl...")
print("SIMULATION ONLY - No physical actuators connected")
print("=" * 60)

last_telemetry = 0.0
last_navigation = time.monotonic()

# Weather worker is independent of navigation and MAVLink sending.
wind_service = WindService()
wind_service.start()
telemetry_logger = TelemetryLogger()

try:

    while True:

        now = time.monotonic()

        # ==================================
        # 1. RECEIVE MAVLINK MESSAGES
        # ==================================

        while True:

            try:
                message = connection.recv_match(
                    blocking=False
                )

            except ConnectionResetError:
                print("Temporary UDP interruption.")
                break

            if message is None:
                break
            
            message_type = message.get_type()

            if message_type in (
                "COMMAND_LONG",
                "COMMAND_INT",
                "SET_MODE",
                "PARAM_REQUEST_LIST",
                "PARAM_REQUEST_READ"
                ):
                print("CONTROL RX:", message)
            
            if message_type.startswith("MISSION"):
                print("MAVLink RX:", message)

            if message_type == "BAD_DATA":
                continue

            # Respond to QGC's initial parameter download.
            if message_type in ("PARAM_REQUEST_LIST", "PARAM_REQUEST_READ"):
                if message.target_system in (0, 42) and message.target_component in (0, 1):
                    if message_type == "PARAM_REQUEST_LIST":
                        for name in SIM_PARAMS:
                            send_parameter(name)
                    else:
                        idx = message.param_index
                        name = message.param_id
                        if isinstance(name, bytes):
                            name = name.decode("ascii", errors="ignore")
                        name = name.rstrip("\x00")
                        if 0 <= idx < len(SIM_PARAMS):
                            name = list(SIM_PARAMS)[idx]
                        if name in SIM_PARAMS:
                            send_parameter(name)
                continue

            previous_waypoints = mission_receiver.waypoints

            mission_receiver.handle_message(message)

            # Handle QGC commands without requiring terminal input.
            valid_mission = (
                bool(waypoints) and not mission_receiver.receiving
                and waypoint_index < len(waypoints)
            )
            if message_type in ("SET_MODE", "COMMAND_LONG", "COMMAND_INT"):
                # Ignore commands addressed to another simulated vehicle.
                if message.target_system not in (0, 42):
                    continue
                if getattr(message, "target_component", 0) not in (0, 1):
                    continue

                command = getattr(message, "command", None)
                result = mavutil.mavlink.MAV_RESULT_UNSUPPORTED
                if command is not None:
                    print(f"COMMAND RECEIVED: {command}")

                # Support both legacy SET_MODE and command-based mode changes.
                if message_type == "SET_MODE" or command == mavutil.mavlink.MAV_CMD_DO_SET_MODE:
                    requested = int(message.custom_mode if message_type == "SET_MODE" else message.param2)
                    if requested == MODE_RTL and armed and not mission_receiver.receiving:
                        # Suspend mission without changing its waypoint index.
                        current_mode = MODE_RTL
                        mission_active = False
                        last_navigation = time.monotonic()
                        result = M.MAV_RESULT_ACCEPTED
                        print("RTL ACCEPTED - RETURNING HOME")
                    elif requested in (MODE_HOLD, MODE_GUIDED, MODE_AUTO):
                        current_mode = requested
                        result = mavutil.mavlink.MAV_RESULT_ACCEPTED
                        # AUTO starts navigation only when armed and a mission exists.
                        mission_active = current_mode == MODE_AUTO and armed and valid_mission
                        if not mission_active:
                            speed = rudder = 0.0
                        last_navigation = time.monotonic()
                        print(f"MODE CHANGED: {current_mode}")
                    else:
                        result = mavutil.mavlink.MAV_RESULT_DENIED

                elif command == M.MAV_CMD_NAV_RETURN_TO_LAUNCH:
                    # Explicit RTL command uses the same simulated mode.
                    if armed and not mission_receiver.receiving:
                        current_mode = MODE_RTL
                        mission_active = False
                        last_navigation = time.monotonic()
                        result = M.MAV_RESULT_ACCEPTED
                        print("RTL ACCEPTED - RETURNING HOME")
                    else:
                        result = M.MAV_RESULT_DENIED

                elif command in (M.MAV_CMD_REQUEST_MESSAGE, M.MAV_CMD_SET_MESSAGE_INTERVAL):
                    msg_id = int(message.param1)
                    # Fixed 1 Hz telemetry: accept only the supported interval.
                    if command == M.MAV_CMD_REQUEST_MESSAGE or message.param2 == 1000000:
                        sender = {242: send_home, 245: send_extended_state,
                                  148: send_version, 1: send_health}.get(msg_id)
                        if sender is not None:
                            sender()
                            result = M.MAV_RESULT_ACCEPTED
                elif command == M.MAV_CMD_REQUEST_AUTOPILOT_CAPABILITIES:
                    send_version()
                    result = M.MAV_RESULT_ACCEPTED
                elif command == M.MAV_CMD_GET_HOME_POSITION:
                    send_home()
                    result = M.MAV_RESULT_ACCEPTED

                elif command == mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM:
                    if message.param1 == 1 and valid_mission:
                        armed = True
                        mission_active = current_mode == MODE_AUTO
                        last_navigation = time.monotonic()
                        result = mavutil.mavlink.MAV_RESULT_ACCEPTED
                        print("SIMULATED VEHICLE ARMED")
                    elif message.param1 == 0:
                        armed = mission_active = False
                        current_mode = MODE_HOLD
                        speed = rudder = 0.0
                        result = mavutil.mavlink.MAV_RESULT_ACCEPTED
                        print("SIMULATED VEHICLE DISARMED")
                    else:
                        result = mavutil.mavlink.MAV_RESULT_DENIED

                elif command == mavutil.mavlink.MAV_CMD_MISSION_START:
                    if valid_mission and armed:
                        current_mode = MODE_AUTO
                        mission_active = True
                        last_navigation = time.monotonic()
                        result = mavutil.mavlink.MAV_RESULT_ACCEPTED
                        print("MISSION START ACCEPTED - SIMULATED NAVIGATION STARTED")
                    else:
                        result = mavutil.mavlink.MAV_RESULT_DENIED
                        print("Mission start denied: arm and upload a valid mission first")

                # Unsupported commands (including interval requests) are explicitly
                # rejected rather than falsely reporting successful execution.
                # Legacy SET_MODE is confirmed through the next heartbeat instead.
                if command is not None:
                    connection.mav.command_ack_send(
                        command, result, 0, 0,
                        message.get_srcSystem(), message.get_srcComponent()
                    )
                    print(f"COMMAND ACK: {command}, RESULT: {result}")
                # Publish changed mode/arming state on the next loop iteration.
                last_telemetry = 0.0

            # Detect a newly completed mission upload
            if (
                message_type == "MISSION_ITEM_INT"
                and not mission_receiver.receiving
                and mission_receiver.waypoints
                is not previous_waypoints
                and mission_receiver.waypoints
            ):

                uploaded = tuple(
                    mission_receiver.waypoints
                )

                # QGC/ArduPilot mission item zero is the planned Home.
                # Update RTL and HOME_POSITION together, without moving the vessel.
                home_latitude, home_longitude = uploaded[0]
                send_home()
                print(f"HOME UPDATED FROM QGC: {home_latitude:.7f}, {home_longitude:.7f}")

                # Only subsequent items are navigation waypoints.
                waypoints = list(uploaded[1:])

                waypoint_index = 0
                current_mode = MODE_HOLD
                armed = False
                mission_active = False
                speed = 0.0
                rudder = 0.0

                last_uploaded_mission = uploaded

                print("\n" + "=" * 60)
                print("NEW MISSION RECEIVED")
                print(f"Navigation waypoints: {len(waypoints)}")
                print("=" * 60)

                for i, (lat, lon) in enumerate(
                    waypoints, start=1
                ):
                    print(f"WP {i}: {lat}, {lon}")

                # Wait for a remote start command or local simulation fallback.
                print("Start mission from QGroundControl or press Y.")
                mission_active = False
                last_navigation = time.monotonic()

            elif (
                message_type == "MISSION_COUNT"
                and getattr(message, "mission_type", 0) == 0
            ):
                # Stop and disarm during mission replacement.
                current_mode = MODE_HOLD
                armed = False
                mission_active = False
                speed = 0.0
                rudder = 0.0

        # ==================================
        # 2. NAVIGATION CONTROLLER
        # ==================================
        if msvcrt.kbhit():
            key = msvcrt.getwch().lower()
            if key == "y" and waypoints and not mission_receiver.receiving:
                if waypoint_index < len(waypoints):
                    # Local simulation fallback mirrors the remote start state.
                    armed = True
                    current_mode = MODE_AUTO
                    mission_active = True
                    last_navigation = time.monotonic()
                    print("SIMULATED NAVIGATION STARTED")

            elif key == "n":
                current_mode = MODE_HOLD
                armed = False
                mission_active = False
                speed = 0.0
                rudder = 0.0
                print("SIMULATED NAVIGATION STOPPED")

        now = time.monotonic()

        if now - last_navigation >= DT / SIMULATION_FACTOR:

            last_navigation = now

            if mission_active or (armed and current_mode == MODE_RTL):

                # RTL uses the latest uploaded planned Home, also reported to QGC.
                returning = current_mode == MODE_RTL
                target_lat, target_lon = (
                    (home_latitude, home_longitude) if returning
                    else waypoints[waypoint_index]
                )

                distance = calculate_distance(
                    latitude,
                    longitude,
                    target_lat,
                    target_lon
                )

                # Check waypoint acceptance radius
                if returning and distance <= WAYPOINT_RADIUS:
                    # Stop at Home without advancing or deleting the mission.
                    current_mode = MODE_HOLD
                    armed = mission_active = False
                    speed = rudder = 0.0
                    print("HOME REACHED - HOLD")
                    last_telemetry = 0.0

                elif distance <= WAYPOINT_RADIUS:

                    print(
                        f"\nWAYPOINT "
                        f"{waypoint_index + 1} REACHED!"
                    )

                    connection.mav.mission_item_reached_send(waypoint_index + 1)
                    waypoint_index += 1

                    if waypoint_index >= len(waypoints):

                        mission_active = False
                        speed = 0.0
                        rudder = 0.0

                        current_mode = MODE_HOLD
                        armed = False
                        print("\nMISSION COMPLETE")
                        print("ALL WAYPOINTS REACHED")
                        print("Rudder: 0 degrees")
                        print("Simulated thrust: OFF")

                else:

                    desired_heading = calculate_bearing(
                        latitude,
                        longitude,
                        target_lat,
                        target_lon
                    )

                    error, rudder = calculate_rudder(
                        heading,
                        desired_heading
                    )

                    # Simplified vessel turning model
                    heading = (
                        heading + TURN_GAIN * rudder * DT
                    ) % 360

                    # Slow near Home to reduce overshoot in the discrete model.
                    speed = min(SPEED, distance / (2 * DT)) if returning else SPEED

                    heading_rad = math.radians(heading)

                    north = (
                        speed * math.cos(heading_rad) * DT
                    )

                    east = (
                        speed * math.sin(heading_rad) * DT
                    )

                    latitude += math.degrees(
                        north / EARTH_RADIUS
                    )

                    longitude += math.degrees(
                        east / (
                            EARTH_RADIUS *
                            math.cos(math.radians(latitude))
                        )
                    )

            else:

                speed = 0.0
                rudder = 0.0

        # ==================================
        # 3. SEND TELEMETRY TO QGROUNDCONTROL
        # ==================================

        if now - last_telemetry >= 1.0:

            last_telemetry = now

            timestamp = int(now * 1000) % (2**32)

            # Report actual simulated mode and arming state to QGC.
            base_mode = mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED
            if armed:
                base_mode |= mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
            connection.mav.heartbeat_send(
                mavutil.mavlink.MAV_TYPE_SURFACE_BOAT,
                mavutil.mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA,
                base_mode,
                current_mode,
                mavutil.mavlink.MAV_STATE_ACTIVE if armed else mavutil.mavlink.MAV_STATE_STANDBY
            )

            wind_service.publish(connection.mav)
            send_health()
            send_home()
            send_extended_state()
            # Report current mission sequence (home is sequence zero).
            if waypoints:
                connection.mav.mission_current_send(min(waypoint_index + 1, len(waypoints)))

            connection.mav.gps_raw_int_send(
                int(time.time() * 1000000),
                3,
                int(latitude * 1e7),
                int(longitude * 1e7),
                0,
                100,
                100,
                int(speed * 100),
                int(heading * 100),
                12
            )

            heading_rad = math.radians(heading)

            vx = int(
                speed * math.cos(heading_rad) * 100
            )

            vy = int(
                speed * math.sin(heading_rad) * 100
            )

            connection.mav.global_position_int_send(
                timestamp,
                int(latitude * 1e7),
                int(longitude * 1e7),
                0,
                0,
                vx,
                vy,
                0,
                int(heading * 100)
            )

            connection.mav.vfr_hud_send(
                0.0,
                speed,
                int(heading),
                0,
                0.0,
                0.0
            )

            yaw = math.radians(
                (heading + 180) % 360 - 180
            )

            connection.mav.attitude_send(
                timestamp,
                0.0,
                0.0,
                yaw,
                0.0,
                0.0,
                0.0
            )

            # Reset target fields when stationary; do not log an old target.
            distance = desired_heading = error = None
            if mission_active or (armed and current_mode == MODE_RTL):

                # RTL uses the latest uploaded planned Home, also reported to QGC.
                returning = current_mode == MODE_RTL
                target_lat, target_lon = (
                    (home_latitude, home_longitude) if returning
                    else waypoints[waypoint_index]
                )

                distance = calculate_distance(
                    latitude,
                    longitude,
                    target_lat,
                    target_lon
                )

                desired_heading = calculate_bearing(
                    latitude,
                    longitude,
                    target_lat,
                    target_lon
                )

                error, _ = calculate_rudder(
                    heading,
                    desired_heading
                )

                print(
                    ("RTL | " if returning else f"WP: {waypoint_index + 1}/{len(waypoints)} | ") +
                    f"Distance: {distance:.1f} m | "
                    f"Heading: {heading:.1f} | "
                    f"Target: {desired_heading:.1f} | "
                    f"Error: {error:.1f} | "
                    f"Rudder: {rudder:.1f}"
                )

            else:

                print("Vessel stationary - waiting")

            # Record local telemetry without changing navigation or wind publishing.
            wind_data, wind_status = wind_service.snapshot()
            telemetry_logger.record(
                wind_data, wind_status, latitude_deg=latitude, longitude_deg=longitude,
                speed_mps=speed, heading_deg=heading, desired_heading_deg=desired_heading,
                heading_error_deg=error, rudder_deg=rudder, distance_m=distance,
                waypoint_index=waypoint_index + 1 if waypoints and waypoint_index < len(waypoints) and current_mode != MODE_RTL else None,
                mode={MODE_HOLD: "HOLD", MODE_AUTO: "AUTO", MODE_RTL: "RTL", MODE_GUIDED: "GUIDED"}.get(current_mode, str(current_mode)),
                armed=armed)

        time.sleep(0.1)

except KeyboardInterrupt:

    print("\nSimulation stopped by user.")

finally:

    telemetry_logger.close()
    wind_service.close()
    connection.close()
