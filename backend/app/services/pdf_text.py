"""Bounded, non-interactive text extraction in a short-lived subprocess."""

import io
import sys


def main():
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
        resource.setrlimit(resource.RLIMIT_AS, (384 << 20, 384 << 20))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(sys.stdin.buffer.read(25 << 20)))
    if reader.is_encrypted:
        raise SystemExit(2)
    output = []
    for number, page in enumerate(reader.pages, 1):
        if number > 12:
            break
        text = " ".join((page.extract_text() or "").split())
        if text:
            output.append(f"[Page {number}] {text[:2400]}")
        if sum(map(len, output)) >= 2400:
            break
    sys.stdout.buffer.write(" ".join(output)[:2400].encode("utf-8"))


if __name__ == "__main__":
    main()
