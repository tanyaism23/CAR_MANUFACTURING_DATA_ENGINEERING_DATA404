"""Create a safe, reproducible AutoPulse360 source handoff archive."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "AutoPulse360.zip"
INCLUDE_DIRS = (
    ".github",
    "analytics",
    "architecture",
    "config",
    "data",
    "docs",
    "etl",
    "infrastructure",
    "ingestion",
    "orchestration",
    "reports",
    "scripts",
    "tests",
    "warehouse",
)
INCLUDE_FILES = (
    ".env.example",
    ".gitattributes",
    ".gitignore",
    "Makefile",
    "README.md",
    "pytest.ini",
    "requirements.txt",
)
EXCLUDED_PARTS = {
    ".aws",
    ".build",
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    ".terraform",
    ".venv",
    "__pycache__",
    "live",
    "node_modules",
    "venv",
}
EXCLUDED_SUFFIXES = {".key", ".pem", ".tfstate", ".tfplan", ".zip", ".log"}
EXCLUDED_NAMES = {"terraform.tfstate", "terraform.tfstate.backup", "crash.log"}


def safe(relative: Path) -> bool:
    if any(part in EXCLUDED_PARTS for part in relative.parts):
        return False
    if relative.name in EXCLUDED_NAMES:
        return False
    if relative.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    if relative.name.startswith(".env") and relative.name != ".env.example":
        return False
    if relative.suffix.lower() in {".tfvars", ".tfvars.json"}:
        return False
    return True


def build() -> Path:
    paths = {ROOT / name for name in INCLUDE_FILES if (ROOT / name).is_file()}
    for folder in INCLUDE_DIRS:
        base = ROOT / folder
        if base.exists():
            paths.update(path for path in base.rglob("*") if path.is_file())

    with ZipFile(ARCHIVE, "w", compression=ZIP_DEFLATED, compresslevel=8) as archive:
        for path in sorted(paths):
            relative = path.relative_to(ROOT)
            if safe(relative):
                archive.write(path, Path("AutoPulse360") / relative)
    return ARCHIVE


if __name__ == "__main__":
    print(build())
