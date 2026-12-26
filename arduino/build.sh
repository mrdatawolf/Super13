#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
#
# Build super13.hex, which `super13 arduino upload` puts on an Uno. Only needed
# after changing super13/super13.ino. It needs arduino-cli with the arduino:avr
# core and the "MCUFRIEND_kbv" and "Adafruit GFX Library" libraries. Extra
# arguments, such as --config-file, go to arduino-cli.
set -euo pipefail
cd "$(dirname "$0")"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
"${ARDUINO_CLI:-arduino-cli}" "$@" compile -b arduino:avr:uno --output-dir "$out" super13
cp "$out/super13.ino.hex" super13.hex
sha256sum super13/super13.ino > super13.hex.source      # a test checks that they match
echo "Wrote arduino/super13.hex"
