"""Check or stage a local copy of the paper companion. Standard library only."""
from pathlib import Path
import argparse, csv, hashlib, zipfile, io, shutil, subprocess, sys

HERE = Path(__file__).resolve().parent
MANIFEST = "40b411eef4b7809c665b0209dc95c5a1f2e31fe2046cb2645ea4356777357880"

def read_manifest(raw):
    if hashlib.sha256(raw).hexdigest() != MANIFEST:
        raise ValueError("Use the V43 public distribution or its restored folder.")
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))

def verify_entry(b, row):
    if len(b) != int(row["bytes"]) or hashlib.sha256(b).hexdigest() != row["sha256"]:
        raise ValueError("Different payload: " + row["path"])

def stage(src, destination):
    if destination.exists():
        raise FileExistsError("Choose a new directory outside the source tree.")
    if destination.resolve().is_relative_to(HERE) or (src.is_dir() and destination.resolve().is_relative_to(src.resolve())):
        raise ValueError("Use a separate working directory.")
    if src.is_dir():
        reader = lambda n: (src / n).read_bytes()
        z = None
    else:
        z = zipfile.ZipFile(src)
        reader = z.read
    try:
        manifest = reader("manifest.csv")
        rows = read_manifest(manifest)
        payload = {}
        for row in rows:
            n = row["path"]
            b = reader(n)
            verify_entry(b, row)
            script = HERE / "src" / n
            if script.is_file():
                sb = script.read_bytes()
                if sb.replace(b"\r\n", b"\n") != b.replace(b"\r\n", b"\n"):
                    raise ValueError("Repository copy differs: " + n)
                if sb == b:
                    b = sb
            payload[n] = b
    finally:
        if z is not None:
            z.close()
    destination.mkdir(parents=True, exist_ok=False)
    payload["manifest.csv"] = manifest
    for n,b in payload.items():
        p = destination / n
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(b)
    print("Verified and staged the V43 companion. The base release was not modified.", flush=True)
    subprocess.run([sys.executable, "-B", "reproduce_v27.py", "--verify-only"], cwd=destination, check=True)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="Supplementary_Data_V43.zip or its restored root")
    p.add_argument("--out", type=Path, required=True, help="A new folder for a local, verified working copy")
    args = p.parse_args()
    stage(args.source, args.out)
