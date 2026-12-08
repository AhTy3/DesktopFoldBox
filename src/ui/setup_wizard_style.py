"""Styles used by the first-run setup wizard."""


def setup_wizard_style() -> str:
    return """
    QDialog{background:#f8f9fb;border-radius:12px;}
    QWidget#wizardPage{background:white;border-radius:10px;}
    QLabel#wizTitle{font-size:20px;font-weight:600;color:#1a2332;}
    QLabel#wizDesc{font-size:13px;color:#66778a;}
    QPushButton#wizNext{background:#4A90D9;color:white;border:none;border-radius:8px;
    padding:10px 28px;font-size:14px;font-weight:600;}
    QPushButton#wizNext:hover{background:#357ABD;}
    QPushButton#wizSkip{background:transparent;color:#8896a6;border:none;
    font-size:13px;padding:10px 16px;}
    QPushButton#wizSkip:hover{color:#4A90D9;}
    QPushButton#wizBack{background:white;color:#555;border:1px solid #d0d5dd;
    border-radius:8px;padding:10px 20px;font-size:13px;}
    QPushButton#wizBack:hover{background:#f5f7fa;}
    QPushButton#wizSelect{background:#f0f4ff;color:#1a2332;border:1.5px solid #d0d5dd;
    border-radius:8px;padding:12px 16px;font-size:13px;text-align:left;}
    QPushButton#wizSelect:hover{border-color:#4A90D9;background:#e8f0fe;}
    QPushButton#wizSelect:checked{border-color:#4A90D9;background:#e0ebff;}
    QLineEdit#wizPath{border:1px solid #d0d5dd;border-radius:6px;padding:8px 12px;font-size:13px;}
    """

def setup_wizard_custom_btn_style() -> str:
    return (
        "QPushButton{background:#e8f0fe;color:#4A90D9;border:1px solid #4A90D9;"
        "border-radius:6px;padding:6px 14px;font-size:12px;}"
        "QPushButton:hover{background:#d4e4ff;}"
    )
