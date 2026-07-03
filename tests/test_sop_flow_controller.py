from __future__ import annotations

import csv

from gui import SopFlowController, default_sop_settings


def test_start_new_cycle_records_previous_active_cycle() -> None:
    controller = SopFlowController(default_sop_settings())

    controller.start_new_cycle()
    controller.completed.add("check_tag")
    controller.start_new_cycle()

    assert len(controller.records) == 1
    assert controller.records[0].status["check_tag"] is True
    assert controller.cycle_active is True


def test_export_records_active_cycle_once(tmp_path) -> None:
    controller = SopFlowController(default_sop_settings())
    controller.start_new_cycle()
    controller.completed.add("check_tag")
    export_path = tmp_path / "records.csv"

    controller.export_to_csv(export_path)
    controller.export_to_csv(export_path)

    assert len(controller.records) == 1
    assert controller.cycle_active is False

    with export_path.open("r", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))

    assert len(rows) == 1
    assert rows[0]["吊牌检查"] == "✓"
