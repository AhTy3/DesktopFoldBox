"""
盒子自动归纳规则库

- 预置类型规则（按扩展名 / 快捷方式目标程序名 / 目标路径匹配）
- 用户自定义关键字规则（rule_id = "kw:<关键字>"，匹配文件名）
- 用户自定义程序名规则（rule_id = "prog:<程序名>"，匹配 .lnk 目标程序名）
- 匹配引擎：给定文件路径 + 一组规则 ID → 返回命中的规则 ID 集合

快捷方式（.lnk）按"指向目标"归类：
- 目标为文档 → 按目标扩展名匹配类型规则
- 目标为程序（.exe 等）→ 按目标可执行名 / 目标路径匹配类型规则
- 游戏规则：靠目标路径含商店目录（steamapps/Epic/battle.net 等）或目标品牌程序名
- 软件工具规则：靠目标程序可执行名白名单
- .lnk 解析失败 → 降级：类型规则不命中，关键字仍按 .lnk 文件名生效
"""

import logging
import os
import time
from typing import Iterable, Optional, Set, Tuple

logger = logging.getLogger(__name__)

# rule_id -> (显示名, 扩展名集合, 程序可执行名关键词集合, 目标路径关键词集合)
# exts 匹配普通文件扩展名；progs/path_kws 匹配 .lnk 目标程序名/路径。
TYPE_RULES: dict[str, tuple[str, set[str], set[str], set[str]]] = {
    "word": ("WORD 文档", {".docx", ".doc", ".docm", ".wps", ".dotx"},
             {"winword", "wps"}, set()),
    "pdf": ("PDF 文档", {".pdf"}, set(), set()),
    "excel": ("表格文档", {".xlsx", ".xls", ".et", ".xlsm"},
              {"excel"}, set()),
    "ppt": ("演示文稿", {".pptx", ".ppt", ".dps"},
            {"powerpnt"}, set()),
    "image": ("图片", {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp",
                       ".svg", ".tiff"}, set(), set()),
    "audio": ("音频", {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a",
                       ".wma"}, set(), set()),
    "video": ("视频", {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv",
                       ".webm"}, set(), set()),
    "archive": ("压缩包", {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2",
                           ".iso"}, set(), set()),
    "installer": ("安装程序", {".exe", ".msi", ".msix", ".bat", ".cmd"},
                  set(), set()),
    # 游戏：靠目标路径含游戏商店目录，或目标品牌程序名（避免穷举 exe）。
    "game": ("游戏", set(), {
        "wukong", "eldenring", "diablo", "overwatch", "valorant",
        "genshin", "honkai", "league", "dota", "counter-strike",
        "cyberpunk", "minecraft", "thesims", "gta", "red dead",
    }, {
        "steamapps", "\\steam\\", "epic games", "battle.net", "battlenet",
        "wegame", "riot games", "blizzard", "origin", "gog galaxy",
        "xboxgames", "tencent\\wegame",
    }),
    # 软件工具：目标程序可执行名白名单（浏览器/IM/办公/开发/系统/常用工具）。
    "tool": ("软件工具", set(), {
        # 浏览器
        "chrome", "msedge", "firefox", "opera", "brave",
        # 输入法 / 即时通讯
        "wechat", "weixin", "qq", "dingtalk", "feishu", "telegram", "slack",
        # 办公（word/excel/ppt 各自有专门规则，不并入通用工具避免命中冲突）
        "outlook", "onenote",
        # 开发
        "vscode", "pycharm", "idea64", "intellij", "webstorm", "studio64",
        "git", "pwsh", "powershell", "putty", "xshell", "mobaxterm",
        "docker", "node", "python",
        # 系统 / 常用工具
        "notepad", "calculator", "explorer", "wscript", "cscript", "taskmgr",
        "winrar", "7z", "winzip", "snipaste", "potplayer", "vlc", "mpv",
        "teamviewer", "ultraviewer", "idman", "aria2", "baidunetdisk",
        "thunder", "cc-switch", "deepcool", "anydesk", "everything",
        "quickset", "corsair", "intel", "nvidia", "razer", "logitech",
    }, set()),
}

TYPE_RULE_IDS: Set[str] = set(TYPE_RULES)

KEYWORD_PREFIX = "kw:"        # 关键字规则：匹配文件名
PROG_PREFIX = "prog:"         # 程序名规则：匹配 .lnk 目标程序名（用户自定义）

EXTENSION_PREFIX = "ext:"
EXCLUDE_NAME_PREFIX = "exclude:"
EXCLUDE_START_PREFIX = "exclude-prefix:"
MIN_AGE_PREFIX = "age:"


def is_filing_excluded(path: str, rules: set[str]) -> bool:
    name = os.path.basename(path).casefold()
    excluded_names = (r[len(EXCLUDE_NAME_PREFIX):].casefold() for r in rules
                      if r.startswith(EXCLUDE_NAME_PREFIX))
    excluded_prefixes = (r[len(EXCLUDE_START_PREFIX):].casefold() for r in rules
                         if r.startswith(EXCLUDE_START_PREFIX))
    return name in excluded_names or any(
        prefix and name.startswith(prefix) for prefix in excluded_prefixes
    )


def filter_filing_hits(path: str, rules: set[str], matches: set[str]) -> set[str]:
    """Require both the selected type and age, if specified."""
    age_rule = next((rule[len(MIN_AGE_PREFIX):] for rule in sorted(rules)
                     if rule.startswith(MIN_AGE_PREFIX)), None)
    positive_rules = {rule for rule in rules if not rule.startswith(
        (EXCLUDE_NAME_PREFIX, EXCLUDE_START_PREFIX, MIN_AGE_PREFIX),
    )}
    hit = matches.intersection(positive_rules)
    if age_rule is None:
        return hit
    if positive_rules and not hit:
        return set()
    try:
        days = int(age_rule)
        if days > 0 and time.time() - os.stat(path).st_mtime >= days * 86_400:
            return hit or {MIN_AGE_PREFIX + age_rule}
    except (ValueError, OSError):
        pass
    return set()


_PROGRAM_EXTS = {".exe", ".com", ".bat", ".cmd", ".msi"}


def is_keyword_rule(rule_id: str) -> bool:
    return rule_id.startswith(KEYWORD_PREFIX)


def keyword_text(rule_id: str) -> str:
    return rule_id[len(KEYWORD_PREFIX):]


def is_prog_rule(rule_id: str) -> bool:
    return rule_id.startswith(PROG_PREFIX)


def prog_text(rule_id: str) -> str:
    return rule_id[len(PROG_PREFIX):]


def get_type_rule_label(rule_id: str) -> Optional[str]:
    rule = TYPE_RULES.get(rule_id)
    return rule[0] if rule else None


# ---- 快捷方式目标解析 ----

def resolve_shortcut_target(lnk_path: str) -> Optional[str]:
    """读取 .lnk 指向的目标绝对路径；解析失败返回 None。"""
    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(lnk_path)
        target = getattr(shortcut, "TargetPath", "") or ""
        return target if target.strip() else None
    except Exception as exc:  # noqa: BLE001 - 解析失败视为无法归类
        logger.debug("resolve_shortcut_target failed %s: %s", lnk_path, exc)
        return None


def _file_names_for_match(path: str, target: Optional[str]) -> list[str]:
    names = [os.path.basename(path).lower()]
    if target:
        names.append(os.path.basename(target).lower())
    return names


def _program_name(target: str, ext: str) -> Optional[str]:
    """目标为程序时返回其可执行名（小写），否则 None。"""
    if ext in _PROGRAM_EXTS:
        return os.path.basename(target).lower()
    return None


# ---- 匹配引擎 ----

def match_rules(file_path: str, rule_ids: Iterable[str]) -> Set[str]:
    """
    返回文件命中的所有规则 ID 集合。

    - 类型规则：真实文件按扩展名；.lnk 按目标扩展名 / 目标程序名 / 目标路径
    - 关键字规则（kw:）：文件名（或 .lnk 目标名）包含关键字
    - 程序名规则（prog:）：.lnk 目标程序名包含指定文本
    """
    hit: Set[str] = set()
    is_lnk = file_path.lower().endswith(".lnk")

    target: Optional[str] = None
    if is_lnk:
        target = resolve_shortcut_target(file_path)

    target_lower = target.lower() if target else ""

    ext: Optional[str] = None
    prog_name: Optional[str] = None
    if is_lnk:
        if target:
            ext = os.path.splitext(target)[1].lower()
            prog_name = _program_name(target, ext)
        else:
            ext = ".lnk"  # 解析失败降级，类型规则不命中
    else:
        ext = os.path.splitext(file_path)[1].lower()

    names = _file_names_for_match(file_path, target)
    # 程序型 .lnk（目标为 .exe 等）：不做扩展名匹配，避免 installer 等
    # exts 含可执行后缀的规则把"已安装程序的快捷方式"误判成安装包。
    is_prog_target = prog_name is not None

    for rule_id in rule_ids:
        if rule_id.startswith(EXTENSION_PREFIX):
            suffix = rule_id[len(EXTENSION_PREFIX):].strip().lstrip(".").casefold()
            if suffix and f".{suffix}" == ext and not is_prog_target:
                hit.add(rule_id)
            continue
        if is_keyword_rule(rule_id):
            kw = keyword_text(rule_id).lower()
            if kw and any(kw in name for name in names):
                hit.add(rule_id)
            continue
        if is_prog_rule(rule_id):
            prog = prog_text(rule_id).lower()
            if prog and prog_name and prog in prog_name:
                hit.add(rule_id)
            continue

        rule = TYPE_RULES.get(rule_id)
        if not rule:
            continue
        _label, exts, progs, path_kws = rule
        if ext and ext in exts and not is_prog_target:
            hit.add(rule_id)
        elif prog_name and any(p in prog_name for p in progs):
            hit.add(rule_id)
        elif target_lower and any(kw in target_lower for kw in path_kws):
            hit.add(rule_id)

    return hit