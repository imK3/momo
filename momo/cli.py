"""CLI entry point.

Commands:
  momo progress             # 今日完成进度
  momo today                # 今日单词 + 成熟度
  momo weak [--limit N]     # 最薄弱的 N 个词
  momo stuck                # 顽固词 (STICKING)
  momo session [--limit N]  # 给 Claude 的对话简报 (Markdown)

Pass --json to any list command for machine-readable output.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from datetime import datetime

from momo.client import MaimemoClient
from momo.study import WordSnapshot, snapshot_today, stuck, weakest


def _load_env_file(path: str = ".env") -> None:
    """Tiny .env loader so users don't need python-dotenv."""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                value = value.strip().strip('"').strip("'")
                os.environ.setdefault(key.strip(), value)
    except FileNotFoundError:
        pass


def _jsonable(obj: object) -> object:
    if isinstance(obj, datetime):
        return obj.isoformat()
    return obj


def _print_json(rows: list[WordSnapshot]) -> None:
    payload = [asdict(r) for r in rows]
    print(json.dumps(payload, default=_jsonable, ensure_ascii=False, indent=2))


def _print_table(rows: list[WordSnapshot]) -> None:
    if not rows:
        print("(no words)")
        return
    header = f"{'word':<20} {'mat':>5}  {'band':<10} {'cnt':>3}  {'last':<22} tags"
    print(header)
    print("-" * len(header))
    for r in rows:
        last = r.last_response or "-"
        tags = ",".join(r.tags) if r.tags else "-"
        print(
            f"{r.spelling:<20} {r.maturity:>5.2f}  {r.band:<10} "
            f"{r.study_count:>3}  {last:<22} {tags}"
        )


def _emit(rows: list[WordSnapshot], as_json: bool) -> None:
    (_print_json if as_json else _print_table)(rows)


def cmd_progress(args: argparse.Namespace, client: MaimemoClient) -> None:
    p = client.progress()
    print(f"{p.finished}/{p.total} 词  ·  {p.study_minutes} 分钟")


def cmd_today(args: argparse.Namespace, client: MaimemoClient) -> None:
    _emit(snapshot_today(client), args.json)


def cmd_weak(args: argparse.Namespace, client: MaimemoClient) -> None:
    _emit(weakest(snapshot_today(client), limit=args.limit), args.json)


def cmd_stuck(args: argparse.Namespace, client: MaimemoClient) -> None:
    _emit(stuck(snapshot_today(client)), args.json)


def cmd_session(args: argparse.Namespace, client: MaimemoClient) -> None:
    """Markdown briefing meant to be pasted into a Claude conversation."""
    progress = client.progress()
    snaps = snapshot_today(client)
    weak = weakest(snaps, limit=args.limit)
    stuck_words = stuck(snaps)
    today = datetime.now().strftime("%Y-%m-%d")

    lines = [
        f"# 墨墨今日 · {today}",
        "",
        f"进度：{progress.finished}/{progress.total} 词，{progress.study_minutes} 分钟",
        "",
        f"## 最薄弱 {len(weak)} 词",
        "",
        "| 词 | 成熟度 | band | 复习 | 上次反馈 | 标签 |",
        "|---|---|---|---|---|---|",
    ]
    for w in weak:
        lines.append(
            f"| {w.spelling} | {w.maturity:.2f} | {w.band} | {w.study_count} | "
            f"{w.last_response or '-'} | {','.join(w.tags) or '-'} |"
        )
    if stuck_words:
        lines += ["", f"## 顽固词 ({len(stuck_words)})", ""]
        lines += [f"- {w.spelling}" for w in stuck_words]
    lines += [
        "",
        "请基于以上词，给我 3-5 段考研真题或外刊节选（注明出处），含这些词的真实用法。",
        "我会读，遇到不懂的句子或表达再追问。",
    ]
    print("\n".join(lines))


HANDLERS = {
    "progress": cmd_progress,
    "today": cmd_today,
    "weak": cmd_weak,
    "stuck": cmd_stuck,
    "session": cmd_session,
}


def _add_json_flag(p: argparse.ArgumentParser) -> None:
    p.add_argument("--json", action="store_true", help="emit JSON instead of a table")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="momo",
        description="Maimemo study companion — pull daily words and drive English practice.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("progress", help="今日学习进度")

    today_p = sub.add_parser("today", help="今日单词 + 成熟度")
    _add_json_flag(today_p)

    stuck_p = sub.add_parser("stuck", help="顽固词 (STICKING)")
    _add_json_flag(stuck_p)

    weak_p = sub.add_parser("weak", help="最薄弱的 N 个词")
    weak_p.add_argument("--limit", type=int, default=10)
    _add_json_flag(weak_p)

    session_p = sub.add_parser("session", help="给 Claude 的对话简报 (Markdown)")
    session_p.add_argument("--limit", type=int, default=10, help="weak 词数量")

    return p


def main(argv: list[str] | None = None) -> int:
    _load_env_file()
    args = build_parser().parse_args(argv)
    try:
        with MaimemoClient() as client:
            HANDLERS[args.cmd](args, client)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
