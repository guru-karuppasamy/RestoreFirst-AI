"""Fetch the original IFI-Impacts v3 inventory from the published source."""
import hashlib
import pathlib
import sys
import urllib.request

URL = "https://zenodo.org/records/11275211/files/India_Flood_Inventory_v3.csv?download=1"
RECORD = "https://zenodo.org/records/11275211"
CHECKSUM = "fea75a9ff9eba8fb328eaddfacd21d67"
DEST = pathlib.Path(__file__).resolve().parent / "data" / "historical" / "India_Flood_Inventory_v3.csv"

def checksum(path):
    return hashlib.md5(path.read_bytes()).hexdigest()

def main():
    DEST.parent.mkdir(parents=True, exist_ok=True)
    if DEST.exists():
        if checksum(DEST) != CHECKSUM:
            print(f"Existing file does not match the published checksum: {DEST}", file=sys.stderr)
            return 1
        print("Dataset verified.")
        return 0
    temp = DEST.with_suffix(".part")
    try:
        print("Downloading IFI-Impacts v3 inventory from Zenodo...")
        req = urllib.request.Request(URL, headers={"User-Agent": "RestoreFirst-AI/4.0"})
        with urllib.request.urlopen(req, timeout=45) as response, temp.open("wb") as out:
            total = 0
            for chunk in iter(lambda: response.read(65536), b""):
                total += len(chunk)
                if total > 2_000_000:
                    raise ValueError("Unexpectedly large download.")
                out.write(chunk)
        if checksum(temp) != CHECKSUM:
            raise ValueError("Downloaded file does not match the published checksum.")
        temp.replace(DEST)
        print(f"Dataset verified and saved to {DEST}")
        return 0
    except (OSError, ValueError) as error:
        print(f"Download failed: {error}\nDownload India_Flood_Inventory_v3.csv manually from {RECORD} and save it to {DEST}.", file=sys.stderr)
        return 1
    finally:
        temp.unlink(missing_ok=True)

if __name__ == "__main__":
    sys.exit(main())
