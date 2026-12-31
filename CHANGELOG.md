# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/).

## [1.0.0] — 2026-12-31

### Added
- `ups-shutdown.py` — UPS power-policy enforcement daemon. Polls UPower
  for the UPS device, monitors `TimeToEmpty`, and triggers the
  **HybridSleep → Hibernate → PowerOff** ladder when the threshold is
  reached. Writes `status.json` every poll.
- `patch_cs_power.py` — Cinnamon settings integration. Injects a smooth
  green→red gradient bar and a "UPS Backup Power" configuration section
  into cinnamon-settings → Power Management. Writes to
  `~/.config/ups-shutdown/config.json`.
- `install.sh` — Automated installer (config, backup, patch, systemd
  service, daemon start).
- `uninstall.sh` — Reverses the install (restores cs_power.py from
  backup, stops/removes systemd service, optional config removal).
- `systemd/ups-shutdown.service` — Systemd user service unit.
- `config.json` — Default configuration.
- `tests/test_gradient.py` — Gradient color interpolation test.
- `INSTALL.md` — Portable, self-contained install guide for other Linux
  boxes.
- `docs/architecture.md` — System architecture diagram.
- `.github/` — Issue templates (bug report, feature request) and PR
  template.

### Technical details
- **Ladder:** `systemctl start suspend-then-hibernate.target` (HybridSleep)
  → `systemctl hibernate` (Hibernate) → `systemctl poweroff` (PowerOff).
  Availability checked via `/sys/power/disk` and `/sys/power/state`.
- **Telemetry:** UPower D-Bus via `busctl`. Device discovered via
  `upower -e`. Properties: State, Percentage, TimeToEmpty, WarningLevel,
  Online.
- **Gradient bar:** Custom `UpsGradientBar` widget (Gtk.DrawingArea) with
  4-stop color interpolation: green (100%) → yellow (60%) → orange (30%)
  → red (0%).
- **Config:** `~/.config/ups-shutdown/config.json` with keys: `enabled`,
  `shutoff_minutes`, `ladder`, `poll_seconds`, `dry_run`.
- **Dry-run mode:** `dry_run: true` logs what the ladder would execute
  without actually doing it.
- **Cinnamon patch backup:** `cs_power.py.bak-upsshutdown`. Re-apply
  after cinnamon updates.

[1.0.0]: https://github.com/YOUR_USER/power-management-better-battery/releases/tag/v1.0.0