#!/bin/bash
# ups-shutdown uninstaller
set -euo pipefail

BASE="/home/llm/Program development projects/ups-shutdown"
CINNAMON_CS="/usr/share/cinnamon/cinnamon-settings/modules/cs_power.py"
CINNAMON_BAK="${CINNAMON_CS}.bak-upsshutdown"

echo "=== ups-shutdown uninstaller ==="

# 1. Stop and disable the daemon
echo "[1/4] Stopping daemon..."
systemctl --user stop ups-shutdown.service 2>/dev/null || true
systemctl --user disable ups-shutdown.service 2>/dev/null || true
rm -f ~/.config/systemd/user/ups-shutdown.service
systemctl --user daemon-reload
echo "  Daemon stopped and removed."

# 2. Restore cinnamon cs_power.py
echo "[2/4] Restoring cinnamon cs_power.py..."
if [ -f "$CINNAMON_BAK" ]; then
    sudo cp "$CINNAMON_BAK" "$CINNAMON_CS"
    echo "  Restored from backup."
else
    echo "  No backup found — cs_power.py may need manual restore."
fi

# 3. Remove config (optional — keep if asked)
echo "[3/4] Config..."
read -p "Remove ~/.config/ups-shutdown/? [y/N] " answer
if [ "$answer" = "y" ] || [ "$answer" = "Y" ]; then
    rm -rf ~/.config/ups-shutdown
    echo "  Config removed."
else
    echo "  Config kept."
fi

# 4. Done
echo "[4/4] Done."
echo ""
echo "=== Uninstall complete ==="
echo ""
echo "To reinstall:  ./install.sh"