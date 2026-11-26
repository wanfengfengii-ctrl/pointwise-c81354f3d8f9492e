import json
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import require_equal
from festival_http import json_text
from tests.support import Rig


def fixed_draft(request, revision_id, order):
    cuts = []
    for side, index in order:
        step = request["steps"][side][index]
        cuts.append({"step_id": step["step_id"], "frame_id": step["frame_id"], "side": side})
    return {
        "draft_id": "parallel-seed-control",
        "revision_id": revision_id,
        "bounds": request["bounds"],
        "initial": {side: frame["frame_id"] for side, frame in request["initial"].items()},
        "cuts": cuts,
    }


def check_fixed_control(root, request):
    fixed_order = [("left", 0), ("left", 1), ("right", 0), ("right", 1), ("left", 2), ("right", 2)]
    double_rise = [fixed_order[i] for i in (0, 2, 1, 3, 4, 5)]
    safe = fixed_draft(request, "seed-serial", fixed_order)
    unsafe = fixed_draft(request, "seed-unsafe", double_rise)
    show_id = "seed-control"
    with Rig(root) as rig:
        for side, steps in request["steps"].items():
            for frame in [request["initial"][side], *steps]:
                rig.call("console", "POST", ("frames",), {
                    "side": side, "frame_id": frame["frame_id"], "level": frame["level"],
                })
        rig.call("console", "POST", ("drafts",), unsafe)
        preview = rig.call("console", "GET", ("previews", unsafe["revision_id"]))
        require_equal(preview["first_violation"], 2)
        require_equal(preview["rows"][2]["total"], 12)
        rig.call("console", "POST", ("releases",), {
            "release_id": "seed-fixed", "revision_id": unsafe["revision_id"],
        }, status=422)
        rig.call("console", "POST", ("drafts",), safe)
        release = rig.call("console", "POST", ("releases",), {
            "release_id": "seed-fixed", "revision_id": safe["revision_id"],
        })
        rig.install(show_id, release["release_id"])
        rig.open(show_id)
        receipts = rig.play(show_id, safe["cuts"], count=4)
        before = rig.display("right", show_id)
        waiting = rig.step("right", show_id, "r-finale", status=202)
        require_equal(waiting["step_id"], "l-finale")
        rig.receipt("right", show_id, "r-finale", status=404)
        require_equal(rig.display("right", show_id), before)
        rig.stop("console")
        offline = rig.step("left", show_id, "l-finale", receipts[-1], status=202)
        require_equal(offline["error"], "show_phase_unavailable")
        rig.receipt("left", show_id, "l-finale", status=404)
        rig.start("console")
        left_receipt = rig.step("left", show_id, "l-finale", receipts[-1])
        right_receipt = rig.step("right", show_id, "r-finale", left_receipt)
        report = rig.close(show_id)
        require_equal([row["total"] for row in report["timeline"]], [10, 11, 10, 11, 10, 10, 10])
        require_equal([row["receipt"] for row in report["timeline"][1:]], receipts + [left_receipt, right_receipt])
        print(json_text({"overbright": preview["rows"][2], "fixed_wait": waiting, "offline": offline, "report": report}))


def main():
    sample_path = Path(__file__).resolve().parent / "samples" / "parallel.json"
    request = json.loads(sample_path.read_text(encoding="utf-8"))["courtyard"]
    with TemporaryDirectory(prefix="festival-seed-") as root:
        check_fixed_control(root, request)


if __name__ == "__main__":
    main()
