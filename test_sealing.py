<<<<<<< HEAD
import time
from pathlib import Path

from document_sealing import BLOCK_SIZE, check_file, seal_file


def test_same_file_sealed_twice_gives_same_seal(tmp_path: Path):
    doc = tmp_path / "contract.txt"
    doc.write_text("Contract terms v1: payment due in 30 days.\n" * 500, encoding="utf-8")

    rec1, _ = seal_file(str(doc), str(tmp_path / "one.seal"), sealed_by="Afaque Ahmed Solangi")
    rec2, _ = seal_file(str(doc), str(tmp_path / "two.seal"), sealed_by="Afaque Ahmed Solangi")

    assert rec1["seal"] == rec2["seal"]
    assert rec1["blocks"] == rec2["blocks"]

    check_res = check_file(str(doc), str(tmp_path / "one.seal"))
    assert check_res["status"] == "UNMODIFIED"


def test_one_changed_char_in_100mb_file_under_3_seconds(tmp_path: Path):
    big_file = tmp_path / "large_doc.bin"
    chunk_1mb = b"A" * (1024 * 1024)

    with big_file.open("wb") as f:
        for _ in range(100):
            f.write(chunk_1mb)

    seal_path = tmp_path / "large_doc.bin.seal"
    seal_file(str(big_file), str(seal_path), sealed_by="Afaque Ahmed Solangi")

    modified_file = tmp_path / "large_doc_modified.bin"
    change_offset = 50 * 1024 * 1024 + 123
    with big_file.open("rb") as src, modified_file.open("wb") as dst:
        dst.write(src.read(change_offset))
        orig_byte = src.read(1)
        dst.write(bytes([orig_byte[0] ^ 0xFF]))
        dst.write(src.read())

    start_time = time.perf_counter()
    result = check_file(str(modified_file), str(seal_path))
    elapsed = time.perf_counter() - start_time

    expected_block = (change_offset // BLOCK_SIZE) + 1
    expected_start = (expected_block - 1) * BLOCK_SIZE
    expected_end = expected_start + BLOCK_SIZE - 1

    assert elapsed < 3.0, f"Too slow: {elapsed:.2f}s"
    assert result["status"] == "MODIFIED"
    assert len(result["differences"]) == 1
    assert result["differences"][0]["block"] == expected_block
    assert result["differences"][0]["start_byte"] == expected_start
    assert result["differences"][0]["end_byte"] == expected_end


def test_empty_and_one_byte_files(tmp_path: Path):
    empty_file = tmp_path / "empty.bin"
    empty_file.write_bytes(b"")
    empty_seal = tmp_path / "empty.seal"
    rec_empty, _ = seal_file(str(empty_file), str(empty_seal))
    assert rec_empty["file_size"] == 0
    assert check_file(str(empty_file), str(empty_seal))["status"] == "UNMODIFIED"

    one_byte_file = tmp_path / "one_byte.bin"
    one_byte_file.write_bytes(b"X")
    one_seal = tmp_path / "one_byte.seal"
    rec_one, _ = seal_file(str(one_byte_file), str(one_seal))
    assert rec_one["file_size"] == 1
    assert check_file(str(one_byte_file), str(one_seal))["status"] == "UNMODIFIED"

    altered_one = tmp_path / "one_byte_changed.bin"
    altered_one.write_bytes(b"Y")
    mod_res = check_file(str(altered_one), str(one_seal))
    assert mod_res["status"] == "MODIFIED"
    assert mod_res["differences"][0]["block"] == 1
=======
import json
from pathlib import Path
import time

from fastapi.testclient import TestClient

from api import app
from core import BLOCK_SIZE, check_file, seal_file


def test_same_file_sealed_twice_gives_same_seal(tmp_path: Path) -> None:
    doc = tmp_path / "contract.txt"
    doc.write_text("Contract amount: $50,000\nConfidential terms.", encoding="utf-8")

    _, rec1 = seal_file(doc, output_seal_path=tmp_path / "first.seal", sealed_by="Afaque")
    _, rec2 = seal_file(doc, output_seal_path=tmp_path / "second.seal", sealed_by="Afaque")

    assert rec1["seal"] == rec2["seal"]
    assert rec1["block_fingerprints"] == rec2["block_fingerprints"]
    assert "Contract amount" not in (tmp_path / "first.seal").read_text(encoding="utf-8")


def test_empty_and_one_byte_file(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty.bin"
    empty_file.write_bytes(b"")
    seal_empty, _ = seal_file(empty_file)
    assert check_file(empty_file, seal_empty)["status"] == "UNMODIFIED"

    one_byte = tmp_path / "one_byte.bin"
    one_byte.write_bytes(b"X")
    seal_one, _ = seal_file(one_byte)
    assert check_file(one_byte, seal_one)["status"] == "UNMODIFIED"

    modified_one = tmp_path / "one_byte_changed.bin"
    modified_one.write_bytes(b"Y")
    diff = check_file(modified_one, seal_one)
    assert diff["status"] == "MODIFIED"
    assert diff["changed_blocks"][0]["block_number"] == 1
    assert diff["changed_blocks"][0]["start_position"] == 0


def test_one_changed_character_in_100mb_under_3_seconds(tmp_path: Path) -> None:
    big_file = tmp_path / "hundred_mb.bin"
    size_100mb = 100 * 1024 * 1024
    block = b"A" * BLOCK_SIZE

    with big_file.open("wb") as f:
        written = 0
        while written < size_100mb:
            n = min(BLOCK_SIZE, size_100mb - written)
            f.write(block[:n])
            written += n

    seal_path, _ = seal_file(big_file, sealed_by="Afaque")

    change_pos = (500 * BLOCK_SIZE) + 77
    copy_file = tmp_path / "hundred_mb_copy.bin"
    copy_file.write_bytes(big_file.read_bytes())
    with copy_file.open("r+b") as f:
        f.seek(change_pos)
        f.write(b"Z")

    t0 = time.perf_counter()
    res = check_file(copy_file, seal_path)
    elapsed = time.perf_counter() - t0

    assert elapsed < 3.0, f"Took {elapsed:.2f}s (must be < 3s)"
    assert res["status"] == "MODIFIED"
    assert any(b["block_number"] == (change_pos // BLOCK_SIZE) + 1 for b in res["changed_blocks"])


def test_longer_and_shorter_copy(tmp_path: Path) -> None:
    orig = tmp_path / "sample.bin"
    orig.write_bytes(b"M" * (BLOCK_SIZE + 100))
    seal_path, _ = seal_file(orig)

    shorter = tmp_path / "shorter.bin"
    shorter.write_bytes(b"M" * 500)
    r_short = check_file(shorter, seal_path)
    assert r_short["status"] == "MODIFIED"
    assert r_short["length_relation"] == "copy_is_shorter"

    longer = tmp_path / "longer.bin"
    longer.write_bytes(b"M" * (BLOCK_SIZE * 2 + 10))
    r_long = check_file(longer, seal_path)
    assert r_long["status"] == "MODIFIED"
    assert r_long["length_relation"] == "copy_is_longer"


def test_fastapi_endpoints() -> None:
    client = TestClient(app)
    data = b"Signed contract body"

    r_seal = client.post(
        "/seal",
        files={"file": ("contract.txt", data, "text/plain")},
        data={"sealed_by": "Afaque"},
    )
    assert r_seal.status_code == 200
    record = r_seal.json()
    assert "seal" in record

    r_check = client.post(
        "/check",
        files={
            "copy_file": ("contract.txt", data, "text/plain"),
            "seal_record": ("contract.txt.seal", json.dumps(record).encode("utf-8"), "application/json"),
        },
    )
    assert r_check.status_code == 200
    assert r_check.json()["status"] == "UNMODIFIED"
>>>>>>> 929b450 (Add TrustIQX Document Sealing CLI, FastAPI API, tests, and README)
