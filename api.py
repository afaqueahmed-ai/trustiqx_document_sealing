<<<<<<< HEAD
=======
from __future__ import annotations

>>>>>>> 929b450 (Add TrustIQX Document Sealing CLI, FastAPI API, tests, and README)
import json
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

<<<<<<< HEAD
from document_sealing import check_stream_against_record, create_seal_record_from_stream

app = FastAPI(title="TrustIQX Document Sealing API", version="1.0.0")
=======
from core import compare_against_record_from_stream, seal_stream

app = FastAPI(
    title="TrustIQX Document Sealing API",
    description="Seal documents and verify copies in stream without saving document content on disk.",
    version="4.0.0",
)
>>>>>>> 929b450 (Add TrustIQX Document Sealing CLI, FastAPI API, tests, and README)


@app.post("/seal")
async def seal_endpoint(
    file: UploadFile = File(...),
<<<<<<< HEAD
    sealed_by: str = Form("Afaque Ahmed Solangi"),
):
    """Read uploaded file as a stream and generate a seal record without saving file content to disk."""
    try:
        file.file.seek(0)
        record = create_seal_record_from_stream(file.file, sealed_by=sealed_by)
        return record
=======
    sealed_by: Optional[str] = Form(default=None),
) -> dict:
    try:
        file.file.seek(0)
        return seal_stream(file.file, sealed_by=sealed_by)
>>>>>>> 929b450 (Add TrustIQX Document Sealing CLI, FastAPI API, tests, and README)
    finally:
        await file.close()


@app.post("/check")
async def check_endpoint(
    copy_file: UploadFile = File(...),
<<<<<<< HEAD
    seal_record: Optional[UploadFile] = File(None),
    seal_record_json: Optional[str] = Form(None),
):
    """Compare uploaded copy stream against a seal record (uploaded .seal file or JSON string)."""
    if seal_record is None and not seal_record_json:
        raise HTTPException(
            status_code=400,
            detail="Provide either seal_record file or seal_record_json form field.",
        )

    try:
        if seal_record is not None:
            raw_bytes = await seal_record.read()
            record = json.loads(raw_bytes.decode("utf-8"))
        else:
            record = json.loads(seal_record_json)  # type: ignore[arg-type]

        copy_file.file.seek(0)
        return check_stream_against_record(copy_file.file, record)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid seal record JSON: {exc}") from exc
    finally:
        await copy_file.close()
        if seal_record is not None:
            await seal_record.close()
=======
    seal_record: UploadFile = File(...),
) -> dict:
    try:
        raw_record = await seal_record.read()
        parsed_record = json.loads(raw_record.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid seal record JSON: {exc}") from exc

    try:
        copy_file.file.seek(0)
        return compare_against_record_from_stream(copy_file.file, parsed_record)
    finally:
        await copy_file.close()
        await seal_record.close()
>>>>>>> 929b450 (Add TrustIQX Document Sealing CLI, FastAPI API, tests, and README)
