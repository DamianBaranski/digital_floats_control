# Digital Floats Control

A manufacturing tool for digital floats device

## Quick Start

```bash
# Create and activate virtual environment
python -m venv venv
source venv/bin/activate  # On Linux/Mac
# or
.\venv\Scripts\activate  # On Windows

# Install and run
pip install -e .
python main.py
```

## Features

- **Status**: device information, switches, system reset, remote control, firmware update and the history of movements
  - LEDs on the panel are animated in the same way as on the device. The rudder LED shows channels with the rudder
    setting, the left part is the lower channel. The device doesn't know which gear is connected to which channel, so
    select it with the `LEDs...` button (stored in `~/.digital_floats_control.json`).
- **Settings**: channel settings, loaded automatically after the connection
- **Monitoring** and **Channel Error Status**: live data, refreshed about every 0.5s
- **Logs**: messages sent by the device

Tabs can be dragged out of the window. The status bar at the bottom shows the state of the connection.

The history is created from the periodically read states, so movements shorter than about 0.5s can be missed.
It is kept only until the application is closed, use the export buttons to save it.

**Remote control moves real motors.** It starts with the current position of the switches. The device returns to its
own switches 1s after the last message, also when the application is closed or the cable is disconnected.

## Project Structure

```
pc_app/
├── main.py                      # Starts the application
├── src/core/
│   ├── app.py                   # Main window, connection and periodic reading of data
│   ├── firmware_update.py       # Firmware update procedure
│   ├── led_model.py             # Colors of LEDs, the same logic as in the firmware
│   ├── movement_tracker.py      # History of movements
│   ├── datatypes/               # Data structures of the protocol
│   └── protocol/                # Frames, requests and the serial port thread
├── src/ui/widgets/              # Tabs and dialogs
├── utils/firmware_uploader.py   # Firmware update from the command line
├── devsim/                      # Device simulator
├── examples/                    # Usage of the protocol from scripts
└── tests/                       # Unit tests
```

Responses are received in a separate thread. `DigitalFloatsApp` passes them to the main thread, because widgets can't be
used from other threads.

## Tests

```bash
python -m unittest discover -s tests
```

The tests use a simulated device on a pseudo terminal, so they run only on Linux and macOS.

## Dependencies

- Python >= 3.6
- pyserial >= 3.5
- requests >= 2.31.0
- Pillow >= 10.0.0
- tqdm >= 4.60.0 (command line firmware uploader)
