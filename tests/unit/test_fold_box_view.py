from src.ui.fold_box_view import FoldBoxViewHelper
from src.ui.fold_box_interaction import FoldBoxInteractionHelper
from src.ui.fold_box_operations import FoldBoxOperationsHelper


def test_view_helper_exposes_view_responsibilities():
    expected = {
        "setup_ui",
        "layout_overlays",
        "set_drop_feedback",
        "start_opacity_animation",
        "finish_opacity_animation",
        "play_entry_animation",
        "play_theme_transition",
        "paint",
    }

    assert expected.issubset(set(dir(FoldBoxViewHelper)))


def test_interaction_helper_exposes_hover_lifecycle():
    expected = {
        "handle_pointer_enter",
        "handle_pointer_leave",
        "sync_hover_from_cursor",
        "handle_event_filter",
    }

    assert expected.issubset(set(dir(FoldBoxInteractionHelper)))


def test_operations_helper_exposes_file_grid_adapters():
    expected = {
        "on_file_move_to_desktop",
        "on_file_copy_to_desktop",
        "on_file_move_to_box",
        "on_file_copy_to_box",
        "on_file_rename",
        "on_file_open_location",
        "on_file_copy_path",
        "on_file_show_history",
        "on_file_drag_out_pending",
        "on_file_delete_to_trash",
    }

    assert expected.issubset(set(dir(FoldBoxOperationsHelper)))
