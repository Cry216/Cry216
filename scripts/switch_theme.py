"""Activate a named profile theme from themes/<name>/ and emit snake config for GitHub Actions."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
THEMES_DIR = ROOT_DIR / "themes"
ASSETS_DIR = ROOT_DIR / "assets"
ACTIVE_THEME_FILE = ROOT_DIR / "active_theme.txt"


def list_themes() -> list[str]:
    if not THEMES_DIR.is_dir():
        return []
    return sorted(
        p.name for p in THEMES_DIR.iterdir()
        if p.is_dir() and (p / "theme.json").is_file()
    )


def get_active_theme() -> str:
    if ACTIVE_THEME_FILE.is_file():
        name = ACTIVE_THEME_FILE.read_text(encoding="utf-8").strip()
        if name in list_themes():
            return name
    return "cc-geass"


def load_theme_json(theme_name: str) -> dict:
    available = list_themes()
    if theme_name not in available:
        raise ValueError(f"Unknown theme {theme_name!r}; available: {available}")
    return json.loads((THEMES_DIR / theme_name / "theme.json").read_text(encoding="utf-8"))


def activate_theme(theme_name: str) -> dict:
    spec = load_theme_json(theme_name)
    theme_dir = THEMES_DIR / theme_name
    theme_readme = theme_dir / "README.md"
    theme_assets = theme_dir / "assets"
    if not theme_readme.is_file() or not theme_assets.is_dir():
        raise FileNotFoundError(f"Theme {theme_name!r} is missing README.md or assets/")

    # Copy README.md and replace assets cleanly with selected theme's assets
    shutil.copy2(theme_readme, ROOT_DIR / "README.md")
    if ASSETS_DIR.exists():
        shutil.rmtree(ASSETS_DIR)
    shutil.copytree(theme_assets, ASSETS_DIR)
    ACTIVE_THEME_FILE.write_text(f"{theme_name}\n", encoding="utf-8", newline="\n")
    return spec


def write_github_outputs(spec: dict) -> None:
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if not gh_out:
        return
    with open(gh_out, "a", encoding="utf-8") as fp:
        fp.write(f"theme_id={spec['id']}\n")
        fp.write(f"snake_light={spec['snake_light']}\n")
        fp.write(f"snake_dark={spec['snake_dark']}\n")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "--print-outputs":
        spec = load_theme_json(get_active_theme())
        write_github_outputs(spec)
        print(f"Active theme: {spec['id']}")
        return 0

    target = (args[0] if args else os.environ.get("TARGET_THEME", "")).strip()
    if not target:
        print(f"Usage: switch_theme.py <{'|'.join(list_themes())}>", file=sys.stderr)
        return 1

    spec = activate_theme(target)
    write_github_outputs(spec)
    print(f"Switched active profile theme to: {spec['id']} ({spec['name']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
