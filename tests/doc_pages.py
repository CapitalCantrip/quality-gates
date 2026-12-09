from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
GATES = ROOT / "docs/gates.md"
SKILLS_PAGE = ROOT / "docs/skills.md"
SETUP = ROOT / "docs/setup.md"
RELEASING = ROOT / "docs/releasing.md"
PAGES = [GATES, SKILLS_PAGE, SETUP, RELEASING]
FRONT_AND_PAGES = [README, *PAGES]


def text_of(path):
    return path.read_text(encoding="utf-8")
