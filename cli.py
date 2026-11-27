from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from core import check_file, seal_file


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="document_sealing", description="TrustIQX Document Sealing CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    seal_parser = subparsers.add_parser("seal", help="Seal a file and create a .seal record")
    seal_parser.add_argument("file", help="Path to the file to seal")
    seal_parser.add_argument("--by", dest="sealed_by", default=None, help="Who sealed the document")
    seal_parser.add_argument("--out", dest="output_path", default=None, help="Custom path for .seal record")

    check_parser = subparsers.add_parser("check", help="Check a copy against a .seal record")
    check_parser.add_argument("copy_file", help="Path to the copy file")
    check_parser.add_argument("seal_file", help="Path to the .seal record")

    args = parser.parse_args(argv)

    try:
        if args.command == "seal":
            out_path, record = seal_file(
                args.file,
                output_seal_path=args.output_path,
                sealed_by=args.sealed_by,
            )
            print(f"SEALED: {args.file}")
            print(f"SEAL RECORD: {out_path}")
            print(f"SEAL: {record['seal']}")
            return 0

        if args.command == "check":
            result = check_file(args.copy_file, args.seal_file)
            if result["status"] == "UNMODIFIED":
                print("UNMODIFIED")
                return 0

            print("MODIFIED")
            print(
                f"Length: {result['length_relation']} "
                f"(original {result['expected_file_size']} bytes, copy {result['actual_file_size']} bytes)"
            )
            for item in result["changed_blocks"]:  # type: ignore[attr-defined]
                print(
                    f"  Block {item['block_number']} | positions {item['position_range']} | {item['reason']}"
                )
            return 1

    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"Error: Invalid seal record file: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())