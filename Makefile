PYTHON ?= python3
VENV ?= .venv
PY ?= $(VENV)/bin/python
CONFIG ?= config.yaml
LOG ?= build/live.csv
PLOT ?= build/trajectory.png
LIVE_LOG ?= build/live.csv

.PHONY: gui gui-replay help install install-live editor map test eval live record

help:
	@printf '%s\n' 'make install      Create a virtualenv and install dependencies' \
	  'make install-live Install additional Pi sensor dependencies' \
	  'make editor       Trace and calibrate a floor plan in meters' \
	  'make map          Inspect floor-plan masks' \
	  'make test         Run unit tests' \
	  'make eval         Replay LOG and save PLOT' \
	  'make gui          Show live walking path and step count' \
	  'make gui-replay   Watch a recorded LOG on the map' \
	  'make live         Run live tracking' \
	  'make record       Run live tracking and save LIVE_LOG'

$(VENV)/bin/pip:
	$(PYTHON) -m venv "$(VENV)"

install: $(VENV)/bin/pip
	"$(PY)" -m pip install -r requirements.txt

install-live: $(VENV)/bin/pip
	"$(PY)" -m pip install -r requirements-live.txt

editor:
	"$(PY)" -m offline.map_editor --config "$(CONFIG)"

map:
	"$(PY)" -m shared.floorplan --config "$(CONFIG)"

test:
	"$(PY)" -m unittest discover -s tests -v

eval:
	"$(PY)" -m offline.eval --config "$(CONFIG)" --plot "$(PLOT)" "$(LOG)"

live:
	"$(PY)" -m online.run_live --config "$(CONFIG)"

record:
	"$(PY)" -m online.run_live --config "$(CONFIG)" --log "$(LIVE_LOG)"

gui:
	"$(PY)" -m online.walk_gui --config "$(CONFIG)" $(if $(GUI_LOG),--log "$(GUI_LOG)")

gui-replay:
	"$(PY)" -m online.walk_gui --config "$(CONFIG)" --replay "$(LOG)"
