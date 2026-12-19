"""Build the small Lambda deployment archive for the Bronze file checker."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / ".build" / "file_check.zip"
FILES = (
    Path("pipeline/__init__.py"),
    Path("pipeline/file_check/__init__.py"),
    Path("pipeline/file_check/handler.py"),
    Path("pipeline/file_check/expected_schemas.json"),
)


def build() -> Path:
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(ARCHIVE, "w", compression=ZIP_DEFLATED, compresslevel=8) as archive:
        for relative in FILES:
            archive.write(ROOT / relative, relative.as_posix())
    return ARCHIVE


if __name__ == "__main__":
    print(build())
