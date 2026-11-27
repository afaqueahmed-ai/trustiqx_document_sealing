from __future__ import annotations

from datetime import datetime, timezone
import getpass
import hashlib
import json
from pathlib import Path
from typing import BinaryIO, Dict, Iterator, List, Optional, Tuple

BLOCK_SIZE: int = 64 * 1024  # 64 KB = 65536 bytes


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_stream_blocks(stream: BinaryIO, block_size: int = BLOCK_SIZE) -> Iterator[Tuple[int, int, bytes]]:
    """
    STEP 1: Yields (block_number_1_based, start_byte_offset, block_bytes)
    without loading the entire file into memory.
    """
    block_num = 0
    offset = 0
    while True:
        chunk = stream.read(block_size)
        if not chunk:
            break
        block_num += 1
        start_pos = offset
        offset += len(chunk)
        yield block_num, start_pos, chunk


def read_blocks(file_path: str | Path, block_size: int = BLOCK_SIZE) -> Iterator[Tuple[int, int, bytes]]:
    """STEP 1: Reads any file on disk in fixed 64 KB blocks."""
    path = Path(file_path)
    with path.open("rb") as f:
        yield from read_stream_blocks(f, block_size=block_size)


def compute_block_fingerprints_from_stream(
    stream: BinaryIO, block_size: int = BLOCK_SIZE
) -> Tuple[List[str], int]:
    """
    STEP 2: Works out the SHA-256 fingerprint for each block as it is read.
    Returns (block_fingerprints, total_file_size_in_bytes).
    """
    fingerprints: List[str] = []
    total_size = 0
    for _, _, chunk_bytes in read_stream_blocks(stream, block_size=block_size):
        total_size += len(chunk_bytes)
        fingerprints.append(sha256_bytes(chunk_bytes))
    return fingerprints, total_size


def compute_block_fingerprints(file_path: str | Path, block_size: int = BLOCK_SIZE) -> Tuple[List[str], int]:
    path = Path(file_path)
    with path.open("rb") as f:
        return compute_block_fingerprints_from_stream(f, block_size=block_size)


def build_seal_from_fingerprints(block_fingerprints: List[str]) -> str:
    """
    STEP 3: Joins fingerprints in pairs and fingerprints each pair.
    Repeats until one fingerprint is left (that one is the seal).
    Odd count rule: if a level has an odd number of items, duplicate the last one
    so every item has a pair.
    """
    if not block_fingerprints:
        return hashlib.sha256(b"").hexdigest()

    current_level = list(block_fingerprints)
    while len(current_level) > 1:
        if len(current_level) % 2 == 1:
            current_level.append(current_level[-1])

        next_level: List[str] = []
        for i in range(0, len(current_level), 2):
            pair_hash = sha256_bytes(f"{current_level[i]}:{current_level[i + 1]}".encode("utf-8"))
            next_level.append(pair_hash)
        current_level = next_level

    return current_level[0]


def create_seal_record(
    block_fingerprints: List[str],
    file_size: int,
    block_size: int = BLOCK_SIZE,
    sealed_by: Optional[str] = None,
    sealed_at: Optional[str] = None,
) -> Dict[str, object]:
    """
    STEP 4: Creates the seal record containing:
    seal, block_fingerprints, block_size, file_size, sealed_at (when), sealed_by (by whom).
    Never includes file content.
    """
    seal = build_seal_from_fingerprints(block_fingerprints)
    return {
        "seal": seal,
        "block_fingerprints": block_fingerprints,
        "block_size": block_size,
        "file_size": file_size,
        "sealed_at": sealed_at or datetime.now(timezone.utc).isoformat(),
        "sealed_by": sealed_by or getpass.getuser(),
    }


def seal_file(
    file_path: str | Path,
    output_seal_path: Optional[str | Path] = None,
    sealed_by: Optional[str] = None,
    block_size: int = BLOCK_SIZE,
) -> Tuple[Path, Dict[str, object]]:
    """Seals a file on disk and writes `<filename>.seal`."""
    src = Path(file_path)
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"File not found: {src}")

    fingerprints, total_size = compute_block_fingerprints(src, block_size=block_size)
    record = create_seal_record(
        block_fingerprints=fingerprints,
        file_size=total_size,
        block_size=block_size,
        sealed_by=sealed_by,
    )

    dest = Path(output_seal_path) if output_seal_path else Path(f"{src}.seal")
    dest.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return dest, record


def seal_stream(
    stream: BinaryIO,
    sealed_by: Optional[str] = None,
    block_size: int = BLOCK_SIZE,
) -> Dict[str, object]:
    """Seals a binary stream without saving the document to disk."""
    fingerprints, total_size = compute_block_fingerprints_from_stream(stream, block_size=block_size)
    return create_seal_record(
        block_fingerprints=fingerprints,
        file_size=total_size,
        block_size=block_size,
        sealed_by=sealed_by,
    )


def compare_against_record_from_stream(
    stream: BinaryIO,
    seal_record: Dict[str, object],
) -> Dict[str, object]:
    """
    STEP 5: Compares a copy against a seal record.
    Returns UNMODIFIED or MODIFIED with block numbers and byte positions,
    including when the copy is longer or shorter.
    """
    expected_seal = str(seal_record["seal"])
    expected_blocks: List[str] = list(seal_record["block_fingerprints"])  # type: ignore[arg-type]
    block_size = int(seal_record["block_size"])  # type: ignore[arg-type]
    expected_size = int(seal_record["file_size"])  # type: ignore[arg-type]

    actual_blocks, actual_size = compute_block_fingerprints_from_stream(stream, block_size=block_size)
    actual_seal = build_seal_from_fingerprints(actual_blocks)

    if actual_seal == expected_seal and actual_blocks == expected_blocks and actual_size == expected_size:
        return {
            "status": "UNMODIFIED",
            "expected_file_size": expected_size,
            "actual_file_size": actual_size,
            "block_size": block_size,
            "changed_blocks": [],
        }

    max_blocks = max(len(expected_blocks), len(actual_blocks))
    changed_blocks: List[Dict[str, object]] = []

    for idx in range(max_blocks):
        block_number = idx + 1
        start_pos = idx * block_size
        exp_fp = expected_blocks[idx] if idx < len(expected_blocks) else None
        act_fp = actual_blocks[idx] if idx < len(actual_blocks) else None

        if exp_fp != act_fp:
            if exp_fp is None:
                reason = "extra_block_in_copy"
                end_pos = min(actual_size, (idx + 1) * block_size)
            elif act_fp is None:
                reason = "missing_block_in_copy"
                end_pos = min(expected_size, (idx + 1) * block_size)
            else:
                reason = "content_modified"
                end_pos = min(max(expected_size, actual_size), (idx + 1) * block_size)

            changed_blocks.append(
                {
                    "block_number": block_number,
                    "start_position": start_pos,
                    "end_position": end_pos,
                    "position_range": f"{start_pos}..{max(start_pos, end_pos - 1)}" if end_pos > start_pos else f"{start_pos}",
                    "reason": reason,
                    "expected_fingerprint": exp_fp,
                    "actual_fingerprint": act_fp,
                }
            )

    if actual_size > expected_size:
        length_relation = "copy_is_longer"
    elif actual_size < expected_size:
        length_relation = "copy_is_shorter"
    else:
        length_relation = "same_length"

    return {
        "status": "MODIFIED",
        "length_relation": length_relation,
        "expected_file_size": expected_size,
        "actual_file_size": actual_size,
        "block_size": block_size,
        "changed_blocks": changed_blocks,
    }


def check_file(copy_path: str | Path, seal_record_path: str | Path) -> Dict[str, object]:
    copy_file = Path(copy_path)
    record_file = Path(seal_record_path)

    if not copy_file.exists() or not copy_file.is_file():
        raise FileNotFoundError(f"Copy file not found: {copy_file}")
    if not record_file.exists() or not record_file.is_file():
        raise FileNotFoundError(f"Seal record not found: {record_file}")

    seal_record = json.loads(record_file.read_text(encoding="utf-8"))
    with copy_file.open("rb") as f:
        return compare_against_record_from_stream(f, seal_record)