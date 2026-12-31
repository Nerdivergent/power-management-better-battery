#!/usr/bin/env python3
"""
patch_cs_power.py — Injects UPS gradient bar + config controls into cinnamon settings.

Adds to the "Batteries" section:
  1. A smooth green→red gradient bar for the UPS percentage
  2. A "UPS Backup Power" section with:
     - Shutdown threshold spinbutton (minutes)
     - Shutdown state combobox (HybridSleep / Hibernate / PowerOff)
     - Enable/disable switch

These write to ~/.config/ups-shutdown/config.json, which the daemon reads.
"""

import re
import sys
import json
import os
from pathlib import Path

CS_POWER = Path(os.environ.get("CINNAMON_CS", "/usr/share/cinnamon/cinnamon-settings/modules/cs_power.py"))
CONFIG_DIR = Path(os.path.expanduser("~/.config/ups-shutdown"))
CONFIG_PATH = CONFIG_DIR / "config.json"

DEFAULT_CONFIG = {
    "enabled": True,
    "shutoff_minutes": 5,
    "ladder": ["hybrid-sleep", "hibernate", "poweroff"],
    "poll_seconds": 15,
    "dry_run": False,
}

LADDER_OPTIONS = [
    ("hybrid-sleep", "HybridSleep (Suspend + Hibernate)"),
    ("hibernate", "Hibernate (Save state to disk)"),
    ("poweroff", "PowerOff (Lose RAM state)"),
]

def load_config():
    """Load or create the ups-shutdown config."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(json.dumps(DEFAULT_CONFIG, indent=2) + "\n")
        return dict(DEFAULT_CONFIG)
    with open(CONFIG_PATH) as f:
        cfg = json.load(f)
    merged = dict(DEFAULT_CONFIG)
    merged.update(cfg)
    return merged


def patch_source():
    """Apply the patch to cs_power.py."""
    src = CS_POWER.read_text(encoding="utf-8")

    # 1. Add UpsGradientBar class after imports
    GRADIENT_CLASS = '''
# ─────────────────────────────────────────────────────────────────────────────
# UpsGradientBar — custom gradient widget for UPS battery level
# ─────────────────────────────────────────────────────────────────────────────

import cairo

class UpsGradientBar(Gtk.DrawingArea):
    """Smooth green→red gradient bar showing UPS charge level."""

    _STOPS = [
        (100, (0.13, 0.77, 0.37)),   # green
        (60,  (0.92, 0.70, 0.03)),   # yellow
        (30,  (0.98, 0.45, 0.09)),   # orange
        (0,   (0.94, 0.27, 0.27)),   # red
    ]

    def __init__(self, percentage=100, height=14, **kwargs):
        super().__init__(**kwargs)
        self._pct = max(0.0, min(100.0, float(percentage)))
        self._height = height
        self.set_size_request(-1, height)
        self.connect("draw", self._on_draw)

    def set_percentage(self, percentage):
        self._pct = max(0.0, min(100.0, float(percentage)))
        self.queue_draw()

    def get_percentage(self):
        return self._pct

    def _color_for(self, pct):
        """Interpolate color at given percentage."""
        stops = self._STOPS
        for i in range(len(stops) - 1):
            hi, c_hi = stops[i]
            lo, c_lo = stops[i + 1]
            if pct >= lo:
                t = (hi - pct) / (hi - lo) if hi != lo else 0.0
                t = max(0.0, min(1.0, t))
                return tuple(
                    c_hi[k] + (c_lo[k] - c_hi[k]) * t for k in range(3)
                )
        return stops[-1][1]

    def _on_draw(self, widget, cr):
        alloc = widget.get_allocation()
        w = alloc.width
        h = alloc.height

        # Background track
        cr.set_source_rgba(0.15, 0.15, 0.15, 1.0)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        # Gradient fill
        pct = self._pct
        fill_w = w * pct / 100.0
        if fill_w > 0:
            grad = cairo.LinearGradient(0, 0, w, 0)
            # Map stops across full width
            for pos, color in self._STOPS:
                x = w * pos / 100.0
                grad.add_color_stop_rgb(x / w, *color)
            cr.set_source(grad)
            cr.rectangle(0, 0, fill_w, h)
            cr.fill()

        # Border
        cr.set_source_rgba(0.3, 0.3, 0.3, 1.0)
        cr.rectangle(0, 0, w, h)
        cr.stroke()

'''

    # Insert after the import block
    import_marker = "from xapp.GSettingsWidgets import *"
    if import_marker in src:
        src = src.replace(
            import_marker,
            import_marker + "\n" + GRADIENT_CLASS
        )

    # 2. Replace the DISCRETE LevelBar with UpsGradientBar in create_battery_row
    OLD_LEVELBAR = '''            level_bar = Gtk.LevelBar()
            level_bar.set_mode(Gtk.LevelBarMode.DISCRETE)
            level_bar.set_min_value(0)
            level_bar.set_max_value(10)
            level_bar.add_offset_value("high", 5)
            level_bar.add_offset_value("low", 2)
            level_box.set_valign(Gtk.Align.CENTER)
            level_bar.set_value(round(percentage / 10))
            level_box.pack_start(level_bar, True, True, 0)'''

    NEW_LEVELBAR = '''            level_bar = UpsGradientBar(percentage=percentage)
            level_box.set_valign(Gtk.Align.CENTER)
            level_box.pack_start(level_bar, True, True, 0)'''

    if OLD_LEVELBAR in src:
        src = src.replace(OLD_LEVELBAR, NEW_LEVELBAR)

    # 3. Add UPS config section to build_battery_page
    # We'll inject after the entire "Low battery notifications" if-block
    UPS_CONFIG_SECTION = '''
        # ─────────────────────────────────────────────────────────────────────
        # UPS Backup Power — shutdown threshold and state configuration
        # ─────────────────────────────────────────────────────────────────────

        import json
        from pathlib import Path as _Path

        CONFIG_DIR = _Path(os.path.expanduser("~/.config/ups-shutdown"))
        CONFIG_PATH = CONFIG_DIR / "config.json"
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)

        if not CONFIG_PATH.exists():
            DEFAULT_CFG = {
                "enabled": True,
                "shutoff_minutes": 5,
                "ladder": ["hybrid-sleep", "hibernate", "poweroff"],
                "poll_seconds": 15,
                "dry_run": False,
            }
            CONFIG_PATH.write_text(json.dumps(DEFAULT_CFG, indent=2) + "\\n")
        else:
            with open(CONFIG_PATH) as f:
                _cfg = json.load(f)
            _default = {
                "enabled": True,
                "shutoff_minutes": 5,
                "ladder": ["hybrid-sleep", "hibernate", "poweroff"],
                "poll_seconds": 15,
                "dry_run": False,
            }
            _default.update(_cfg)
            _cfg = _default

        ups_section = self.battery_page.add_section(_("UPS Backup Power"))

        # Threshold spinbutton
        threshold_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        threshold_label = Gtk.Label()
        threshold_label.set_text(_("Shut off when "))
        threshold_spin = Gtk.SpinButton()
        threshold_spin.set_range(1, 120)
        threshold_spin.set_value(_cfg.get("shutoff_minutes", 5))
        threshold_spin.set_digits(0)
        threshold_spin.set_increments(1, 10)
        threshold_spin.set_size_request(60, -1)
        threshold_suffix = Gtk.Label()
        threshold_suffix.set_text(_(" minutes remaining"))

        def on_threshold_changed(spin):
            _cfg["shutoff_minutes"] = spin.get_value()
            CONFIG_PATH.write_text(json.dumps(_cfg, indent=2) + "\\n")

        threshold_spin.connect("value-changed", on_threshold_changed)

        threshold_row.pack_start(threshold_label, False, False, 0)
        threshold_row.pack_start(threshold_spin, False, False, 0)
        threshold_row.pack_start(threshold_suffix, False, False, 0)
        ups_section.add_row(threshold_row)

        # State combobox
        state_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        state_label = Gtk.Label()
        state_label.set_text(_("Shutdown state: "))

        state_store = Gtk.ListStore(str, str)
        for value, label in [
            ("hybrid-sleep", _("HybridSleep (Suspend + Hibernate)")),
            ("hibernate", _("Hibernate (Save state to disk)")),
            ("poweroff", _("PowerOff (Lose RAM state)")),
        ]:
            state_store.append([value, label])

        state_combo = Gtk.ComboBox.new_with_model(state_store)
        renderer = Gtk.CellRendererText()
        state_combo.pack_start(renderer, True)
        state_combo.add_attribute(renderer, "text", 1)

        current_state = _cfg.get("ladder", ["hybrid-sleep", "hibernate", "poweroff"])[0]
        for i, row in enumerate(state_store):
            if row[0] == current_state:
                state_combo.set_active(i)
                break

        def on_state_changed(combo):
            iter_ = combo.get_active_iter()
            if iter_:
                _cfg["ladder"] = [state_store[iter_][0], "hibernate", "poweroff"]
                CONFIG_PATH.write_text(json.dumps(_cfg, indent=2) + "\\n")

        state_combo.connect("changed", on_state_changed)

        state_row.pack_start(state_label, False, False, 0)
        state_row.pack_start(state_combo, True, True, 0)
        ups_section.add_row(state_row)

        # Enable/disable switch
        enable_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        enable_label = Gtk.Label()
        enable_label.set_text(_("Enable UPS shutdown policy"))

        enable_switch = Gtk.Switch()
        enable_switch.set_active(_cfg.get("enabled", True))

        def on_enable_switched(switch):
            _cfg["enabled"] = switch.get_active()
            CONFIG_PATH.write_text(json.dumps(_cfg, indent=2) + "\\n")

        enable_switch.connect("state-set", on_enable_switched)

        enable_row.pack_start(enable_label, False, False, 0)
        enable_row.pack_start(enable_switch, False, False, 0)
        ups_section.add_row(enable_row)

        # Info label
        info_label = Gtk.Label()
        info_label.set_markup(
            '<small><i>%s</i></small>' % _(
                "When the UPS reaches the threshold, it will try HybridSleep, "
                "then Hibernate, then PowerOff — preserving your session state "
                "as long as possible."
            )
        )
        info_label.get_style_context().add_class("dim-label")
        info_label.set_halign(Gtk.Align.START)
        ups_section.add_row(info_label)

'''

    # Inject after the entire "Low battery notifications" if-block
    notify_block = '''        if have_keyboard or have_mouse or have_other:
            notification_settings = self.battery_page.add_section(_("Low battery notifications"))
            if have_keyboard or have_other:
                notification_settings.add_row(GSettingsSwitch(_("For wireless keyboard"), CSD_SCHEMA, "power-notifications-for-keyboard"))
            if have_mouse or have_other:
                notification_settings.add_row(GSettingsSwitch(_("For wireless mouse"), CSD_SCHEMA, "power-notifications-for-mouse"))
            if have_other:
                notification_settings.add_row(GSettingsSwitch(_("For other connected devices"), CSD_SCHEMA, "power-notifications-for-other-devices"))'''
    if notify_block in src:
        src = src.replace(
            notify_block,
            notify_block + "\n" + UPS_CONFIG_SECTION
        )

    # 4. Ensure os import is present (it's used in the config section)
    if "import os" not in src:
        src = src.replace(
            "import gi",
            "import gi\nimport os"
        )

    CS_POWER.write_text(src, encoding="utf-8")
    print("Patched %s" % CS_POWER)


if __name__ == "__main__":
    patch_source()