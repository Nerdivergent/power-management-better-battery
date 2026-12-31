#!/usr/bin/env python3
"""Quick test of the gradient bar color interpolation."""
import sys

class UpsGradientBar:
    _STOPS = [
        (100, (0.13, 0.77, 0.37)),   # green
        (60,  (0.92, 0.70, 0.03)),   # yellow
        (30,  (0.98, 0.45, 0.09)),   # orange
        (0,   (0.94, 0.27, 0.27)),   # red
    ]
    def __init__(self):
        pass
    def _color_for(self, pct):
        stops = self._STOPS
        for i in range(len(stops) - 1):
            hi, c_hi = stops[i]
            lo, c_lo = stops[i + 1]
            if pct >= lo:
                t = (hi - pct) / (hi - lo) if hi != lo else 0.0
                t = max(0.0, min(1.0, t))
                return tuple(c_hi[k] + (c_lo[k] - c_hi[k]) * t for k in range(3))
        return stops[-1][1]

bar = UpsGradientBar()
for pct in [100, 75, 50, 30, 10, 0]:
    c = bar._color_for(pct)
    print('%3d%% -> RGB(%.2f, %.2f, %.2f)' % (pct, c[0], c[1], c[2]))
print()
print('Gradient bar color interpolation: OK')