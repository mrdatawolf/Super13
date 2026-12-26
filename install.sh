#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
#
# Copy super13 into your home folder and install its user service. Run it
# again to update after changes.
#
#   ./install.sh            install or update (doesn't start anything new)
#   ./install.sh --enable   also switch from g13-display to super13 now
#
# Files go to ~/.local/share/super13 (a copy, so editing the repo doesn't
# change what runs), with a link in ~/.local/bin. Nothing needs root. The
# older g13-display's files and settings are never changed or removed.
set -euo pipefail

src="$(cd "$(dirname "$0")" && pwd)"
share="${XDG_DATA_HOME:-$HOME/.local/share}/super13"
bin="$HOME/.local/bin"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

echo "Copying files to $share"
(cd "$src" && find super13 examples arduino -type f ! -name '*.pyc' -print0 | sort -z) |
  while IFS= read -r -d '' f; do install -D -m 644 "$src/$f" "$share/$f"; done
install -D -m 755 "$src/bin/super13" "$share/bin/super13"
install -m 644 "$src/VERSION.txt" "$src/README.md" "$src/MODULES.md" "$src/G13.md" "$src/LICENSE" "$share/"

mkdir -p "$bin" "$units" "$apps"
ln -sfn "$share/bin/super13" "$bin/super13"
echo "Linked $bin/super13"
"$bin/super13" migrate

# The desktop may not have ~/.local/bin in its PATH, so use the full path.
sed "s|^Exec=super13|Exec=\"$bin/super13\"|" "$src/super13-settings.desktop" > "$apps/super13-settings.desktop"
echo "Added Super13 Settings to the app menu"

install -m 644 "$src/super13.service" "$units/super13.service"
systemctl --user daemon-reload
echo "Installed $units/super13.service"

if [[ "${1:-}" == "--enable" ]]; then
  if systemctl --user is-enabled --quiet g13-display.service 2>/dev/null; then
    echo "Stopping and disabling g13-display.service"
    systemctl --user disable --now g13-display.service
  fi
  echo "Enabling and starting super13.service"
  systemctl --user enable super13.service
  systemctl --user restart super13.service
  systemctl --user --no-pager status super13.service | head -5
  sleep 2
  "$bin/super13" settings
elif systemctl --user is-active --quiet super13.service; then
  echo "Restarting the running super13.service to load the new version"
  systemctl --user restart super13.service
else
  echo
  echo "Not started. To switch from g13-display to super13:"
  echo "  ./install.sh --enable"
fi
