#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
#
# Copy super13 into your home folder and install its user service. Run it
# again to update after changes.
#
#   ./install.sh            install or update (doesn't start anything new)
#   ./install.sh --enable   also switch from g13-display to super13 now
#   ./install.sh --check    only see whether this computer has what's needed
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

stop() { echo "install.sh: $*" >&2; exit 1; }

# ---- Look before changing anything.
[[ $# -le 1 && "${1:-}" =~ ^(|--enable|--check)$ ]] || stop "use it with nothing, --enable or --check"
[[ "$(uname -s)" == Linux ]] || stop "super13 only works on Linux"
[[ $EUID -ne 0 ]] || stop "run it as yourself, without sudo: it installs into your home folder"
for tool in find sort install ln sed systemctl; do
  command -v "$tool" >/dev/null || stop "this needs the '$tool' command, which isn't on this computer"
done
service_env="$(systemctl --user show-environment 2>/dev/null)" ||
  stop "can't reach your systemd user session, which runs super13. Log in normally, not with su or sudo"
# The service may find another Python than this terminal does, so check that one.
service_path="$(sed -n 's/^PATH=//p' <<<"$service_env")"
python="$(PATH="${service_path:-$PATH}" command -v python3)" || stop "python3 isn't installed"
echo "Checking this computer"
"$python" -B "$src/bin/super13" check || { echo; stop "nothing was installed. Add what's missing, then run this again"; }
[[ "${1:-}" != "--check" ]] || exit 0
echo

echo "Copying files to $share"
(cd "$src" && find super13 modules examples arduino -type f ! -name '*.pyc' -print0 | sort -z) |
  while IFS= read -r -d '' f; do install -D -m 644 "$src/$f" "$share/$f"; done
install -D -m 755 "$src/bin/super13" "$share/bin/super13"
install -m 644 "$src/VERSION.txt" "$src/README.md" "$src/MODULES.md" "$src/G13.md" "$src/LICENSE" "$share/"

mkdir -p "$bin" "$units" "$apps"
ln -sfn "$share/bin/super13" "$bin/super13"
echo "Linked $bin/super13"
"$python" "$bin/super13" migrate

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
  "$python" "$bin/super13" settings
elif systemctl --user is-active --quiet super13.service; then
  echo "Restarting the running super13.service to load the new version"
  systemctl --user restart super13.service
else
  echo
  echo "Not started. To switch from g13-display to super13:"
  echo "  ./install.sh --enable"
fi

case ":$PATH:" in
  *":$bin:"*) ;;
  *) echo; echo "Note: $bin isn't in your PATH, so type $bin/super13 instead of super13" ;;
esac
