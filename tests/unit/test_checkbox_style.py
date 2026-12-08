from src.ui.style_helper import StyleHelper


def test_checkbox_style_keeps_native_indicator():
    style = StyleHelper.checkbox_style()

    assert "QCheckBox::indicator" not in style
    assert "spacing:8px" in style
