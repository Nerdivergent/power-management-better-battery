# Architecture

## Overview

Power Management Better Battery is a three-layer system:

1. **Telemetry layer** — UPower exposes UPS device properties via D-Bus
2. **Policy layer** — the daemon reads telemetry, applies the config, and
   triggers the shutdown ladder
3. **UI layer** — the Cinnamon settings patch provides the gradient bar
   and configuration controls

## Components

### `ups-shutdown.py` (daemon)

The core enforcement engine. Runs as a systemd user service.

**Flow:**

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  load_config │ ──► │  find_ups_   │ ──► │  get_device  │
│  (JSON)      │     │  path()      │     │  _prop()    │
└──────────────┘     └──────────────┘     └──────┬───────┘
       ▲                                         │
       │              ┌──────────────┐            │
       └───────────── │  execute_     │ ◄──────────┘
                     │  ladder()     │
                     └──────────────┘
```

**Key functions:**

- `find_ups_path()` — discovers the UPS device via `upower -e`
- `get_device_prop()` — reads a UPower Device property via `busctl`
- `execute_ladder()` — walks the HybridSleep → Hibernate → PowerOff
  ladder, checking availability at each rung
- `load_config()` / `save_config()` — atomic JSON read/write
- `write_status()` — writes `status.json` for external consumers

**Trigger condition:**

```python
should_trigger = (
    state in {DISCHARGING, LOW, EMPTY}
    and not online
    and time_to_empty > 0
    and time_to_empty <= shutoff_minutes * 60
)
```

### `patch_cs_power.py` (Cinnamon settings patcher)

Injects code into cinnamon's `cs_power.py`. Three patches:

1. **Gradient bar class** — `UpsGradientBar` (Gtk.DrawingArea) with
   4-stop color interpolation (green → yellow → orange → red)
2. **Level bar replacement** — replaces the discrete `Gtk.LevelBar` in
   `create_battery_row()` with the gradient bar
3. **Config section** — adds "UPS Backup Power" section to
   `build_battery_page()` with threshold spinbutton, state combobox,
   enable switch, and info label

### `systemd/ups-shutdown.service`

Systemd user service unit. Auto-restarts on failure. Runs as the
desktop user (no root needed — `systemctl` verbs use logind/polkit).

### `config.json`

Shared configuration between the Cinnamon settings UI and the daemon.
Both read/write the same file. Atomic writes (write to `.tmp`, then
`rename`).

## Data flow

```
UPS hardware ──► UPower ──► busctl ──► ups-shutdown.py
                                            │
                                            ▼
                                      status.json ──► (external consumers)
                                            │
                                            ▼
                                      ladder trigger ──► systemctl
```

```
Cinnamon settings UI ──► config.json ──► ups-shutdown.py (daemon)
```

## Availability checks

The ladder rungs check kernel sysfs:

- **HybridSleep:** `/sys/power/disk` contains `platform` AND
  `/sys/power/state` contains `disk`
- **Hibernate:** `/sys/power/state` contains `disk`
- **PowerOff:** always available

## Dependencies

- **Runtime:** Python 3, upower, busctl (dbus), systemctl (systemd)
- **Cinnamon patch:** GTK 3, PyGObject (gi), cairo
- **No pip dependencies.** No build step. No virtualenv required.