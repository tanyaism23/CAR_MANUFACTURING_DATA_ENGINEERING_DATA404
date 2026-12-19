"""Stable Lambda/Glue dependencies. No credentials, Terraform state or local cache."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def build():
    root = Path(".build")
    root.mkdir(exist_ok=True)
    with ZipFile(root / "pipeline.zip", "w") as z:
        for folder in ("etl", "ingestion", "orchestration", "warehouse"):
            for p in sorted(Path(folder).glob("*")):
                if p.suffix in (".py", ".sql"):
                    z.writestr(
                        ZipInfo(p.as_posix()),
                        p.read_bytes(),
                        compress_type=ZIP_DEFLATED,
                    )
        z.writestr(
            ZipInfo("etl/sources.json"),
            Path("config/sources.json").read_bytes(),
            compress_type=ZIP_DEFLATED,
        )


if __name__ == "__main__":
    build()
