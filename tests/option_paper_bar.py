# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The paper parts in the bar on a hidden desktop: the corner mark adds and takes a page, P and a press on a photo
call the mark, the line shows the count and the job and sends Make PDF, clear, Stop, and a lock shows nothing and
keeps nothing of the choice."""
import copy
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "bar"))
import quick  # noqa: E402

failed = []
work = quick.scratch()
try:
    desk = quick.start_desktop(work)
    try:
        quick.pictures_for(desk["run_dir"])
        top = quick.plugin(work)
        shutil.copytree(HERE.parent / "options" / "paper", top / "options" / "paper")

        def make_case(name, paper, steps, after=None):
            fx = quick.load_state("photos")
            fx["knobs"] = dict(fx["knobs"], part="panel", locked=False)
            st = copy.deepcopy(fx["state"])
            st["ready"] = [n for n in st["ready"] if n != "paper"] + ["paper"]
            st["paper"] = paper
            fx["state"] = st
            c = quick.prepare(work, desk, top, name, fx, steps=steps)
            if after is not None:
                st2 = copy.deepcopy(st)
                st2["paper"] = after
                c["states"] = dict(c.get("states", {}), after=json.dumps(quick.moved_to_now(st2)))
            return c

        cases = [
            make_case("paper-empty", {"pick": [], "step": None, "page": None, "of": None},
                      [("slots", "paper/Line paper/PhotoItem"), ("gone", "Make PDF"), ("gone", "0 pages"),
                       ("part", "paper/PhotoItem", "picking", "false"), ("press", "Add to a PDF"),
                       ("onphoto", 0), ("key", "P")]),
            make_case("paper-picked", {"pick": ["p1", "p2"], "step": None, "page": None, "of": None},
                      [("see", "2 pages"), ("see", "Make PDF"), ("part", "paper/Line", "shown", "true"),
                       ("part", "paper/PhotoItem", "picking", "true"),
                       ("press", "Make PDF"), ("press", "Take out of the PDF"), ("tap", 0),
                       ("onphoto", 0), ("key", "P"), ("press", "Clear the pages")]),
            make_case("paper-one", {"pick": ["p1"], "step": None, "page": None, "of": None},
                      [("see", "1 page"), ("onphoto", 0), ("key", "P")]),
            make_case("paper-getting", {"pick": [], "step": "getting", "page": 1, "of": 2},
                      [("see", "Getting page 1 of 2..."), ("gone", "Make PDF"),
                       ("part", "paper/PhotoItem", "shown", "false"), ("press", "Stop")]),
            make_case("paper-reading", {"pick": [], "step": "reading", "page": 2, "of": 2},
                      [("see", "Reading page 2 of 2..."), ("gone", "Make PDF"), ("press", "Stop")]),
            make_case("paper-lock", {"pick": ["p1", "p2"], "step": None, "page": None, "of": None},
                      [("see", "2 pages"), ("lock",), ("gone", "2 pages"), ("gone", "Make PDF"),
                       ("state", "after"), ("unlock",), ("gone", "2 pages"), ("gone", "Make PDF"),
                       ("part", "paper/PhotoItem", "picking", "false")],
                      after={"pick": [], "step": None, "page": None, "of": None}),
        ]
        rc, log, got = quick.run_cases(work, desk, cases)
        failed += quick.complaints(rc, log, cases)
        lines = lambda name, step: got.get(name, {}).get(step, [])

        def check(what, ok, note=""):
            if not ok:
                failed.append(what + ((" (" + str(note) + ")") if note != "" else ""))
        check("empty: no line, the mark is there and pressing it sends paper pick",
              "pocketside [paper] [pick] [p1]" in lines("paper-empty", 4), lines("paper-empty", 4))
        check("empty: P on a focused photo sends paper pick",
              "pocketside [paper] [pick] [p1]" in lines("paper-empty", 6), lines("paper-empty", 6))
        check("picked: Make PDF sends paper make",
              "pocketside [paper] [make]" in lines("paper-picked", 4), lines("paper-picked", 4))
        check("picked: a mark press sends paper pick p1",
              "pocketside [paper] [pick] [p1]" in lines("paper-picked", 5), lines("paper-picked", 5))
        check("picked: a press on a photo while choosing sends paper pick p1",
              "pocketside [paper] [pick] [p1]" in lines("paper-picked", 6), lines("paper-picked", 6))
        check("picked: P on a focused photo sends paper pick p1",
              "pocketside [paper] [pick] [p1]" in lines("paper-picked", 8), lines("paper-picked", 8))
        check("picked: the clear button sends paper clear",
              "pocketside [paper] [clear]" in lines("paper-picked", 9), lines("paper-picked", 9))
        check("one page: P on a photo sends paper pick p1",
              "pocketside [paper] [pick] [p1]" in lines("paper-one", 2), lines("paper-one", 2))
        check("getting: Stop sends paper cancel",
              "pocketside [paper] [cancel]" in lines("paper-getting", 3), lines("paper-getting", 3))
        check("reading: Stop sends paper cancel",
              "pocketside [paper] [cancel]" in lines("paper-reading", 2), lines("paper-reading", 2))
    finally:
        quick.stop_desktop(desk)
finally:
    shutil.rmtree(work, ignore_errors=True)

for f in failed[:40]:
    print("  " + f)
sys.exit(quick.finish(bool(failed), "paper's mark, P, and line work in the bar, and a lock shows nothing of the choice"))
