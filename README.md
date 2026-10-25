# Smart Technology for Group Awareness – Communication Support for Firefighters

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
