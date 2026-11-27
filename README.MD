# TrustIQX — Document Sealing (Build 4 of 4)

A document verification system built in Python and FastAPI that seals files using **64 KB** streaming blocks, **SHA-256** block fingerprints, and a pairwise binary tree seal, then checks whether a copy is `UNMODIFIED` or `MODIFIED` without storing the original file content.

## Key Features

* **64 KB Block Streaming:** Processes files in 64 KB chunks for low memory usage and fast performance even on large files (tested on 100 MB in under 3 seconds).
* **Cryptographic Fingerprinting & Tree Seal:** Computes SHA-256 block fingerprints and builds a pairwise tree seal (duplicating an odd block hash when needed).
* **Tamper & Length Detection:** Detects `UNMODIFIED` files as well as `MODIFIED` files, reporting changed block numbers, byte position ranges, reasons (`content_modified`, etc.), and file length relations (`same_length`, longer/shorter).
* **Privacy-First Seal Records:** Stores only seal metadata (`seal`, `block_fingerprints`, `block_size`, `file_size`, `sealed_at`, `sealed_by`) and never stores original document contents.
* **CLI & FastAPI Streaming API:** Supports both command-line workflows (`seal` and `check`) and interactive HTTP endpoints (`POST /seal` and `POST /check`) without saving uploaded files to disk.

## Project Structure

* `core.py` — 64 KB block streaming, SHA-256 block fingerprints, tree seal generation, and integrity comparison logic
* `cli.py` — Command-line interface for sealing files and verifying copies against `.seal` / JSON records
* `api.py` — FastAPI application exposing `/seal` and `/check` endpoints
* `test_sealing.py` — Automated `pytest` suite covering determinism, edge cases (0-byte and 1-byte files), file length changes, 100 MB performance, and FastAPI endpoints
* `requirements.txt` — Python dependencies for running the application and test suite

## Installation

```bash
python -m pip install -r requirements.txt