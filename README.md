# Smart Technology for Group Awareness – Communication Support for Firefighters

For Raspberry Pi setup and live tracking, see [FP-PDR](#fp-pdr).

A student project on supporting group awareness in firefighting teams with a shared, AI-supported 2D floor plan.

## About

During an indoor operation, firefighters report what they see by radio. The incident commander has to build a picture of the building from these messages while radio traffic keeps increasing.

The goal of this project is to improve group awareness: all roles, from the incident commander to the squad inside the building, should share the same picture of the situation, while voice radio traffic is reduced.

To this end, our student team is developing a shared floor plan that shows findings as markers, together with the firefighter's position and viewing direction. Later, these markers are to be set automatically from voice reports.

This repository contains the map prototype and a script for the project timeline. Speech recognition is in development and not yet included.

## Features

- Interactive floor plan with zoom and pan
- Room detection: the map detects which of the 8 rooms the firefighter is in and focuses on it
- Markers for firefighter, victim, fire and exit
- Marker positions are read from `positions.json` every 0.5 seconds
- Compass showing the viewing direction, prepared for sensor input
- Gantt chart generated from a Trello export

## How it works

```mermaid
flowchart LR
    A[DynamicPos.py] -->|writes| B[positions.json]
    B -->|read every 0.5 s| C[test.html]
```

`DynamicPos.py` currently writes example positions. In the final system, speech recognition and AI will write to `positions.json` instead.

## Getting started

### Requirements

- Python 3
- A current web browser

### Running the map

```bash
git clone https://github.com/FouaadKhani/IFIS-Seminar-Fire-Fighting.git
cd IFIS-Seminar-Fire-Fighting
git checkout mapping
python -m http.server 8000
```

Open `http://localhost:8000/test.html` in your browser.

A local web server is required because the browser does not allow the page to load `positions.json` when the file is opened directly.

### Usage

| Action | Result |
|---|---|
| Drag the firefighter marker into a room | The map zooms into the room and shows only its markers |
| Click on the floor plan | Moves the firefighter marker to that point |
| Press `Esc` | Shows the full floor plan |
| Edit `positions.json` or run `DynamicPos.py` | Markers update within 0.5 seconds |

### Project timeline

```bash
pip install matplotlib
python trello_gantt.py board.json
```

Creates `trello_gantt.png` from a Trello JSON export (board menu → Print, export and share → Export as JSON).

## Project structure

```
main
└── trello_gantt.py       Gantt chart from a Trello export

mapping
├── test.html             Floor plan (Leaflet)
├── DynamicPos.py         Writes positions.json (placeholder for the AI)
├── positions.json        Marker positions and orientation
└── Grundriss.png         Floor plan of the test apartment
```

# FP-PDR

Each Raspberry Pi 5 reads its MPU6050 accelerometer and gyroscope, estimates its position on the floor plan, and measures BLE signal strength from nearby helmet nodes. The map compiler follows the labeled-mask approach in sections IV-A and IV-D of the FP-BP paper. FP-PDR uses explicit corridor, room and stair labels and adapts post-correction to a raycast and a nearest-reachable-cell snap. [FP-BP paper](https://arxiv.org/html/2504.09905v1)

## Setup and commands

Use Python 3.11 or newer. On Raspberry Pi OS, the system packages `python3-venv` and `libcairo2` provide virtual environments and SVG rendering support.

Install `i2c-tools` with `sudo apt install i2c-tools` on each Pi. It provides `i2cget`, which you need for the MPU6050 hardware check. With I²C enabled and the sensor connected at the default address, run `i2cget -y 1 0x68 0x75`. A standard MPU6050 returns `0x68`.

### First run with your own floor plan

A clone can run without `examples/` or `tests/`. Run these commands from the main project folder on the Pi desktop:

```sh
make install-live
make editor
```

Import your drawing, set the scale in meters, mark the walkable areas and entry point, and save the project as `my-floor` (see [Prepare a building map](#prepare-a-building-map)). If your Pi already has a saved `my-floor/` folder containing `config.yaml` and `labels.png`, you can use it directly.

```sh
make map CONFIG=my-floor/config.yaml
make gui CONFIG=my-floor/config.yaml
```

Use your saved floor’s config for tracking, recording, and replay. Running `make gui` without `CONFIG` loads the root `config.yaml`, which references `examples/floor.svg`. To use the short command with your own floor, set the shell default with `export CONFIG=my-floor/config.yaml`.

Use `make record` to save a real walk and `make eval` to replay it. Override `CONFIG`, `LIVE_LOG`, `LOG` and `PLOT` on the Make command line. Set `PY` to use an existing Python environment.

## Watch a walk on the map

Run `make gui CONFIG=my-floor/config.yaml` on the Pi desktop to see the live position, estimated path, step count, direction and latest peer RSSI. The orange arrow shows helmet heading relative to the drawing (0° right, 90° up). The blue line joins map-corrected step positions. Its length is shown in meters. Heading uses all three gyro axes and the vertical direction estimated from smoothed acceleration. Hold the sensor still at startup, then rotate it about the vertical to turn. Each detected step advances along the estimated heading. Walking backward or sidestepping while facing the same direction requires separate travel-direction information.

To record while watching, run `make gui CONFIG=my-floor/config.yaml GUI_LOG=build/walk-02.csv` with a new filename. Use one live tracker process per helmet. To watch an existing recording at its original pace without accessing hardware, run `make gui-replay CONFIG=my-floor/config.yaml LOG=build/walk-01.csv` with the config used during recording. The final path stays visible until you close the window.

## Prepare a building map

Run `make editor` on the Pi desktop (on Raspberry Pi OS, install `python3-tk` if Tkinter is missing).

1. Choose **Open plan** and select a PNG, JPG, SVG, or DXF drawing.
2. Select **Measure**, click both ends of a known length, and enter its length in meters. One measurement is enough for a plan drawn to scale. You can mark additional dimensions. The editor fits one uniform scale to all marked lengths, so use an undistorted plan.
3. Select a feature such as **Room**, choose its color using the swatch, then click the corners of its outline and select **Finish area**. Trace corridors and door openings too. Later shapes cover earlier ones. Unmarked space becomes wall. **Undo** removes the last point or completed mark, and Escape cancels an unfinished mark.
4. Select **Place entry** and click inside a traced walkable area. Set the starting heading in degrees counterclockwise from the plan’s positive x-axis (right).
5. Select **Save tracker project** and enter a new folder name. The editor writes `labels.png` and a calibrated `config.yaml`. For a folder named `my-floor`, run `make map CONFIG=my-floor/config.yaml` to inspect it or `make live CONFIG=my-floor/config.yaml` to track there. Reopen the drawing with `make editor CONFIG=my-floor/config.yaml`. Keep the source drawing in place for editing. Tracking uses the exported labels.

### Preparing a labeled image by hand

The default feature colors for hand-prepared images are shown below.

| Feature | RGB hex |
| --- | --- |
| Wall, obstacle or outside | `#000000` |
| Corridor | `#FFFFFF` |
| Room | `#00FF00` |
| Door | `#FF0000` |
| Stairs | `#0000FF` |

Use PNG for sharp boundaries. JPG pixels are matched to the nearest color within `color_tolerance` per channel. Unrecognized pixels are treated as walls. SVG renders at its intrinsic pixel size. DXF model-space drawings must use filled entities with matching true colors. Set the DXF map scale and origin against the rasterized extents, and inspect mask counts with `make map`. CAD annotation and automatic interpretation of engineering drawings are outside the map format.

Set each floor’s `image`, `meters_per_pixel` and lower-left `origin` in `config.yaml`. Floor IDs increase with elevation. The axes are metric, with x to the right, y up, and heading in degrees counterclockwise from +x. Live tracking and replay use the configured starting floor throughout each run. Configure the surveyed entry pose under `start`, and keep the helmet still there during initial gyro bias estimation.

## Radio and recording

Run live tracking on each helmet with Bluetooth powered on and the BlueZ service running. The radios advertise the same project service UUID and listen for other nodes with that UUID. Use the same `live.ble.service_uuid` on every helmet. Set `live.ble.adapter` if the Bluetooth controller has a different name from `hci0`. The adapter must support simultaneous LE advertising and scanning.

Each received observation contains elapsed time in seconds (`t`), the transmitting peer's Bluetooth address (`peer`), and received signal strength (`rssi_dbm`). The receiver measures the strength. Positions come from the IMU and map. RSSI is collected for peer proximity and later calibration. The scanner uses the advertisement callback and the advertiser registers with BlueZ. [Bleak scanner](https://bleak.readthedocs.io/en/latest/api/scanner.html) · [BlueZ advertising](https://bluez.readthedocs.io/en/latest/advertising-api/)

Each recorded row contains `t,ax,ay,az,gx,gy,gz,rssi`. The IMU units are seconds, m/s² and rad/s. The final field is a JSON array of new radio observations since the previous row. An empty array means no new matching advertisements arrived. For evaluation, synchronized ground truth may be appended as `x,y,floor` with optional `heading_rad,step_count`. Replay also accepts earlier IMU-only recordings.

## Live tracking

Enable I²C on the Pi and verify the bus, address, and helmet gyro-z orientation against the installed hardware. The example YAML uses bus 1 and MPU6050 address `0x68`. `make live` reads both sensors from the MPU6050 over I²C.

```sh
make install-live
make live CONFIG=my-floor/config.yaml
make record CONFIG=my-floor/config.yaml LIVE_LOG=build/walk.csv
make eval CONFIG=my-floor/config.yaml LOG=build/walk.csv PLOT=build/walk.png
```

The live process prints JSON at startup, on each step, and when peer readings arrive. Set `live.udp` to `[host, port]` to publish the same JSON over UDP. Recording opens a new CSV and flushes each sample. Stop recording with Ctrl+C.

## Project layout

Run the Makefile commands from the main folder, alongside this README and the default `config.yaml`.

| Folder | Files | When to use them |
| --- | --- | --- |
| `online/` | `walk_gui.py`, `run_live.py`, `sensors.py`, `peer_radio.py` | Use `make gui`, `make live`, or `make record` on the Pi. The GUI also plays back a recorded walk with `make gui-replay`. |
| `offline/` | `map_editor.py`, `map_drawing.py`, `eval.py` | Prepare a floor before a walk with `make editor`, or evaluate a recording afterward with `make eval`. |
| `shared/` | `config.py`, `floorplan.py`, `pdr.py`, `particle_filter.py`, `tracking.py` | Live tracking and replay use the same configuration, map, step detector, and position estimator. Use `make map` to inspect the map independently. |
| `tests/` (optional) | Automated checks | Only `make test` uses this folder. Live tracking, recording, and replay work without it. |

To run a Python entry point directly from the main folder, use its module name, for example `.venv/bin/python -m online.walk_gui --config my-floor/config.yaml` or `.venv/bin/python -m offline.map_editor`.
