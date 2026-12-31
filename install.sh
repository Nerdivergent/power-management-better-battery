#!/bin/bash
# ups-shutdown installer — portable across distros
# Installs: daemon script, config, systemd user service, cinnamon settings patch (optional)
set -euo pipefail

BASE="$(cd "$(dirname "$0")" && pwd)"
CINNAMON_BAK_SUFFIX=".bak-upsshutdown"

# ── Helpers ──────────────────────────────────────────────────────────────
ok()   { printf "  \033[32m✓\033[0m %s\n" "$1"; }
warn() { printf "  \033[33m!\033[0m %s\n" "$1"; }
fail() { printf "  \033[31m✗\033[0m %s\n" "$1"; }

# ── Preflight ────────────────────────────────────────────────────────────
echo "=== ups-shutdown installer ==="
echo

echo "[0/7] Preflight checks..."

# upower
if command -v upower >/dev/null 2>&1; then
    ok "upower found"
else
    fail "upower not found — install it first"
    echo "    Debian/Ubuntu/Mint: sudo apt install upower"
    echo "    Fedora:              sudo dnf install upower"
    echo "    Arch:                sudo pacman -S upower"
    exit 1
fi

# upower UPS device
if upower -e 2>/dev/null | grep -qi ups; then
    ok "UPS device detected: $(upower -e | grep -i ups | head -1)"
else
    warn "No UPS device found by upower — daemon will keep retrying"
fi

# python3
if command -v python3 >/dev/null 2>&1; then
    ok "python3 found: $(python3 --version)"
else
    fail "python3 not found"
    exit 1
fi

# systemctl --user
if systemctl --user status >/dev/null 2>&1; then
    ok "systemd user session available"
else
    warn "systemd user session not available — daemon will need manual start"
fi

# cinnamon-settings
HAS_CINNAMON=false
CINNAMON_CS=""
for path in \
    /usr/share/cinnamon/cinnamon-settings/modules/cs_power.py \
    /usr/share/cinnamon-settings/modules/cs_power.py \
    /usr/lib/cinnamon-settings/modules/cs_power.py; do
    if [ -f "$path" ]; then
        HAS_CINNAMON=true
        CINNAMON_CS="$path"
        break
    fi
done

if $HAS_CINNAMON; then
    ok "cinnamon settings found: $CINNAMON_CS"
else
    warn "cinnamon settings not found — skipping settings patch (daemon-only install)"
fi

# sudo
if [ "$HAS_CINNAMON" = true ]; then
    if sudo -v 2>/dev/null; then
        ok "sudo available (needed for cinnamon patch)"
    else
        warn "sudo not available — cinnamon patch will need manual application"
    fi
fi

echo

# ── 1. Config ────────────────────────────────────────────────────────────
echo "[1/7] Setting up config..."
mkdir -p ~/.config/ups-shutdown
if [ ! -f ~/.config/ups-shutdown/config.json ]; then
    cp "$BASE/config.json" ~/.config/ups-shutdown/config.json
    ok "Created default config: ~/.config/ups-shutdown/config.json"
else
    ok "Config already exists — leaving as-is"
fi
echo

# ── 2. Cinnamon patch ────────────────────────────────────────────────────
if $HAS_CINNAMON; then
    echo "[2/7] Applying cinnamon settings patch..."
    CINNAMON_BAK="${CINNAMON_CS}${CINNAMON_BAK_SUFFIX}"

    if [ ! -f "$CINNAMON_BAK" ]; then
        sudo cp "$CINNAMON_CS" "$CINNAMON_BAK"
        ok "Backup created: $CINNAMON_BAK"
    else
        ok "Backup already exists"
    fi

    # Patch with detected path
    if sudo -v 2>/dev/null; then
        sudo CINNAMON_CS="$CINNAMON_CS" python3 "$BASE/patch_cs_power.py"
        ok "Patch applied to $CINNAMON_CS"
    else
        warn "Cannot sudo — run manually: sudo python3 $BASE/patch_cs_power.py"
    fi

    # Clear Python cache
    PYCACHE_DIR="$(dirname "$CINNAMON_CS")/__pycache__"
    if [ -d "$PYCACHE_DIR" ]; then
        sudo rm -f "$PYCACHE_DIR"/cs_power*.pyc 2>/dev/null || true
        ok "Cleared Python bytecode cache"
    fi
else
    echo "[2/7] Skipping cinnamon patch (not detected)"
    echo "      To add later: sudo python3 $BASE/patch_cs_power.py"
fi
echo

# ── 3. Systemd user service ──────────────────────────────────────────────
echo "[3/7] Installing systemd user service..."
if systemctl --user status >/dev/null 2>&1; then
    mkdir -p ~/.config/systemd/user
    # Fix paths in the service file for this machine
    sed -e "s|__BASE__|$BASE|g" -e "s|/home/llm|$(eval echo ~)|g" "$BASE/systemd/ups-shutdown.service" > ~/.config/systemd/user/ups-shutdown.service
    systemctl --user daemon-reload

    systemctl --user enable ups-shutdown.service
    ok "Service installed and enabled"
else
    warn "No systemd user session — install manually:"
    echo "    mkdir -p ~/.config/systemd/user"
    echo "    cp $BASE/systemd/ups-shutdown.service ~/.config/systemd/user/"
    echo "    systemctl --user daemon-reload"
    echo "    systemctl --user enable ups-shutdown.service"
fi
echo

# ── 4. Start daemon ──────────────────────────────────────────────────────
echo "[4/7] Starting daemon..."
if systemctl --user status >/dev/null 2>&1; then
    systemctl --user start ups-shutdown.service
    sleep 2
    if systemctl --user is-active ups-shutdown.service >/dev/null 2>&1; then
        ok "Daemon running"
    else
        warn "Daemon may not have started — check: systemctl --user status ups-shutdown"
    fi
else
    warn "Start manually: python3 $BASE/ups-shutdown.py &"
fi
echo

# ── 5. Verify ────────────────────────────────────────────────────────────
echo "[5/7] Verifying..."
if systemctl --user is-active ups-shutdown.service >/dev/null 2>&1; then
    systemctl --user status ups-shutdown.service --no-pager
else
    echo "  (daemon not running — check manually)"
fi
echo

# ── 6. Config summary ────────────────────────────────────────────────────
echo "[6/7] Current config:"
cat ~/.config/ups-shutdown/config.json 2>/dev/null || echo "  (not yet created)"
echo

# ── 7. Done ──────────────────────────────────────────────────────────────
echo "[7/7] Done."
echo
echo "=== Installation complete ==="
echo
echo "To check status:     systemctl --user status ups-shutdown"
echo "To view logs:          cat ~/.config/ups-shutdown/ups-shutdown.log"
echo "To view status JSON:   cat ~/.config/ups-shutdown/status.json"
echo "To edit config:        nano ~/.config/ups-shutdown/config.json"
echo "To test without shutting down: set dry_run=true in config"
echo "To remove:                  ./uninstall.sh"
echo
echo "Cinnamon: cinnamon-settings → Power Management → (Battery page)"
echo "          Look for 'UPS Backup Power' section"