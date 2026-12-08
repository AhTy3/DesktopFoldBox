import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox

from src.core.box_model import BoxConfig, BoxesConfig, BoxPosition, BoxSize
from src.ui.fold_box import FoldBox
from src.ui.fold_box_title_bar import FoldBoxTitleBar
from src.ui.settings_dialog import SettingsDialog
from src.ui.style_helper import StyleHelper


def _app():
    return QApplication.instance() or QApplication([])


def test_title_bar_controls_have_stable_size_and_tooltips():
    _app()
    title_bar = FoldBoxTitleBar("工作材料", "#4A90D9")

    assert title_bar.btn_collapse.width() == 24
    assert title_bar.btn_collapse.height() == 24
    assert title_bar.btn_pin.width() == 24
    assert title_bar.btn_pin.height() == 24
    assert title_bar.btn_collapse.toolTip()
    assert title_bar.btn_pin.toolTip()
    assert "📌" not in title_bar.btn_pin.text()


def test_title_bar_count_uses_theme_aware_badge_style():
    _app()
    title_bar = FoldBoxTitleBar("工作材料", "#4A90D9")

    title_bar.set_file_count(7)

    assert title_bar.count_label.text() == "7 项"
    assert StyleHelper.theme().item_hover in title_bar.count_label.styleSheet()
    assert "border-radius" in title_bar.count_label.styleSheet()

    title_bar.refresh_content_style()
    assert StyleHelper.theme().text_primary in title_bar.name_label.styleSheet()


def test_title_bar_count_skips_redundant_text_and_visibility_updates():
    _app()
    title_bar = FoldBoxTitleBar("收纳盒", "#4A90D9")
    changes = []
    original_text = title_bar.count_label.setText
    original_visible = title_bar.count_label.setVisible
    title_bar.count_label.setText = lambda value: (changes.append(("text", value)), original_text(value))[1]
    title_bar.count_label.setVisible = lambda value: (changes.append(("visible", value)), original_visible(value))[1]

    title_bar.set_file_count(1)
    first_update_count = len(changes)
    title_bar.set_file_count(1)
    assert len(changes) == first_update_count

    title_bar.set_file_count(9)
    title_bar.set_file_count(10)
    assert [kind for kind, _ in changes].count("text") == 3


def test_title_bar_count_visibility_override_keeps_guard_in_sync():
    _app()
    title_bar = FoldBoxTitleBar("收纳盒", "#4A90D9")
    title_bar.set_file_count(3)

    title_bar.set_count_visible(False)
    assert not title_bar._count_label_visible
    title_bar.set_count_visible(False)
    assert not title_bar.count_label.isVisible()

    title_bar.set_count_visible(True)
    assert title_bar._count_label_visible

def test_title_bar_search_count_skips_redundant_updates_and_handles_zero():
    _app()
    title_bar = FoldBoxTitleBar("收纳盒", "#4A90D9")
    title_bar.set_file_count_text("0/9", True)
    assert title_bar.count_label.text() == "0/9"
    assert title_bar._count_label_visible
    title_bar.set_file_count_text("0/9", True)
    title_bar.set_file_count_text("", False)
    assert title_bar.count_label.text() == ""
    assert not title_bar._count_label_visible


def test_ctrl_f_focuses_search_and_escape_clears_query(tmp_path):
    _app()
    box = FoldBox(
        BoxConfig(
            id="search-shortcut",
            name="Search",
            collapsed=False,
            position=BoxPosition(100, 100),
            size=BoxSize(280, 360),
        ),
        box_dir=str(tmp_path),
    )
    try:
        box.show()
        box.activateWindow()
        box.setFocus()
        box.search_input.setText("quarterly report")
        QApplication.processEvents()

        QTest.keyClick(box, Qt.Key_F, Qt.ControlModifier)
        QApplication.processEvents()

        assert box.search_input.hasFocus()
        assert box.search_input.selectedText() == "quarterly report"

        QTest.keyClick(box.search_input, Qt.Key_Escape)
        QApplication.processEvents()
        assert box.search_input.text() == ""
    finally:
        box.close()


def test_collapsed_width_is_stable_across_file_count_digit_changes(tmp_path):
    _app()
    config = BoxConfig(
        id="stable-count-width",
        name="收纳盒",
        position=BoxPosition(0, 0),
        size=BoxSize(280, 240),
        collapsed=True,
    )
    box = FoldBox(config, box_dir=str(tmp_path))
    widths = []
    for count in (0, 1, 9, 10, 99, 100):
        box.title_bar.set_file_count(count)
        widths.append(box._state_mgr.compute_collapsed_width())
    assert widths == [widths[0]] * len(widths)
    box.hide()


def test_collapsed_geometry_stays_stable_after_collect_refresh(tmp_path):
    _app()
    for index in range(9):
        (tmp_path / f"before-{index}.txt").write_text("content", encoding="utf-8")
    config = BoxConfig(
        id="collect-stable",
        name="收纳盒",
        position=BoxPosition(40, 50),
        size=BoxSize(280, 240),
        collapsed=True,
    )
    box = FoldBox(config, box_dir=str(tmp_path))
    box._drawer_animation_enabled = False
    box.refresh_files()
    assert box.title_bar.count_label.text() == "9 项"
    box.move(40, 50)
    box._collapsed = True
    box._st_display = "collapsed"
    box._state_mgr._force_collapsed_window_geometry("test_before_collect")
    before = box.geometry()

    (tmp_path / "after-9-to-10.txt").write_text("content", encoding="utf-8")
    box.refresh_files()
    box._state_mgr._force_collapsed_window_geometry("test_after_collect")
    after = box.geometry()

    assert after == before
    assert box.title_bar.count_label.text() == "10 项"
    box.hide()


def test_list_widget_style_covers_hover_selection_and_keyboard_focus():
    style = StyleHelper.list_widget_style()

    assert "QListWidget::item:hover" in style
    assert "QListWidget::item:selected" in style
    assert "QListWidget:focus" in style
    assert StyleHelper.theme().item_hover in style
    assert StyleHelper.theme().item_selected in style


def test_title_control_style_covers_pressed_and_focus_states():
    style = StyleHelper.title_control_button_style()

    assert "QPushButton:hover" in style
    assert "QPushButton:pressed" in style
    assert "QPushButton:focus" in style


def test_context_menu_style_is_theme_aware_and_covers_states():
    style = StyleHelper.context_menu_style()

    assert StyleHelper.theme().dialog_bg in style
    assert StyleHelper.theme().text_primary in style
    assert "QMenu::separator" in style
    assert "QMenu::item:disabled" in style


def test_global_qss_uses_active_theme_for_menu_tooltip_and_scrollbar():
    StyleHelper.set_theme("dark_glass", "#4A90D9", 12, True, False)
    style = StyleHelper._build_global_qss()

    assert "background: #1e232d" in style
    assert "color: #e8eaed" in style
    assert "background: white" not in style
    assert "#d0d5dd" not in style
    StyleHelper.set_theme("light_glass", "#4A90D9", 12, True, False)


def test_entry_and_theme_transitions_preserve_target_opacity(tmp_path):
    _app()
    config = BoxConfig(
        id="motion-visual",
        name="动效测试",
        position=BoxPosition(0, 0),
        size=BoxSize(280, 240),
        collapsed=False,
    )
    box = FoldBox(config, box_dir=str(tmp_path))
    box._drawer_animation_enabled = True
    box.setWindowOpacity(0.82)

    box.play_entry_animation()
    entry_animation = box._opacity_animation

    assert entry_animation.duration() == 180
    assert entry_animation.endValue() == pytest.approx(0.82, abs=1 / 255)

    entry_animation.stop()
    box.setWindowOpacity(0.82)
    box.play_theme_transition()
    theme_animation = box._opacity_animation

    assert theme_animation.duration() == 140
    assert theme_animation.endValue() == pytest.approx(0.82, abs=1 / 255)
    theme_animation.stop()
    box.hide()


def test_background_opacity_uses_active_theme_rgb(tmp_path):
    _app()
    StyleHelper.set_theme("dark_glass", "#4A90D9", 12, True, False)
    config = BoxConfig(
        id="dark-opacity",
        name="深色测试",
        position=BoxPosition(0, 0),
        size=BoxSize(280, 240),
        collapsed=False,
    )
    box = FoldBox(config, box_dir=str(tmp_path))

    box._opacity_mode = 0
    box._ops.apply_opacity()

    assert "30,35,45" in box.title_bar.styleSheet()
    assert "30,35,45" in box.content_area.styleSheet()
    box.hide()
    StyleHelper.set_theme("light_glass", "#4A90D9", 12, True, False)


def test_settings_combo_popups_have_explicit_visible_palette(tmp_path):
    _app()
    StyleHelper.set_theme("minimalist_white", "#4A90D9", 12, True, False)
    dialog = SettingsDialog(BoxesConfig(root_dir=str(tmp_path)), {
        "theme_name": "minimalist_white",
    })

    combos = dialog.findChildren(QComboBox)
    assert combos
    for combo in combos:
        popup_style = combo.view().styleSheet()
        assert "background-color:#ffffff" in popup_style
        assert "color:#222222" in popup_style
        assert "QAbstractItemView::item:hover" in popup_style
        assert "QAbstractItemView::item:selected" in popup_style

    dialog.close()
    StyleHelper.set_theme("light_glass", "#4A90D9", 12, True, False)


def test_child_leave_schedules_hover_sync_for_auto_collapse(tmp_path, monkeypatch):
    _app()
    box = FoldBox(
        BoxConfig(id="hover-sync", name="Hover", size=BoxSize(280, 240)),
        box_dir=str(tmp_path),
    )
    scheduled = []
    monkeypatch.setattr(
        "src.ui.fold_box.QTimer.singleShot",
        lambda delay, *args: scheduled.append((delay, args[-1])),
    )

    assert box.eventFilter(box.file_grid, QEvent(QEvent.Leave)) is False
    assert scheduled and scheduled[0][0] == 0
    box.hide()
