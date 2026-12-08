import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from src.ui.setup_wizard import SetupWizard


def _app():
    return QApplication.instance() or QApplication([])


def test_wizard_recommended_boxes_exclude_inbox():
    _app()
    wizard = SetupWizard()

    choices = wizard.get_choices()

    assert choices["box_mode"] == "recommended"
    assert choices["box_names"] == []


def test_wizard_collects_custom_box_names():
    _app()
    wizard = SetupWizard()
    wizard._current_page = 1
    wizard._render_page(1)
    wizard._select_box_mode("custom")
    wizard._box_names_edit.setPlainText("项目资料\n待处理")

    assert wizard._validate_box_choice() is True
    assert wizard.get_choices()["box_names"] == ["项目资料", "待处理"]


def test_wizard_rejects_names_that_escape_or_break_windows_paths():
    assert SetupWizard.validate_box_names(["项目资料"]) == ["项目资料"]
    assert SetupWizard.validate_box_names(["..\\外部目录"]) == []
    assert SetupWizard.validate_box_names(["D:\\外部目录"]) == []
    assert SetupWizard.validate_box_names(["CON"]) == []
    assert SetupWizard.validate_box_names(["资料/归档"]) == []


def test_custom_wizard_can_finish_after_name_page_is_destroyed():
    _app()
    wizard = SetupWizard()
    wizard._current_page = 1
    wizard._render_page(1)
    wizard._select_box_mode("custom")
    wizard._box_names_edit.setPlainText("项目资料\n待处理")

    wizard._go_next()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    wizard._current_page = len(wizard._pages) - 1
    wizard._render_page(wizard._current_page)
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    wizard._finish()

    assert wizard.result() == 1
    assert wizard.get_choices()["box_names"] == ["项目资料", "待处理"]
