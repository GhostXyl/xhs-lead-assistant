import hashlib
import sys
import tarfile
from pathlib import Path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    root = Path(sys.argv[1])
    write_manifest = "--write-manifest" in sys.argv
    if write_manifest:
        files = [root / "database.dump", root / "evidence.tar", root / "env.example", root / "migration.txt"]
        lines = [f"{digest(path)}  {path.name}" for path in files]
        (root / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return 0
    for line in (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        if digest(root / name) != expected:
            raise SystemExit(f"Backup checksum mismatch: {name}")
    with tarfile.open(root / "evidence.tar") as archive:
        for member in archive.getmembers():
            if member.name.startswith("/") or ".." in Path(member.name).parts:
                raise SystemExit("Unsafe backup archive path")
    return 0


if __name__ == "__main__":
    sys.exit(main())
