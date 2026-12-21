"""Download the sample payer forms listed in samples/forms/sources.json and write manifest.json.

Run with `make forms`. The PDFs are git-ignored (public payer documents used only for internal testing), so
this script is how a fresh checkout gets them back. Existing files are kept unless --refresh is given.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.pdf.kind import inspect_pdf  # noqa: E402

USER_AGENT = "Mozilla/5.0 (compatible; sample-form-fetcher)"
MAX_BYTES = 25 * 1024 * 1024


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("file is larger than 25 MB")
    if not data.startswith(b"%PDF-"):
        raise ValueError("response is not a PDF")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=Path(__file__).resolve().parents[2] / "samples" / "forms")
    parser.add_argument("--refresh", action="store_true", help="download again even if the file exists")
    args = parser.parse_args()

    sources = json.loads((args.dir / "sources.json").read_text())
    pdf_dir = args.dir / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = args.dir / "manifest.json"
    previous = {e["id"]: e for e in json.loads(manifest_path.read_text())} if manifest_path.exists() else {}

    manifest, failures = [], 0
    for source in sources:
        path = pdf_dir / f"{source['id']}.pdf"
        retrieved = previous.get(source["id"], {}).get("retrieved")
        try:
            if args.refresh or not path.exists():
                path.write_bytes(download(source["url"]))
                retrieved = date.today().isoformat()
            data = path.read_bytes()
            info = inspect_pdf(data)
        except Exception as exc:  # report and keep going: payer sites move files around
            failures += 1
            print(f"FAILED  {source['id']}: {exc}")
            continue

        manifest.append(
            {
                **source,
                "file": f"pdfs/{path.name}",
                "retrieved": retrieved or date.today().isoformat(),
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
                "kind": info.kind.value,
                "pages": info.pages,
                "encrypted": info.encrypted,
                "widgets": info.widget_count,
                "field_types": info.field_types,
            }
        )
        print(f"{info.kind.value:9} {info.pages:>2}p {info.widget_count:>4} fields  {source['id']}")

    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"\nWrote {manifest_path} ({len(manifest)} forms, {failures} failed)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
