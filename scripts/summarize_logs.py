"""Generate a compact, read-only diagnostic summary for app.log."""

from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path


LOG_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) "
    r"\[(?P<level>[A-Z]+)\] "
    r"(?:\[run=(?P<run_id>[0-9a-f]+)\] )?"
    r"(?P<logger>[^:]+): (?P<message>.*)$"
)


def summarize(path: Path) -> dict:
    levels = Counter()
    runs = Counter()
    malformed = 0
    first_timestamp = None
    last_timestamp = None
    last_start = None
    last_exit = None

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = LOG_PATTERN.match(line)
        if not match:
            malformed += 1
            continue
        data = match.groupdict()
        timestamp = data["timestamp"]
        first_timestamp = first_timestamp or timestamp
        last_timestamp = timestamp
        levels[data["level"]] += 1
        runs[data["run_id"] or "legacy"] += 1
        message = data["message"]
        if "DesktopFoldBox" in message and "启动" in message:
            last_start = timestamp
        if "app quit requested" in message:
            last_exit = timestamp

    return {
        "path": str(path),
        "first_timestamp": first_timestamp,
        "last_timestamp": last_timestamp,
        "last_start": last_start,
        "last_exit": last_exit,
        "levels": dict(levels),
        "runs": dict(runs),
        "malformed": malformed,
    }


def format_summary(summary: dict) -> str:
    levels = summary["levels"]
    return "\n".join(
        [
            f"日志文件: {summary['path']}",
            f"时间范围: {summary['first_timestamp'] or '无'} ~ "
            f"{summary['last_timestamp'] or '无'}",
            f"最近启动: {summary['last_start'] or '未识别'}",
            f"最近退出: {summary['last_exit'] or '未识别'}",
            f"会话: {summary['runs'] or {'无': 0}}",
            "级别: " + ", ".join(
                f"{level}={levels.get(level, 0)}"
                for level in ("ERROR", "WARNING", "INFO", "DEBUG")
            ),
            f"格式异常行: {summary['malformed']}",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "logs" / "app.log",
    )
    args = parser.parse_args()
    if not args.path.is_file():
        parser.error(f"日志文件不存在: {args.path}")
    print(format_summary(summarize(args.path)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())