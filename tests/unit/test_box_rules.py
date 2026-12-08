"""ITER-034 规则库与匹配引擎单元测试。"""
from src.core import box_rules
from src.core.box_rules import (
    match_rules,
    is_keyword_rule,
    keyword_text,
    get_type_rule_label,
)


def test_type_rule_matches_real_document_extension(tmp_path):
    f = tmp_path / "期末报告.docx"
    f.write_text("x")
    assert "word" in match_rules(str(f), ["word"])
    assert "pdf" not in match_rules(str(f), ["pdf"])


def test_keyword_rule_matches_filename(tmp_path):
    f = tmp_path / "项目报告.xlsx"
    f.write_text("x")
    assert "kw:报告" in match_rules(str(f), ["kw:报告"])
    assert "kw:合同" not in match_rules(str(f), ["kw:合同"])


def test_or_semantics_multiple_rules(tmp_path):
    f = tmp_path / "产品说明.pdf"
    f.write_text("x")
    hit = match_rules(str(f), ["word", "pdf", "kw:说明"])
    assert hit == {"pdf", "kw:说明"}


def test_lnk_targets_program_by_prog_name(tmp_path, monkeypatch):
    lnk = tmp_path / "Word.lnk"
    lnk.write_text("x")
    monkeypatch.setattr(
        box_rules, "resolve_shortcut_target",
        lambda p: "C:/Program Files/Microsoft Office/root/Office16/WINWORD.EXE",
    )
    assert "word" in match_rules(str(lnk), ["word", "pdf"])


def test_lnk_targets_document_by_target_ext(tmp_path, monkeypatch):
    lnk = tmp_path / "报告.lnk"
    lnk.write_text("x")
    monkeypatch.setattr(
        box_rules, "resolve_shortcut_target",
        lambda p: "D:/文档/年度总结.docx",
    )
    assert "word" in match_rules(str(lnk), ["word"])
    assert "kw:报告" in match_rules(str(lnk), ["kw:报告"])


def test_lnk_resolve_failure_falls_back_to_keyword(tmp_path, monkeypatch):
    lnk = tmp_path / "采购清单.lnk"
    lnk.write_text("x")
    monkeypatch.setattr(box_rules, "resolve_shortcut_target", lambda p: None)
    # 解析失败：类型规则不命中（ext 降级为 .lnk）
    assert "word" not in match_rules(str(lnk), ["word"])
    # 关键字规则仍按 .lnk 文件名命中
    assert "kw:采购" in match_rules(str(lnk), ["kw:采购"])


def test_invalid_rule_id_ignored(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    assert match_rules(str(f), ["nonexistent"]) == set()


def test_rule_metadata():
    assert is_keyword_rule("kw:报告")
    assert not is_keyword_rule("word")
    assert keyword_text("kw:合同") == "合同"
    assert get_type_rule_label("word") == "WORD 文档"
    assert get_type_rule_label("nope") is None


def test_tool_rule_matches_browser_shortcut(tmp_path, monkeypatch):
    lnk = tmp_path / "Chrome.lnk"
    lnk.write_text("x")
    monkeypatch.setattr(
        box_rules, "resolve_shortcut_target",
        lambda p: "C:/Program Files/Google/Chrome/Application/chrome.exe",
    )
    hit = match_rules(str(lnk), ["tool", "game"])
    assert "tool" in hit
    assert "game" not in hit


def test_game_rule_matches_steam_store_shortcut(tmp_path, monkeypatch):
    lnk = tmp_path / "游戏.lnk"
    lnk.write_text("x")
    monkeypatch.setattr(
        box_rules, "resolve_shortcut_target",
        lambda p: "D:/SteamLibrary/steamapps/common/SomeGame/SomeGame.exe",
    )
    hit = match_rules(str(lnk), ["tool", "game"])
    assert "game" in hit
    assert "tool" not in hit


def test_prog_rule_matches_target_program_name(tmp_path, monkeypatch):
    lnk = tmp_path / "cc-switch.lnk"
    lnk.write_text("x")
    monkeypatch.setattr(
        box_rules, "resolve_shortcut_target",
        lambda p: "D:/Tools/CC-Switch/cc-switch.exe",
    )
    assert "prog:cc-switch" in match_rules(str(lnk), ["prog:cc-switch"])
    # 程序名规则只匹配 .lnk 目标程序，不匹配普通文件
    plain = tmp_path / "cc-switch.exe"
    plain.write_text("x")
    assert "prog:cc-switch" not in match_rules(str(plain), ["prog:cc-switch"])


def test_office_shortcut_matches_word_not_tool(tmp_path, monkeypatch):
    """回归：office 程序归 word/excel/ppt 规则，不再同时命中通用工具，避免冲突。"""
    lnk = tmp_path / "Word.lnk"
    lnk.write_text("x")
    monkeypatch.setattr(
        box_rules, "resolve_shortcut_target",
        lambda p: "C:/Program Files/Microsoft Office/root/Office16/WINWORD.EXE",
    )
    hit = match_rules(str(lnk), ["word", "tool"])
    assert "word" in hit
    assert "tool" not in hit


def test_unknown_program_not_auto_identified(tmp_path, monkeypatch):
    """安全：未知程序不自动归为工具/游戏。"""
    lnk = tmp_path / "obscure_app.lnk"
    lnk.write_text("x")
    monkeypatch.setattr(
        box_rules, "resolve_shortcut_target",
        lambda p: "D:/Vendors/vendor-xyz/totally-random-tool.exe",
    )
    hit = match_rules(str(lnk), ["tool", "game"])
    assert not hit
