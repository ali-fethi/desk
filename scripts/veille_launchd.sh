#!/bin/sh
# Veille du Desk même serveur éteint : agent macOS (launchd) qui lance un passage toutes les 3 heures.
# Usage : scripts/veille_launchd.sh install | uninstall | status
set -e
LABEL=local.desk.veille
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DESK="$(cd "$(dirname "$0")/.." && pwd)"
case "$1" in
  install)
    mkdir -p "$HOME/Library/LaunchAgents" "$DESK/data/veille"
    cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$DESK/.venv/bin/python</string><string>-m</string><string>veille.run</string></array>
  <key>WorkingDirectory</key><string>$DESK</string>
  <key>StartInterval</key><integer>10800</integer>
  <key>StandardOutPath</key><string>$DESK/data/veille/launchd.log</string>
  <key>StandardErrorPath</key><string>$DESK/data/veille/launchd.log</string>
</dict></plist>
PL
    launchctl unload "$PLIST" 2>/dev/null || true
    launchctl load "$PLIST" && echo "installé : $PLIST" ;;
  uninstall)
    launchctl unload "$PLIST" 2>/dev/null || true; rm -f "$PLIST"; echo "désinstallé" ;;
  status)
    launchctl list | grep "$LABEL" || echo "non installé" ;;
  *) echo "usage : $0 install | uninstall | status"; exit 1 ;;
esac
