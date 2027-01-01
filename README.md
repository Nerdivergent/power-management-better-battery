# Power Management Better Battery

> A Linux UPS power-policy daemon that watches your battery backup and
> automatically puts the machine into a state-preserving sleep or shutdown
> before the UPS runs out — with a smooth green→red gradient bar and
> configuration controls baked into the desktop's native Power Management
> settings.

![Cinnamon Power Management with UPS gradient bar and shutdown policy controls](docs/screenshots/cinnamon-power-management-ups.png)

---

## What it does

1. **Daemon** (`ups-shutdown.py`) — polls UPower for your UPS every 15 seconds,
   watches `TimeToEmpty`, and when the remaining runtime drops below your
   threshold, executes the **HybridSleep → Hibernate → PowerOff** ladder.

2. **Cinnamon settings integration** — injects a **"UPS Backup Power"** section
   into cinnamon-settings → Power Management with:
   - A smooth **green→red gradient bar** showing charge level
   - **Shut off when ___ minutes remaining** spinbutton
   - **Shutdown state** combobox (HybridSleep / Hibernate / PowerOff)
   - **Enable/disable** switch

3. **Systemd user service** — keeps the daemon running and auto-restarting.

---

## The ladder

When the UPS reports `TimeToEmpty ≤ shutoff_minutes` **and** it is
discharging (not on AC), the daemon walks the ladder:

| Rung | Command | Availability check |
|------|---------|-------------------|
| **HybridSleep** | `systemctl start suspend-then-hibernate.target` | `/sys/power/disk` contains `platform` AND `/sys/power/state` contains `disk` |
| **Hibernate** | `systemctl hibernate` | `/sys/power/state` contains `disk` |
| **PowerOff** | `systemctl poweroff` | Always available |

Each rung falls through to the next on failure. HybridSleep preserves your
session state in RAM **and** on disk. Hibernate preserves it on disk only.
PowerOff loses RAM state.

> *"Even if the battery system stops at 2 min (if power is restored) remaining or loses all power, then my
> state will be safe."* — the whole point.

---

## Quick start

```bash
git clone https://github.com/YOUR_USER/power-management-better-battery.git
cd power-management-better-battery
chmod +x install.sh uninstall.sh
./install.sh
```

For detailed, distro-specific instructions see **[INSTALL.md](INSTALL.md)**.

---

## Configuration

Edit `~/.config/ups-shutdown/config.json`:

```json
{
  "enabled": true,
  "shutoff_minutes": 5,
  "ladder": ["hybrid-sleep", "hibernate", "poweroff"],
  "poll_seconds": 15,
  "dry_run": false
}
```

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `enabled` | bool | `true` | Master on/off switch |
| `shutoff_minutes` | int | `5` | Trigger the ladder when time-to-empty drops to this value |
| `ladder` | list | `["hybrid-sleep", "hibernate", "poweroff"]` | Fallback order |
| `poll_seconds` | int | `15` | How often to check the UPS |
| `dry_run` | bool | `false` | Log what it *would* do without actually doing it |

---

## Supported hardware

Tested with **Liebert/Vertiv PowerSure PST** (`10af:0002`) via UPower.
The daemon works with any UPS that UPower can detect (`upower -e` lists a
`/org/freedesktop/UPower/devices/ups_*` device). NUT is **not** required.

---

## Supported desktop environments

- **Cinnamon** — full integration (gradient bar + config controls in
  cinnamon-settings → Power Management)
- **Any DE** — the daemon and systemd service work everywhere; the cinnamon
  settings patch is optional

---

## Service management

```bash
systemctl --user status ups-shutdown
systemctl --user restart ups-shutdown
systemctl --user stop ups-shutdown
systemctl --user disable ups-shutdown
```

## Status & logs

```bash
cat ~/.config/ups-shutdown/status.json    # live telemetry snapshot
cat ~/.config/ups-shutdown/ups-shutdown.log  # daemon log
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  Cinnamon Settings → Power Management                       │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  UPS Backup Power                                   │   │
│  │  [====green→red gradient bar====]  97%              │   │
│  │  Shut off when [5] minutes remaining                │   │
│  │  Shutdown state: [HybridSleep ▾]                    │   │
│  │  [x] Enable UPS shutdown policy                     │   │
│  └──────────────────────────────────────────────────────┘   │
│                    writes config.json                        │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  ~/.config/ups-shutdown/config.json                         │
│  { "enabled": true, "shutoff_minutes": 5,                   │
│    "ladder": ["hybrid-sleep","hibernate","poweroff"] }     │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  ups-shutdown.py (systemd user service)                     │
│  Polls UPower every 15s via busctl                          │
│  When TimeToEmpty ≤ threshold AND discharging:              │
│    HybridSleep → Hibernate → PowerOff                       │
│  Writes status.json every poll                              │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  UPower (org.freedesktop.UPower)                            │
│  Device: /org/freedesktop/UPower/devices/ups_hiddev2       │
│  Telemetry: State, Percentage, TimeToEmpty, WarningLevel,  │
│             Online, Vendor, Model, Serial                   │
└─────────────────────────────────────────────────────────────┘
```

---

## License

Apache License 2.0 — see [LICENSE](LICENSE).

---

## Contributing

1. Fork the repo
2. Create a feature branch (`git checkout -b feature/my-thing`)
3. Commit your changes (`git commit -m 'Add my thing'`)
4. Push to the branch (`git push origin feature/my-thing`)
5. Open a Pull Request

Please file issues using the templates in `.github/ISSUE_TEMPLATE/`.
