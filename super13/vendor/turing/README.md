# LCD drivers from turing-smart-screen-python

- Source: https://github.com/mathoudebine/turing-smart-screen-python
- Commit: `36ebc0a87729d7142bde2d3147e6fad5414bd75f` (2026-11-22)
- Copyright (C) 2021 Matthieu Houdebine and contributors (see `AUTHORS`)
- License: GPL-3.0-or-later (see `LICENSE`)

`lcd/` is upstream's `library/lcd/` without `lcd_simulated.py`. Changes:

- imports of `library.lcd` and `library.log` point to this package;
- `log.py` is our own small replacement.

Keep other edits out of these files, so they stay easy to update. The drivers
need `pyserial` and `numpy`; `lcd_comm_turing_usb` also needs `pyusb` and
`pycryptodome`. Super13 doesn't use them yet, so the G13 needs none of these.

Before connecting one as a display type: `LcdComm.openSerial()` blocks for up
to 10 seconds and then calls `sys.exit()` if the screen is missing.
