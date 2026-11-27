import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO, Dict, List, Optional, Tuple

BLOCK_SIZE = 65536  # 64 KB


def iter_blocks_from_stream(stream: BinaryIO, block_size: int = BLOCK_SIZE):
    """Yield (block_index_1based, start_byte, end_byte, chunk_bytes) from a binary stream."""
    index = 1
    offset = 0
    while True:
        chunk = stream.read(block_size)
        if not chunk:
            break
        start = offset
        end = offset + len(chunk) - 1
        yield index, start, end, chunk
        offset += len(chunk)
        index += 1


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_block_fingerprints_from_stream(
    stream: BinaryIO, block_size: int = BLOCK_SIZE
) -> Tuple[int, List[Dict]]:
    """Compute file size and per-block SHA-256 fingerprints without loading whole file."""
    fingerprints: List[Dict] = []
    total_size = 0

    for block_num, start_byte, end_byte, chunk in iter_blocks_from_stream(stream, block_size):
        total_size += len(chunk)
        fingerprints.append(
            {
                "block": block_num,
                "start_byte": start_byte,
                "end_byte": end_byte,
                "sha256": sha256_bytes(chunk),
            }
        )

    if total_size == 0:
        fingerprints.append(
            {
                "block": 1,
                "start_byte": 0,
                "end_byte": 0,
                "sha256": sha256_bytes(b""),
            }
        )

    return total_size, fingerprints


def build_seal_from_hashes(hashes: List[str]) -> str:
    """
    Combine hashes pair-by-pair up to a single root seal.
    If a level has an odd number of hashes, duplicate the last hash to pair it.
    """
    if not hashes:
        return sha256_bytes(b"")

    current_level = list(hashes)
    while len(current_level) > 1:
        if len(current_level) % 2 == 1:
            current_level.append(current_level[-1])

        next_level: List[str] = []
        for i in range(0, len(current_level), 2):
            combined = f"{current_level[i]}:{current_level[i + 1]}".encode("utf-8")
            next_level.append(sha256_bytes(combined))
        current_level = next_level

    return current_level[0]


def create_seal_record_from_stream(
    stream: BinaryIO,
    sealed_by: str = "Afaque Ahmed Solangi",
    block_size: int = BLOCK_SIZE,
) -> Dict:
    file_size, block_entries = compute_block_fingerprints_from_stream(stream, block_size)
    block_hashes = [entry["sha256"] for entry in block_entries]
    seal = build_seal_from_hashes(block_hashes)

    return {
        "version": 1,
        "algorithm": "SHA-256-Merkle-64KB",
        "seal": seal,
        "block_size": block_size,
        "file_size": file_size,
        "sealed_at": datetime.now(timezone.utc).isoformat(),
        "sealed_by": sealed_by,
        "blocks": block_entries,
    }


def seal_file(
    input_path: str,
    output_seal_path: Optional[str] = None,
    sealed_by: str = "Afaque Ahmed Solangi",
    block_size: int = BLOCK_SIZE,
) -> Tuple[Dict, str]:
    src = Path(input_path)
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"File not found: {input_path}")

    out_path = Path(output_seal_path) if output_seal_path else Path(f"{src}.seal")

    with src.open("rb") as f:
        record = create_seal_record_from_stream(f, sealed_by=sealed_by, block_size=block_size)

    with out_path.open("w", encoding="utf-8") as out_f:
        json.dump(record, out_f, indent=2)

    return record, str(out_path)


def check_stream_against_record(stream: BinaryIO, seal_record: Dict) -> Dict:
    block_size = int(seal_record.get("block_size", BLOCK_SIZE))
    expected_seal = seal_record["seal"]
    expected_blocks: List[Dict] = seal_record.get("blocks", [])
    expected_size = int(seal_record.get("file_size", 0))

    actual_size, actual_blocks = compute_block_fingerprints_from_stream(stream, block_size)
    actual_seal = build_seal_from_hashes([b["sha256"] for b in actual_blocks])

    if actual_seal == expected_seal and actual_size == expected_size:
        return {
            "status": "UNMODIFIED",
            "seal": actual_seal,
            "file_size": actual_size,
            "differences": [],
        }

    differences: List[Dict] = []
    max_len = max(len(expected_blocks), len(actual_blocks))

    for idx in range(max_len):
        exp = expected_blocks[idx] if idx < len(expected_blocks) else None
        act = actual_blocks[idx] if idx < len(actual_blocks) else None

        if exp is not None and act is not None:
            if exp["sha256"] != act["sha256"]:
                differences.append(
                    {
                        "block": exp["block"],
                        "start_byte": exp["start_byte"],
                        "end_byte": exp["end_byte"],
                        "reason": "content_changed",
                    }
                )
        elif act is not None and exp is None:
            differences.append(
                {
                    "block": act["block"],
                    "start_byte": act["start_byte"],
                    "end_byte": act["end_byte"],
                    "reason": "extra_block_in_copy",
                }
            )
        elif exp is not None and act is None:
            differences.append(
                {
                    "block": exp["block"],
                    "start_byte": exp["start_byte"],
                    "end_byte": exp["end_byte"],
                    "reason": "missing_block_in_copy",
                }
            )

    return {
        "status": "MODIFIED",
        "expected_seal": expected_seal,
        "actual_seal": actual_seal,
        "expected_file_size": expected_size,
        "actual_file_size": actual_size,
        "differences": differences,
    }


def check_file(copy_path: str, seal_record_path: str) -> Dict:
    copy_file = Path(copy_path)
    seal_file_path = Path(seal_record_path)

    if not copy_file.exists() or not copy_file.is_file():
        raise FileNotFoundError(f"Copy file not found: {copy_path}")
    if not seal_file_path.exists() or not seal_file_path.is_file():
        raise FileNotFoundError(f"Seal record not found: {seal_record_path}")

    with seal_file_path.open("r", encoding="utf-8") as sf:
        record = json.load(sf)

    with copy_file.open("rb") as cf:
        return check_stream_against_record(cf, record)


def format_check_report(result: Dict) -> str:
    if result["status"] == "UNMODIFIED":
        return f"UNMODIFIED (Seal: {result['seal']}, Size: {result['file_size']} bytes)"

    lines = [
        "MODIFIED",
        f"Expected Size: {result['expected_file_size']} bytes | Actual Size: {result['actual_file_size']} bytes",
        "Changed/Differing Blocks:",
    ]
    for diff in result["differences"]:
        lines.append(
            f"  - Block {diff['block']} | Bytes {diff['start_byte']}..{diff['end_byte']} | {diff['reason']}"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="TrustIQX Document Sealing Tool")
    subparsers = parser.add_subparsers(dest="command", required=True)

    seal_parser = subparsers.add_parser("seal", help="Seal a file")
    seal_parser.add_argument("file", help="Path to file to seal")
    seal_parser.add_argument("--out", help="Output .seal file path", default=None)
    seal_parser.add_argument(
        "--by", help="Author/entity sealing the document", default="Afaque Ahmed Solangi"
    )

    check_parser = subparsers.add_parser("check", help="Check a copy against a .seal record")
    check_parser.add_argument("copy_file", help="Path to copy file")
    check_parser.add_argument("seal_record", help="Path to .seal JSON record")

    args = parser.parse_args()

    if args.command == "seal":
        record, out_path = seal_file(args.file, output_seal_path=args.out, sealed_by=args.by)
        print(f"SEALED -> {out_path}")
        print(f"Seal: {record['seal']} | Blocks: {len(record['blocks'])} | Size: {record['file_size']} bytes")
    elif args.command == "check":
        res = check_file(args.copy_file, args.seal_record)
        print(format_check_report(res))


if __name__ == "__main__":
    main()