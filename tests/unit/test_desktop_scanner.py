"""ITER-034 桌面自动归纳扫描器单元测试。"""
import src.services.desktop_scanner as ds
from src.services.desktop_scanner import DesktopScanner


def _mk(tmp_path):
    desktop = tmp_path / "desktop"
    box = tmp_path / "box"
    desktop.mkdir()
    box.mkdir()
    return desktop, box


def test_scan_moves_unique_hit(tmp_path):
    desktop, box = _mk(tmp_path)
    (desktop / "文档.docx").write_text("x")

    scanner = DesktopScanner(str(desktop), {"box1": (str(box), {"word"})})
    r = scanner.scan_once()

    assert len(r.moved) == 1
    assert (box / "文档.docx").exists()
    assert not (desktop / "文档.docx").exists()


def test_scan_conflict_when_multiple_boxes_hit(tmp_path):
    desktop, box1 = _mk(tmp_path)
    box2 = tmp_path / "box2"
    box2.mkdir()
    (desktop / "年度报告.jpg").write_text("x")

    scanner = DesktopScanner(str(desktop), {
        "b_image": (str(box1), {"image"}),
        "b_kw": (str(box2), {"kw:报告"}),
    })
    r = scanner.scan_once()

    assert r.conflicts and not r.moved
    # 冲突文件绝不自动移动，留在桌面并进入队列
    assert (desktop / "年度报告.jpg").exists()
    assert len(scanner.conflicts) == 1
    assert scanner.conflicts[0].path.endswith("年度报告.jpg")


def test_scan_skips_directories_and_system_files(tmp_path):
    desktop, box = _mk(tmp_path)
    (desktop / "subdir").mkdir()
    (desktop / "desktop.ini").write_text("")
    (desktop / "a.docx").write_text("x")

    scanner = DesktopScanner(str(desktop), {"box1": (str(box), {"word"})})
    r = scanner.scan_once()

    assert (desktop / "subdir").exists()
    assert (desktop / "desktop.ini").exists()
    assert not (desktop / "a.docx").exists()
    assert (box / "a.docx").exists()


def test_scan_move_failure_keeps_source(tmp_path, monkeypatch):
    desktop, box = _mk(tmp_path)
    (desktop / "a.docx").write_text("x")

    monkeypatch.setattr(ds, "move_to_box",
                        lambda *a, **k: (False, "文件被占用"))
    scanner = DesktopScanner(str(desktop), {"box1": (str(box), {"word"})})
    r = scanner.scan_once()

    assert r.skipped and not r.moved
    assert (desktop / "a.docx").exists()  # 源文件保留


def test_empty_rules_skips_file(tmp_path):
    desktop, box = _mk(tmp_path)
    (desktop / "a.docx").write_text("x")

    scanner = DesktopScanner(str(desktop), {"box1": (str(box), set())})
    r = scanner.scan_once()

    assert not r.moved
    assert (desktop / "a.docx").exists()
    assert not (box / "a.docx").exists()


def test_conflict_queue_management(tmp_path):
    desktop, box1 = _mk(tmp_path)
    box2 = tmp_path / "box2"
    box2.mkdir()
    (desktop / "名称.txt").write_text("x")

    scanner = DesktopScanner(str(desktop), {
        "b1": (str(box1), {"kw:名称"}),
        "b2": (str(box2), {"kw:txt"}),
    })
    scanner.scan_once()
    assert len(scanner.conflicts) == 1

    entries = scanner.take_conflicts()
    assert len(entries) == 1
    assert scanner.conflicts == []


def test_scan_desktop_missing_returns_empty(tmp_path):
    scanner = DesktopScanner(
        str(tmp_path / "nonexistent"),
        {"b": (str(tmp_path), {"word"})},
    )
    r = scanner.scan_once()
    assert r.moved == []
    assert r.scanned == 0
    assert r.conflicts == []


# ---- 反馈摘要（FilingSummary）与撤销栈 ----


def test_scan_fills_summary_with_moved_and_conflicts(tmp_path):
    desktop, box1 = _mk(tmp_path)
    box2 = tmp_path / "box2"
    box2.mkdir()
    (desktop / "报告.docx").write_text("x")       # 唯一命中 word → moved
    (desktop / "图.png").write_text("x")          # image + kw:png → conflict

    scanner = DesktopScanner(str(desktop), {
        "b_word": (str(box1), {"word"}),
        "b_img": (str(box2), {"image"}),
        "b_kw": (str(box2), {"kw:png"}),
    })
    scanner.scan_once()

    summary = scanner.last_summary
    assert summary is not None
    assert summary.moved_count() == 1
    assert summary.moved[0][0].endswith("报告.docx")
    assert summary.conflicts == 1
    assert summary.skipped == 0
    # 撤销栈已入栈
    assert len(scanner.undo_stack) == 1


def test_undo_last_filing_moves_back_to_desktop(tmp_path):
    desktop, box = _mk(tmp_path)
    (desktop / "a.docx").write_text("x")

    scanner = DesktopScanner(str(desktop), {"b1": (str(box), {"word"})})
    scanner.scan_once()
    assert (box / "a.docx").exists()
    assert len(scanner.undo_stack) == 1

    ok, msg = scanner.undo_last_filing()
    assert ok
    # 文件回到桌面，盒子清空，撤销栈弹出
    assert (desktop / "a.docx").exists()
    assert not (box / "a.docx").exists()
    assert len(scanner.undo_stack) == 0


def test_undo_exclusion_survives_failed_history_and_restart(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from src.services import desktop_scanner, filing_feedback

    monkeypatch.setattr(filing_feedback, "get_data_path", lambda name: str(tmp_path / name))
    monkeypatch.setattr(filing_feedback, "load_history", lambda: [])
    exclusions = filing_feedback.FilingUndoExclusions(persistent=True)
    monkeypatch.setattr(desktop_scanner, "filing_undo_exclusions", exclusions)
    desktop = tmp_path / "desktop"
    desktop.mkdir()
    box = tmp_path / "box"
    box.mkdir()
    document = desktop / "draft.docx"
    document.write_text("draft", encoding="utf-8")
    rules = {"b1": (str(box), {"word"})}
    history = SimpleNamespace(append=lambda *args, **kwargs: False)
    scanner = DesktopScanner(str(desktop), rules, history_service=history)
    assert len(scanner.scan_once().moved) == 1
    assert scanner.undo_last_filing()[0] is True
    assert scanner.scan_once().moved == []

    monkeypatch.setattr(desktop_scanner, "filing_undo_exclusions",
                        filing_feedback.FilingUndoExclusions(persistent=True))
    restarted = DesktopScanner(str(desktop), rules, history_service=history)
    assert restarted.scan_once().moved == []
    document.write_text("revised draft", encoding="utf-8")
    assert len(restarted.scan_once().moved) == 1


def test_undo_with_empty_stack_returns_false(tmp_path):
    desktop, box = _mk(tmp_path)
    scanner = DesktopScanner(str(desktop), {"b1": (str(box), {"word"})})
    ok, msg = scanner.undo_last_filing()
    assert not ok
    assert "没有可撤销" in msg


def test_undo_after_target_missing_reports_failure(tmp_path):
    desktop, box = _mk(tmp_path)
    (desktop / "a.docx").write_text("x")

    scanner = DesktopScanner(str(desktop), {"b1": (str(box), {"word"})})
    scanner.scan_once()
    # 模拟盒子文件被手动移动走
    (box / "a.docx").unlink()

    ok, msg = scanner.undo_last_filing()
    assert not ok
    assert "目标文件不存在" in msg
    # 失败时撤销机会回填，栈保持 1 条
    assert len(scanner.undo_stack) == 1


def test_scan_finished_callback_invoked(tmp_path):
    desktop, box = _mk(tmp_path)
    (desktop / "a.docx").write_text("x")

    calls = []
    scanner = DesktopScanner(str(desktop), {"b1": (str(box), {"word"})})
    scanner._scan_finished_cb = lambda s: calls.append(s)
    scanner.scan_once()

    assert len(calls) == 1
    assert calls[0] is scanner


def test_undo_stack_limits_to_20(tmp_path):
    from src.services.filing_feedback import UndoStack

    stack = UndoStack(limit=20)
    for i in range(25):
        stack.push(f"s{i}", f"t{i}")
    assert len(stack) == 20
    latest = stack.pop()
    assert latest == ("s24", "t24")  # 最旧被裁剪，最新保留


def test_repeated_scans_do_not_duplicate_conflict_entries(tmp_path):
    desktop, box1 = _mk(tmp_path)
    box2 = tmp_path / "box2"
    box2.mkdir()
    (desktop / "年度报告.jpg").write_text("x")

    scanner = DesktopScanner(str(desktop), {
        "b_image": (str(box1), {"image"}),
        "b_kw": (str(box2), {"kw:报告"}),
    })

    scanner.scan_once()
    assert len(scanner.conflicts) == 1
    assert scanner.last_summary.conflicts == 1

    scanner.scan_once()
    # 同一冲突文件重复扫描不得重复入队
    assert len(scanner.conflicts) == 1
    # 冲突未变化，本轮新增冲突应为 0
    assert scanner.last_summary.conflicts == 0


# ---- 冲突归属记忆（F-1） ----


def test_conflict_signature_uses_lowercase_extension():
    from src.services.desktop_scanner import NO_EXTENSION, conflict_signature

    assert conflict_signature(r"C:\d\Report.DOCX") == ".docx"
    assert conflict_signature(r"C:\d\noext") == NO_EXTENSION


def test_remembered_choice_routes_without_conflict(tmp_path):
    desktop, box1 = _mk(tmp_path)
    box2 = tmp_path / "box2"
    box2.mkdir()
    (desktop / "年度报告.jpg").write_text("x")

    scanner = DesktopScanner(str(desktop), {
        "b_image": (str(box1), {"image"}),
        "b_kw": (str(box2), {"kw:报告"}),
    }, remembered={".jpg": "b_image"})
    r = scanner.scan_once()

    assert not r.conflicts
    assert len(r.moved) == 1
    assert (box1 / "年度报告.jpg").exists()
    assert scanner.conflicts == []


def test_remembered_box_missing_falls_back_to_conflict(tmp_path):
    desktop, box1 = _mk(tmp_path)
    box2 = tmp_path / "box2"
    box2.mkdir()
    (desktop / "年度报告.jpg").write_text("x")

    scanner = DesktopScanner(str(desktop), {
        "b_image": (str(box1), {"image"}),
        "b_kw": (str(box2), {"kw:报告"}),
    }, remembered={".jpg": "box_gone"})
    r = scanner.scan_once()

    assert not r.moved
    assert len(scanner.conflicts) == 1
