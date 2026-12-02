# SAILWINT – Autonomous Maritime Navigation Prototype

## Overview

A Python-based autonomous maritime navigation prototype integrated with QGroundControl through the MAVLink 2.0 communication protocol.

The project demonstrates autonomous waypoint navigation, rudder feedback control, external weather API integration, persistent offline data buffering, telemetry recording and post-mission performance analysis.

The system operates with QGroundControl without requiring modifications to its source code.

## Key Features

- MAVLink 2.0 communication over UDP
- Mission planning and waypoint upload through QGroundControl
- Autonomous waypoint tracking
- Heading and rudder feedback control
- Return to Home (RTL)
- External wind data integration using Open-Meteo
- Persistent SQLite data buffering
- Automatic fallback during internet interruptions
- Automatic API recovery after reconnection
- Non-blocking background weather data retrieval
- Automatic CSV telemetry recording
- Post-mission performance analysis and visualization

## System Architecture

```mermaid
flowchart TD
    QGC[QGroundControl] <-->|MAVLink 2.0 / UDP| MAV[MAVLink Interface]
    MAV <--> MP[Mission Protocol]
    MAV <--> NAV[Navigation Controller]
    NAV --> SIM[Simulated Vessel State]

    API[Open-Meteo API] --> WS[Background Wind Service]
    WS <--> AH[API Handler]
    AH <--> DB[(SQLite Data Buffer)]
    WS --> MAV

    MAV --> TL[Telemetry Logger]
    TL --> CSV[CSV Mission Recording]
    CSV --> MA[Mission Analysis]
    MA --> DASH[Performance Dashboard]
```

## Project Structure

| File | Description |
|---|---|
| `mavlink_interface.py` | Main simulator and MAVLink communication |
| `boat_simulator.py` | Standalone vessel simulation demonstration |
| `mission_protocol.py` | MAVLink mission upload handling |
| `mission_reader.py` | QGroundControl mission file processing |
| `navigation_controller.py` | Waypoint tracking and rudder control |
| `wind_api.py` | External weather API integration |
| `wind_service.py` | Background wind data retrieval |
| `api_handler.py` | API validation and offline fallback |
| `data_buffer.py` | Persistent SQLite data storage |
| `telemetry_logger.py` | Automatic CSV telemetry recording |
| `mission_analysis.py` | Mission performance analysis |
| `test_mission.plan` | Example QGroundControl mission |
| `requirements.txt` | Python dependencies |

## Installation

### Prerequisites

- Python
- QGroundControl
- Git (optional)

The current implementation has been tested on Windows using Python 3.14.

Install the required Python packages:

```bash
python -m pip install -r requirements.txt
```

## Running the Simulator

1. Open QGroundControl.
2. Open a terminal inside the project directory.
3. Start the simulator:

```bash
python mavlink_interface.py
```

4. Wait for the simulated vessel to appear in QGroundControl.
5. Create and upload a waypoint mission.
6. Start autonomous navigation.
7. Monitor the vessel position, heading and mission progress.
8. Activate Return to Home when required.

Stop the simulator using Ctrl+C.

Do not run the standalone boat simulator simultaneously with the main MAVLink interface.

## MAVLink Communication

| Parameter | Value |
|---|---|
| Protocol | MAVLink 2.0 |
| Transport | UDP |
| IP address | 127.0.0.1 |
| QGroundControl port | 14550 |
| Simulator port | 14551 |
| System ID | 42 |
| Component ID | 1 |

## Wind Data and Offline Operation

The prototype retrieves model-based wind speed and direction from the Open-Meteo API.

Weather data is retrieved independently of the navigation loop to prevent network delays from blocking vessel navigation.

The system distinguishes between three data states:

| Status | Description |
|---|---|
| LIVE | Successfully retrieved API data |
| CACHE | Previously stored data used during API unavailability |
| UNAVAILABLE | No usable data available |

Cached data is stored persistently in a local SQLite database. Data age and staleness are monitored to distinguish recent information from outdated information.

The navigation simulation continues independently of external API availability.

## Telemetry Recording

A new timestamped CSV recording is automatically created when the main simulator starts.

Recordings are stored in:

```text
data/logs/
```

Recorded information includes:

- UTC timestamp
- GPS coordinates
- Vessel speed and heading
- Desired heading and heading error
- Rudder angle
- Distance to active target
- Navigation mode and waypoint index
- Wind speed and direction
- Wind data availability and age

Telemetry is recorded approximately once per second.

## Mission Performance Analysis

After completing a mission, run:

```bash
python mission_analysis.py
```

The script automatically loads the latest mission recording and generates a performance dashboard containing:

- Recorded vessel trajectory
- Actual and desired heading
- Heading error and rudder response
- Distance to active target
- Wind conditions
- Wind data availability
- Mission performance statistics

The analysis operates offline and does not require QGroundControl to be running.

## Validation

The following functionalities have been tested in the Windows simulation environment:

- MAVLink communication
- Mission upload and activation
- Autonomous waypoint tracking
- Return to Home
- External wind API retrieval
- Internet interruption and recovery
- Persistent data buffering
- Automatic telemetry recording
- Post-mission performance analysis

## Current Limitations

- This project is a simulation prototype and does not directly control physical actuators.
- The vessel dynamics and rudder controller are simplified.
- Wind information is model-based rather than measured by onboard sensors.
- The current weather API uses a predefined geographical location.
- Wind data is currently used for monitoring rather than wind-aware route optimization.
- Return to Home does not include obstacle avoidance.
- Simulation time is accelerated relative to real elapsed time.
- Full planned-route reconstruction and independent waypoint completion verification require additional mission metadata.
- Windows-specific keyboard handling requires adaptation for macOS and Linux.
- Physical hardware integration and maritime safety validation remain necessary before real autonomous operation.

## Future Development

- Integration with SAILWINT's operational API
- Onboard sensor integration
- Embedded controller communication
- Physical vessel dynamics and actuator integration
- Wind-aware navigation optimization
- Hardware-in-the-loop validation
- Custom SAILWINT QGroundControl interface

## Project Status

**Functional simulation prototype – December 2026**

Developed for the SAILWINT autonomous maritime navigation initiative.