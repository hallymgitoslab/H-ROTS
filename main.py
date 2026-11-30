# main.py
from __future__ import annotations

from typing import Any
import json

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from html_table import process_html_table_be, json_to_multiline_text


app = FastAPI(
    title="HTML Table Preprocessor API",
    version="1.0.0",
    description="HTML table을 받아 전처리 결과를 줄바꿈 텍스트로 반환하는 API",
)


class TablePreprocessRequest(BaseModel):
    html: str = Field(..., description="전처리할 HTML table 문자열")


def rows_to_multiline_text(rows: list[Any]) -> str:
    """Use the GuideRAG full-path renderer for the same parsed table records."""
    return json_to_multiline_text(json.dumps(rows, ensure_ascii=False))

@app.get("/health")
def health_check():
    return {
        "ok": True,
        "service": "html-table-preprocessor",
    }


@app.post("/preprocess-table")
def preprocess_table(payload: TablePreprocessRequest):
    html = payload.html.strip()

    if not html:
        raise HTTPException(
            status_code=400,
            detail="html 값이 비어 있습니다.",
        )

    try:
        rows = process_html_table_be(html)
        text = rows_to_multiline_text(rows)

        return {
            "ok": True,
            "row_count": len(rows),
            "data": text,
        }

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"테이블 전처리 실패: {exc}",
        )