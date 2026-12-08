"""FileService 批量聚合：失败收集 + 批量只刷新一次 + 单文件契约不变。"""
from src.services.file_service import FileService


class _Box:
    config = type("_Cfg", (), {"name": "盒"})()


def _service(tmp_path, refreshed):
    return FileService(
        str(tmp_path),
        str(tmp_path / "pending"),
        str(tmp_path / "trash"),
        on_refresh=lambda: refreshed.append(1),
    )


def test_move_many_to_desktop_aggregates_and_refreshes_once(tmp_path):
    refreshed = []
    service = _service(tmp_path, refreshed)
    calls = []

    def fake_move(path, box):
        calls.append(path)
        if path.endswith("ok.txt"):
            return True, ""
        return False, "移动失败"

    service.move_to_desktop = fake_move

    count, failures = service.move_many_to_desktop(["a_ok.txt", "b_bad.txt"], _Box())

    assert count == 1
    assert failures == [("b_bad.txt", "移动失败")]
    assert calls == ["a_ok.txt", "b_bad.txt"]
    assert refreshed == [1]  # 两次操作只刷新一次


def test_single_file_operation_still_refreshes_once(tmp_path):
    refreshed = []
    service = _service(tmp_path, refreshed)

    def refreshing_move(path, box):
        service._refresh()  # 模拟真实单文件方法的刷新行为
        return True, ""

    service.move_to_desktop = refreshing_move

    service.move_to_desktop("x.txt", _Box())

    assert refreshed == [1]  # 单文件路径行为不变


def test_batch_refresh_suppressed_but_restored_after(tmp_path):
    refreshed = []
    service = _service(tmp_path, refreshed)

    def refreshing_move(path, box):
        service._refresh()
        return True, ""

    service.move_to_desktop = refreshing_move

    service.move_many_to_desktop(["a.txt"], _Box())
    assert refreshed == [1]  # 批量期间逐次刷新被抑制，退出时统一一次

    service.move_to_desktop("b.txt", _Box())
    assert refreshed == [1, 1]  # 批量结束后抑制标记已还原
