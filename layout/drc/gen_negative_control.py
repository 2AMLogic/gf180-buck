#!/usr/bin/env python3
"""Negative control for the PDK-native 30 kA DRC deck (T1 item 3, #23 / #404).

Builds a small GDS in which every shape is a planted violation of one
thick-top-metal rule, to show that the deck flags these planted geometries.
It does not show that a rule ran on, or holds for, layout/buck.gds: the
production run reported zero findings for the planted rule ids, with rule
execution unmeasured.  Each plant declares the rule id the deck is expected to
report; the um box it was drawn in is measured from
the shapes it draws.  layout/test_negative_control.py holds the committed
report (layout/drc/native-30k-negative-control.json) to that declaration.

Usage (from the repository root):

    python3 layout/drc/gen_negative_control.py [--out layout/drc/negative-control.gds]

PDK variant gf180mcuA (3LM, 30 kA top metal): Metal2 36/0, Via2 38/0,
Metal3 = MetalTop 42/0, slot mark Metal3_Slot 42/3.  Coordinates are um on
the 1 nm grid, as in layout/gen_layout.py.  Nothing here is a layout: it is
the deliberately broken stream the deck must flag, and layout/buck.gds does
not depend on it.

Rule ids and geometry follow the deck code at open_pdks f6eeac7d
(rule_decks/metaltop_30k.rb, mslot.rb, via.rb):
  MT30.8 only sees a top via over lower metal (top_metal.and(topmin1_metal)),
  so the lone via is drawn on a Metal2 patch; without it the rule cannot see
  the via at all (decision record 0001 section 5.2).
  V2.2b only looks at via arrays whose merged footprint is at least 1.86 um
  on its short side (4 x 4 at the 0.62 um legal pitch), so the plant is 6 x 6.
  MT30.3 and MT30.4 are coded as the MT30.2 check, so one pair of lines
  plants all three.
"""
import argparse
import hashlib
import json
import os
import sys

import klayout.db as db

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

LAYERS = {"METAL2": (36, 0), "VIA2": (38, 0), "METAL3": (42, 0)}

VIA = 0.26            # Via2 draw size (deck V2.1)
PITCH_OK = 0.62       # 0.36 um space: legal everywhere
PITCH_BAD = 0.52      # 0.26 um space: V2.2b minimum in 4x4-or-larger arrays is 0.36 um

# Rule ids planted but not flagged by the committed report: rule id -> why the
# geometry is a violation of the rule as coded, and what was ruled out.  Empty
# while every plant fires.  The test fails a plant that is neither flagged at
# its box nor listed here, and fails a listing whose rule does fire.
NOT_SHOWN_TO_RUN = {}

# Die-level rules the deck reports on any stream this sparse.  They are not
# planted and the test does not hold the report to them.
DENSITY_RULES = ["DCF.1b", "M1.4", "M2.4", "M3.4", "MT30.7", "PL.8"]

_DRAWN = []           # um boxes the plant being drawn has inserted so far


def _rect(top, L, layer, x0, y0, x1, y1):
    top.shapes(L[layer]).insert(db.DBox(x0, y0, x1, y1))
    _DRAWN.append((x0, y0, x1, y1))


def _via_array(top, L, x0, y0, nx, ny, pitch):
    for i in range(nx):
        for j in range(ny):
            _rect(top, L, "VIA2", x0 + i * pitch, y0 + j * pitch,
                  x0 + i * pitch + VIA, y0 + j * pitch + VIA)


# ----------------------------------------------------------------- plants
# Each draws one planted violation into the top cell.  Every Metal3 shape is
# more than 1.8 um from every other, so no plant fires MT30.2 on its neighbour.


def plant_min_width(top, L):
    """MT30.1a: a 1.0 um wide Metal3 line; the minimum thick MetalTop width is 1.8 um."""
    _rect(top, L, "METAL3", 10, 60, 11, 70)


def plant_long_line_width(top, L):
    """MT30.1b: a 2.0 um wide Metal3 line with 1100 um edges; past 1000 um the minimum is 2.2 um."""
    _rect(top, L, "METAL3", 0, 0, 1100, 2)


def plant_space(top, L):
    """MT30.2, MT30.3, MT30.4: two 5 um Metal3 lines 1.0 um apart; the minimum space is 1.8 um."""
    _rect(top, L, "METAL3", 100, 60, 105, 80)
    _rect(top, L, "METAL3", 106, 60, 111, 80)


def plant_via_enclosure(top, L):
    """MT30.5: a 2x2 Via2 array whose top edge sits 0.05 um from the end of a
    5 um Metal3 strip, the strip-end case #385 inset the cuts for; MetalTop
    must enclose the top via by 0.12 um.  Metal2 is under the cuts so V2.3b
    holds, and the array is a legal 2x2 for MT30.8."""
    _rect(top, L, "METAL3", 180, 60, 185, 70)
    _rect(top, L, "METAL2", 180.2, 60.2, 184.8, 70)
    _via_array(top, L, 181.93, 69.07, 2, 2, PITCH_OK)


def plant_via_end_of_line(top, L):
    """MT30.6: a Via2 0.15 um from the end of a 2.0 um wide Metal3 line; a
    MetalTop end of line under 2.5 um wide must enclose the top via by 0.25 um.
    At 2.0 um wide and 0.15 um enclosure the line holds MT30.1a and MT30.5.
    The via is a single top via over Metal2, so MT30.8 fires here as well."""
    _rect(top, L, "METAL3", 260, 60, 262, 70)
    _rect(top, L, "METAL2", 260.2, 60.2, 261.8, 70)
    _rect(top, L, "VIA2", 260.87, 69.59, 260.87 + VIA, 69.59 + VIA)


def plant_unslotted(top, L):
    """MSLOT3.1: a 40 x 40 um Metal3 plate with no Metal3_Slot mark; Metal3
    over 30 um wide must be slotted.  mslot.rb reports the Metal3 rules as
    MSLOT3.*, not MSLOT.*."""
    _rect(top, L, "METAL3", 340, 60, 380, 100)


def plant_via_array_space(top, L):
    """V2.2b: a 6x6 Via2 array at 0.52 um pitch (0.26 um space) on Metal2 and
    Metal3; the space in arrays of 4x4 or more is 0.36 um (the #385 pitch fix)."""
    _rect(top, L, "METAL3", 420, 60, 424, 64)
    _rect(top, L, "METAL2", 420.2, 60.2, 423.8, 63.8)
    _via_array(top, L, 420.57, 60.57, 6, 6, PITCH_BAD)


def plant_lone_via(top, L):
    """MT30.8: a single Via2 in the middle of a Metal2/Metal3 patch; at least a
    2x2 top-via array is required where a top via lands on Metal2."""
    _rect(top, L, "METAL3", 500, 60, 505, 70)
    _rect(top, L, "METAL2", 500.2, 60.2, 504.8, 69.8)
    _rect(top, L, "VIA2", 502.37, 64.87, 502.37 + VIA, 64.87 + VIA)


# name, expected rule ids, what is drawn
PLANTS = [
    ("top_metal_min_width", ["MT30.1a"], plant_min_width),
    ("top_metal_long_line_width", ["MT30.1b"], plant_long_line_width),
    ("top_metal_space", ["MT30.2", "MT30.3", "MT30.4"], plant_space),
    ("top_via_enclosure", ["MT30.5"], plant_via_enclosure),
    ("top_via_end_of_line", ["MT30.6", "MT30.8"], plant_via_end_of_line),
    ("unslotted_top_metal", ["MSLOT3.1"], plant_unslotted),
    ("top_via_array_space", ["V2.2b"], plant_via_array_space),
    ("lone_top_via", ["MT30.8"], plant_lone_via),
]


def build(ly=None):
    """Draw every plant into a new layout; return (layout, top cell, plants).

    plants is a list of dicts in PLANTS order: name, rules, box (um, the hull
    of the shapes the plant drew) and not_shown_to_run ({rule id: reason}).
    """
    ly = ly if ly is not None else db.Layout()
    ly.dbu = 0.001
    L = {k: ly.layer(*v) for k, v in LAYERS.items()}
    top = ly.create_cell("NEGATIVE_CONTROL")
    plants = []
    for name, rules, draw in PLANTS:
        del _DRAWN[:]
        draw(top, L)
        x0 = min(b[0] for b in _DRAWN)
        y0 = min(b[1] for b in _DRAWN)
        x1 = max(b[2] for b in _DRAWN)
        y1 = max(b[3] for b in _DRAWN)
        plants.append({"name": name, "rules": list(rules), "box": [x0, y0, x1, y1],
                       "not_shown_to_run": {r: NOT_SHOWN_TO_RUN[r] for r in rules if r in NOT_SHOWN_TO_RUN}})
    return ly, top, plants


def write_gds(ly, path):
    opts = db.SaveLayoutOptions()
    opts.format = "GDS2"
    opts.gds2_write_timestamps = False
    opts.gds2_write_cell_properties = False
    opts.gds2_write_file_properties = False
    opts.gds2_libname = "gf180_buck"
    ly.write(path, opts)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join(HERE, "negative-control.gds"))
    a = ap.parse_args()
    ly, _, plants = build()
    write_gds(ly, a.out)
    with open(a.out, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    print("wrote", os.path.relpath(a.out, ROOT), digest)
    print(json.dumps(plants, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
