#!/usr/bin/env python3
"""Density ratios behind the native-deck findings (decision record 0013).

Merged (drawn + dummy) layer coverage over the bounding box of the whole layout
for rules DCF.1b, PL.8, M1.4, M2.4 and M3.4. These are NOT deck results in
general: `rule_decks/density.rb` (PDK f6eeac7d, gf180mcuA) does not merge
overlapping dummy shapes, so on a filled layout it can log a higher ratio. They
match the deck on the committed layout/buck.gds, and only for that input does
this script compare them with the committed report (exit 1 on disagreement).
For any other input, take deck values from a native deck run. It also prints the same ratios over the bounding box without the two marker
layers 998/0 and 999/0, for context only: no rule is defined over that box.

    uv run --no-project --with klayout==0.30.12 python layout/drc/density.py
"""
import hashlib
import os
import sys

import klayout.db as db

GDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "buck.gds")
# layout/buck.gds the committed native-deck report was run on
REPORT_SHA256 = "a0539752adca050bb285844fb83255aa10413a316516bcc26968ba4d79d21542"
MARKERS = {(998, 0), (999, 0)}
# rule: (GDS layers summed by the deck, minimum in percent)
RULES = {
    "DCF.1b": ([(22, 0), (22, 4)], 25.0),
    "PL.8": ([(30, 0), (30, 4)], 14.0),
    "M1.4": ([(34, 0), (34, 4)], 30.0),
    "M2.4": ([(36, 0), (36, 4)], 30.0),
    "M3.4": ([(42, 0), (42, 4)], 30.0),
}


def main(path):
    with open(path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    print("input sha256:", sha)
    ly = db.Layout()
    ly.read(path)
    top = ly.top_cell()
    um2 = ly.dbu * ly.dbu

    def region(*layers):
        r = db.Region()
        for layer in layers:
            i = ly.find_layer(*layer)
            if i is not None:
                r += db.Region(top.begin_shapes_rec(i))
        return r.merged()

    full = top.bbox()
    drawn = db.Box()
    for i in ly.layer_indexes():
        info = ly.get_info(i)
        if (info.layer, info.datatype) not in MARKERS:
            drawn += top.bbox(i)
    boxes = {"deck box": full, "no-marker box": drawn}
    for name, box in boxes.items():
        print("%s: %s um, area %.1f um2" % (name, box.to_dtype(ly.dbu), box.area() * um2))

    print("%-7s %12s %5s %9s %14s %13s" % ("rule", "area um2", "min%", "merged %", "shortfall um2", "no-marker %"))
    at_or_above = []
    for rule, (layers, minimum) in RULES.items():
        area = region(*layers).area() * um2
        ratio = 100 * area / (full.area() * um2)
        short = minimum / 100 * full.area() * um2 - area
        print("%-7s %12.1f %5.0f %9.3f %14.1f %13.3f"
              % (rule, area, minimum, ratio, short, 100 * area / (drawn.area() * um2)))
        if ratio >= minimum:
            at_or_above.append(rule)

    # 42/3 marks Metal3 slots; the deck does not subtract it.
    net = (region((42, 0), (42, 4)) - region((42, 3))).area() * um2
    print("M3.4 net of 42/3 slot marks: %.1f um2, %.3f %% of the deck box"
          % (net, 100 * net / (full.area() * um2)))
    if sha != REPORT_SHA256:
        print("not the GDS of the committed report: merged coverage only, not deck results")
    elif at_or_above:
        sys.exit("DISCREPANCY: at or above threshold, unlike the report: %s" % ", ".join(at_or_above))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else GDS)
