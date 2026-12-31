# Install Guide — Power Management Better Battery

This guide walks you through installing the UPS shutdown daemon and the
Cinnamon settings integration on your Linux machine. It is self-contained —
all steps, exact commands, and verification are here.

---

## Prerequisites

Before you begin, verify these are present on your system:

```bash
# 1. upower (UPS telemetry)
command -v upower && upower -e | grep -i ups && echo "✓ upower OK" || echo "✗ upower missing"

# 2. python3
python3 --version && echo "✓ python3 OK" || echo "✗ python3 missing"

# 3. systemctl (systemd)
systemctl --user status >/dev/null 2>&1 && echo "✓ systemd user OK" || echo "✗ systemd user missing"

# 4. cinnamon-settings (only needed for the settings UI patch)
command -v cinnamon-settings && echo "✓ cinnamon-settings OK" || echo "✗ cinnamon-settings missing (daemon-only install will still work)"

# 5. sudo (only needed for the cinnamon settings patch)
sudo -v && echo "✓ sudo OK" || echo "✗ sudo missing"
```

If `upower` is missing:

```bash
# Debian/Ubuntu/Mint
sudo apt install upower

# Fedora
sudo dnf install upower

# Arch
sudo pacman -S upower
```

If `systemd` is missing, the daemon can be run manually with `python3 ups-shutdown.py`.

---

## Install

### Option A: Automated (recommended)

```bash
git clone https://github.com/YOUR_USER/power-management-better-battery.git
cd power-management-better-battery
chmod +x install.sh uninstall.sh
./install.sh
```

The installer will:

1. Create `~/.config/ups-shutdown/config.json` (if not present)
2. Back up cinnamon's `cs_power.py` (as `cs_power.py.bak-upsshutdown`)
3. Apply the gradient bar + config controls patch to `cs_power.py`
4. Install and enable the systemd user service
5. Start the daemon

### Option B: Manual

#### Step 1 — Config

```bash
mkdir -p ~/.config/ups-shutdown
cat > ~/.config/ups-shutdown/config.json << 'EOF'
{
  "enabled": true,
  "shutoff_minutes": 5,
  "ladder": ["hybrid-sleep", "hibernate", "poweroff"],
  "poll_seconds": 15,
  "dry_run": false
}
EOF
```

#### Step 2 — Daemon

```bash
# Copy the daemon to a permanent location
sudo cp ups-shutdown.py /opt/ups-shutdown/  # or wherever you prefer
# Or just run it from the cloned repo:
# python3 /path/to/power-management-better-battery/ups-shutdown.py
```

#### Step 3 — Systemd user service

```bash
mkdir -p ~/.config/systemd/user
cp systemd/ups-shutdown.service ~/.config/systemd/user/
# Edit the service file if your paths differ:
#   nano ~/.config/systemd/user/ups-shutdown.service
systemctl --user daemon-reload
systemctl --user enable ups-shutdown.service
systemctl --user start ups-shutdown.service
```

#### Step 4 — Cinnamon settings patch (optional, cinnamon only)

```bash
# Back up the original
sudo cp /usr/share/cinnamon/cinnamon-settings/modules/cs_power.py \
        /usr/share/cinnamon/cinnamon-settings/modules/cs_power.py.bak-upsshutdown

# Apply the patch
sudo python3 patch_cs_power.py
```

The patch injects:
- A smooth green→red gradient bar replacing the discrete level bar
- A "UPS Backup Power" section with threshold, state, and enable controls
- These write to `~/.config/ups-shutdown/config.json`

> **Note:** Cinnamon updates will overwrite the patch. Re-run
> `patch_cs_power.py` after any cinnamon update. The backup file
> (`cs_power.py.bak-upsshutdown`) is your safety net.

---

## Verify

```bash
# Daemon is running?
systemctl --user status ups-shutdown

# UPS is detected?
upower -e | grep ups

# Config is correct?
cat ~/.config/ups-shutdown/config.json

# Status JSON is being written?
cat ~/.config/ups-shutdown/status.json

# Log is advancing?
tail -5 ~/.config/ups-shutdown/ups-shutdown.log

# Gradient bar + config controls visible?
# Open: cinnamon-settings → Power Management → (Battery page)
# Look for: "UPS Backup Power" section
```

---

## Configure

Edit `~/.config/ups-shutdown/config.json`:

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `enabled` | bool | `true` | Master on/off switch |
| `shutoff_minutes` | int | `5` | Trigger the ladder when time-to-empty drops to this value |
| `ladder` | list | `["hybrid-sleep", "hibernate", "poweroff"]` | Fallback order |
| `poll_seconds` | int | `15` | How often to check the UPS |
| `dry_run` | bool | `false` | Log what it *would* do without actually doing it |

### Dry-run testing

Set `"dry_run": true` to test the ladder without actually shutting down.
Check the log:

```bash
tail -f ~/.config/ups-shutdown/ups-shutdown.log
```

You should see `DRY RUN — would execute: systemctl start suspend-then-hibernate.target`.

---

## The ladder

When `TimeToEmpty ≤ shutoff_minutes` and the UPS is discharging:

1. **HybridSleep** — `systemctl start suspend-then-hibernate.target`
   - Checks: `/sys/power/disk` contains `platform` AND `/sys/power/state` contains `disk`
   - Preserves session state in RAM **and** on disk
2. **Hibernate** — `systemctl hibernate`
   - Checks: `/sys/power/state` contains `disk`
   - Preserves session state on disk only
3. **PowerOff** — `systemctl poweroff`
   - Always available
   - Loses RAM state

Each rung falls through to the next on failure.

---

## Troubleshooting

### "no UPS device found"

```bash
upower -e | grep ups
```

If nothing shows up, your UPS may not be recognized by UPower. Check:

```bash
lsusb | grep -i ups
ls /sys/class/power_supply/
```

If the UPS shows in `lsusb` but not in `upower -e`, you may need to
install `libupower-glib` or `upower` itself.

### Daemon keeps restarting

```bash
journalctl --user -u ups-shutdown -f
```

Check for Python tracebacks. Common causes:
- `busctl` not found → install `dbus`
- Permission denied on `/sys/power/*` → check the ladder availability checks

### Cinnamon settings page not showing the UPS

The UPS may be in the "Devices" section rather than "Batteries." This
happens when `ups_as_primary` is false (i.e., the UPS is charging, not
discharging). Unplug the AC and the UPS should promote itself to the
Batteries section.

### Gradient bar not visible

The gradient bar replaces the discrete `Gtk.LevelBar` in
`create_battery_row()`. If you don't see it:

1. Check that `patch_cs_power.py` was applied: `grep UpsGradientBar cs_power.py`
2. Clear the Python cache: `sudo rm -f /usr/share/cinnamon/cinnamon-settings/modules/__pycache__/cs_power*.pyc`
3. Restart cinnamon: `cinnamon --replace &`

### systemctl verbs not recognized

`hybrid-sleep` and `suspend-then-hibernate` are not systemctl verbs —
the daemon uses `systemctl start suspend-then-hibernate.target` instead.
If that target doesn't exist on your system:

```bash
systemctl list-unit-files --type=target | grep -iE "sleep|suspend|hibernate|hybrid"
```

You may need to install `systemd` fully or check your kernel's
`/sys/power/` configuration.

---

## Uninstall

```bash
./uninstall.sh
```

This will:
1. Stop and disable the systemd user service
2. Restore `cs_power.py` from the backup
3. Optionally remove `~/.config/ups-shutdown/` (you'll be prompted)

To remove just the daemon:

```bash
systemctl --user stop ups-shutdown
systemctl --user disable ups-shutdown
rm -f ~/.config/systemd/user/ups-shutdown.service
systemctl --user daemon-reload
```

To remove just the cinnamon patch:

```bash
sudo cp /usr/share/cinnamon/cinnamon-settings/modules/cs_power.py.bak-upsshutdown \
        /usr/share/cinnamon/cinnamon-settings/modules/cs_power.py
sudo rm -f /usr/share/cinnamon/cinnamon-settings/modules/__pycache__/cs_power*.pyc
```

---

## Supported distros

| Distro | Status |
|--------|--------|
| Linux Mint (Cinnamon) | ✅ Full integration |
| Ubuntu (Cinnamon) | ✅ Full integration |
| Fedora (Cinnamon) | ✅ Full integration |
| Arch (Cinnamon) | ✅ Full integration |
| Any other DE | ✅ Daemon-only (no settings UI) |

The daemon and systemd service work on any Linux system with `upower`
and `systemd`. The cinnamon settings patch is optional.