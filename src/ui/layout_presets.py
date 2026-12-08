"""
layout_presets - 布局预设定义

从 desktop_layer.py DesktopManager.PRESETS 提取，避免循环导入。
"""

PRESETS = {
    "minimal": {
        "label": "极简桌面",
        "boxes": {
            "inbox": {"visible": True},
        }
    },
    "work": {
        "label": "工作模式",
        "boxes": {
            "工作材料": {"visible": True, "position": (120, 100)},
            "待处理": {"visible": True, "position": (420, 100)},
            "inbox": {"visible": True, "position": (740, 100)},
            "常用工具": {"visible": True, "position": (1060, 100)},
        }
    },
    "photo": {
        "label": "摄影模式",
        "boxes": {
            "摄影素材": {"visible": True},
            "待处理": {"visible": True},
            "inbox": {"visible": True},
        }
    },
    "dev": {
        "label": "开发模式",
        "boxes": {
            "开发项目": {"visible": True},
            "常用工具": {"visible": True},
            "inbox": {"visible": True},
        }
    }
}
