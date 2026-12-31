#!/usr/bin/env python3
"""
ups-shutdown — UPS power-policy enforcement daemon.

Watches the Liebert/Vertiv PowerSure PST via UPower and, when the
remaining runtime falls to the Captain's configured threshold, executes
the shutdown ladder:

    HybridSleep  ->  Hibernate  ->  PowerOff

"If HybridSleep isn't available, Hibernate will be used.
 If Hibernate isn't available, PowerOff will be used."

This preserves session state as long as possible — even if the UPS
dies at 2 minutes remaining or the power cuts entirely.

Config: ~/.config/ups-shutdown/config.json
Status: ~/.config/ups-shutdown/status.json
Log:    ~/.config/ups-shutdown/ups-shutdown.log
"""

import json
import os
import subprocess
import sys
import time
import signal
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
CONFIG_DIR = HOME / ".config" / "ups-shutdown"
CONFIG_PATH = CONFIG_DIR / "config.json"
STATUS_PATH = CONFIG_DIR / "status.json"
LOG_PATH = CONFIG_DIR / "ups-shutdown.log"

# UPower DeviceState enum values
S_UNKNOWN = 0
S_CHARGING = 1
S_DISCHARGING = 2
S_FULLY_CHARGED = 3
S_LOW = 4
S_EMPTY = 6

# Shutdown ladder rungs, in priority order
LADDER_RUNGS = {
    "hybrid-sleep": {
        "cmd": ["systemctl", "start", "suspend-then-hibernate.target"],
        "target": "suspend-then-hibernate.target",
        "available_check": lambda: (
            _read_sys("/sys/power/disk") and "platform" in _read_sys("/sys/power/disk")
            and _read_sys("/sys/power/state") and "disk" in _read_sys("/sys/power/state")
        ),
    },
    "hibernate": {
        "cmd": ["systemctl", "hibernate"],
        "target": "hibernate.target",
        "available_check": lambda: (
            _read_sys("/sys/power/state") and "disk" in _read_sys("/sys/power/state")
        ),
    },
    "poweroff": {
        "cmd": ["systemctl", "poweroff"],
        "target": None,
        "available_check": lambda: True,
    },
}

DEFAULT_CONFIG = {
    "enabled": True,
    "shutoff_minutes": 5,
    "ladder": ["hybrid-sleep", "hibernate", "poweroff"],
    "poll_seconds": 15,
    "dry_run": False,
}


def _read_sys(path):
    """Read a sysfs file, return None on error."""
    try:
        return Path(path).read_text().strip()
    except Exception:
        return None


def log(msg):
    """Append a timestamped line to the log."""
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def load_config():
    """Load config, creating defaults if missing."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(json.dumps(DEFAULT_CONFIG, indent=2) + "\n")
        return dict(DEFAULT_CONFIG)
    try:
        user_cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        log("config parse error — using defaults")
        return dict(DEFAULT_CONFIG)
    merged = dict(DEFAULT_CONFIG)
    merged.update(user_cfg)
    return merged


def save_config(cfg):
    """Write config atomically."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2) + "\n")
    tmp.replace(CONFIG_PATH)


def write_status(status):
    """Write status JSON for other components to read."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATUS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(status, indent=2) + "\n")
    tmp.replace(STATUS_PATH)


def run(cmd, timeout=10):
    """Run a command, return (returncode, stdout_stripped)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "").strip()
    except Exception as e:
        return -1, str(e)


def find_ups_path():
    """Find the UPS device path via upower -e."""
    rc, out = run(["upower", "-e"])
    if rc != 0:
        return None
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        if "/ups_" in line or "/ups/" in line:
            return line
    # Fallback: check busctl for UPS type devices
    rc2, out2 = run(["busctl", "tree", "org.freedesktop.UPower"])
    if rc2 == 0:
        for line in out2.splitlines():
            if "ups" in line.lower():
                parts = line.split()
                if len(parts) >= 2:
                    return parts[1]
    return None


def get_device_prop(path, prop):
    """Get a UPower Device property via busctl."""
    rc, out = run([
        "busctl", "get-property", "org.freedesktop.UPower", path,
        "org.freedesktop.UPower.Device", prop,
    ])
    if rc != 0 or not out:
        return None
    parts = out.split(None, 1)
    if len(parts) < 2:
        return None
    return parts[1].strip().strip('"')


def parse_num(v, default=0.0):
    try:
        return float(v)
    except Exception:
        return default


def execute_ladder(cfg):
    """
    Walk the Captain's shutdown ladder:
      HybridSleep -> Hibernate -> PowerOff
    Try each rung; fall through on failure.
    """
    ladder = cfg.get("ladder", DEFAULT_CONFIG["ladder"])

    for rung in ladder:
        rung = str(rung).lower()
        if rung not in LADDER_RUNGS:
            log("unknown ladder rung: %s" % rung)
            continue

        rung_info = LADDER_RUNGS[rung]

        if not rung_info["available_check"]():
            log("ladder rung '%s' unavailable — falling through" % rung)
            continue

        log("ladder rung: %s  cmd=%s" % (rung, " ".join(rung_info["cmd"])))

        if cfg.get("dry_run"):
            log("DRY RUN — would execute: %s" % " ".join(rung_info["cmd"]))
            return True

        rc, out = run(rung_info["cmd"], timeout=15)
        if rc == 0:
            log("executed: %s" % rung)
            return True

        log("rung '%s' failed (rc=%d): %s — falling through" % (rung, rc, out))

    log("ladder exhausted without executing")
    return False


def main():
    log("daemon started  pid=%d" % os.getpid())

    def _sigterm(sig, frame):
        log("daemon received SIGTERM")
        sys.exit(0)
    signal.signal(signal.SIGTERM, _sigterm)
    signal.signal(signal.SIGINT, _sigterm)

    last_trigger = 0
    ups_path = None

    while True:
        cfg = load_config()

        if not cfg.get("enabled", True):
            write_status({"state": "disabled", "time": time.time()})
            time.sleep(cfg.get("poll_seconds", 15))
            continue

        if ups_path is None:
            ups_path = find_ups_path()
            if ups_path:
                log("found UPS device: %s" % ups_path)
            else:
                log("no UPS device found — retrying in %ds" % cfg.get("poll_seconds", 15))
                time.sleep(cfg.get("poll_seconds", 15))
                continue

        state_raw = get_device_prop(ups_path, "State")
        pct_raw = get_device_prop(ups_path, "Percentage")
        tte_raw = get_device_prop(ups_path, "TimeToEmpty")
        warn_raw = get_device_prop(ups_path, "WarningLevel")
        online_raw = get_device_prop(ups_path, "Online")

        if state_raw is None:
            log("UPS device lost — re-discovering")
            ups_path = None
            time.sleep(cfg.get("poll_seconds", 15))
            continue

        try:
            st = int(state_raw)
            pctv = parse_num(pct_raw)
            ttev = parse_num(tte_raw)
            warnv = int(warn_raw) if warn_raw else 0
            onlinev = (online_raw == "true")
        except Exception:
            time.sleep(cfg.get("poll_seconds", 15))
            continue

        state_names = {
            S_UNKNOWN: "unknown",
            S_CHARGING: "charging",
            S_DISCHARGING: "discharging",
            S_FULLY_CHARGED: "fully charged",
            S_LOW: "low",
            S_EMPTY: "empty",
        }
        warn_names = {0: "none", 1: "low", 2: "critical", 3: "system failure", 4: "communication failure"}
        write_status({
            "state": state_names.get(st, "unknown"),
            "state_code": st,
            "percentage": pctv,
            "time_to_empty_seconds": ttev,
            "warning_level": warnv,
            "warning_name": warn_names.get(warnv, "unknown"),
            "online": onlinev,
            "last_trigger": last_trigger,
            "checked_at": time.time(),
        })

        threshold_s = cfg.get("shutoff_minutes", 5) * 60
        discharging_states = {S_DISCHARGING, S_LOW, S_EMPTY}

        should_trigger = (
            st in discharging_states
            and not onlinev
            and ttev > 0
            and ttev <= threshold_s
        )

        if should_trigger:
            now = time.time()
            if now - last_trigger > 300:
                last_trigger = now
                log(
                    "TRIGGER: state=%s pct=%.0f%% tte=%ds threshold=%ds "
                    "warn=%s online=%s"
                    % (state_names.get(st, "?"), pctv, ttev, threshold_s, warnv, onlinev)
                )
                execute_ladder(cfg)
            time.sleep(cfg.get("poll_seconds", 15))
            continue

        time.sleep(cfg.get("poll_seconds", 15))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("daemon stopped (interrupt)")
    except Exception as e:
        log("fatal: %s" % e)
        raise