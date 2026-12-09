"""Marubatsu — API học từ vựng Marugoto A1 + A2.

Khởi đầu tối thiểu: chỉ có route /health. Router nghiệp vụ sẽ thêm
sau theo từng phần của đặc tả (Phần 3 Business).
"""

from fastapi import FastAPI

app = FastAPI(title="Marubatsu")


@app.get("/health")
async def health():
    return {"status": "ok"}
