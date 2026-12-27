"""HTTP layer: shapes in, shapes out. The rules live in register.py and schema.sql."""
import os
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import OperationalError
from pydantic import AfterValidator, BaseModel, ConfigDict, NaiveDatetime, StringConstraints

from app import db, register

app = FastAPI(title="Bright Path booking register",
              description="Times are Da Nang wall-clock time, without an offset.")

STATIC = Path(__file__).with_name("static")
app.mount("/assets", StaticFiles(directory=STATIC, check_dir=False), name="assets")


@app.get("/", include_in_schema=False)
def front_desk():
    return FileResponse(STATIC / "index.html")


def pg_text(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Text cannot contain NUL.")
    return value


Text = Annotated[str, AfterValidator(pg_text)]
Identifier = Annotated[Text, StringConstraints(min_length=1)]


def connection():
    url = os.environ.get("DATABASE_URL_POOLED") or os.environ.get("DATABASE_URL")
    if not url and os.environ.get("VERCEL") == "1":
        raise HTTPException(503, "The hosted database has not been configured.")
    try:
        conn = db.connect(url)
    except OperationalError:
        raise HTTPException(503, "The schedule database is temporarily unavailable.") from None
    with conn:
        yield conn


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt field is an error, not ignored


class NewBooking(Body):
    student_id: Identifier
    tutor_id: Identifier
    room_id: Identifier
    starts_at: NaiveDatetime
    minutes: Literal[60, 90]
    note: Text = ""


class Partner(Body):
    student_id: Identifier
    note: Text = ""


class Change(Body):
    by: Literal["family", "centre"]
    notice_at: NaiveDatetime | None = None  # when they wrote to us; now, if left out
    reason: Text = ""


class Move(Change):
    starts_at: NaiveDatetime | None = None
    minutes: Literal[60, 90] | None = None
    tutor_id: Identifier | None = None
    room_id: Identifier | None = None


@app.post("/bookings", status_code=201)
def create_booking(body: NewBooking, conn=Depends(connection)):
    return saved(register.book(conn, **body.model_dump()))


@app.post("/bookings/{booking_id}/partner", status_code=201)
def add_partner(booking_id: int, body: Partner, conn=Depends(connection)):
    return saved(register.add_partner(conn, booking_id, **body.model_dump()))


@app.post("/bookings/{booking_id}/move", status_code=201)
def move_booking(booking_id: int, body: Move, conn=Depends(connection)):
    return saved(register.move(conn, booking_id, **body.model_dump()))


@app.post("/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, body: Change, conn=Depends(connection)):
    row = register.cancel(conn, booking_id, **body.model_dump())
    return saved(row) | {"charged_as_late": register.is_late_cancellation(row)}


@app.get("/catalog")
def read_catalog(conn=Depends(connection)):
    return register.catalog(conn)


@app.post("/bookings/{booking_id}/no-show")
def mark_no_show(booking_id: int, conn=Depends(connection)):
    return saved(register.mark_no_show(conn, booking_id))


@app.get("/days/{on}")
def read_day(on: date, conn=Depends(connection)):
    return register.day(conn, on)


def saved(row: dict) -> dict:
    keep = ("id", "student_id", "tutor_id", "room_id", "starts_at", "minutes",
            "status", "pair_of", "moved_from")
    return {k: row[k] for k in keep}


@app.exception_handler(register.Refused)
def refused(_: Request, no: register.Refused):
    return JSONResponse(status_code=409, content=jsonable_encoder(
        {"rule": no.rule, "message": no.message, "clashes_with": no.clashes_with}))


@app.exception_handler(register.NotFound)
def not_found(_: Request, error: register.NotFound):
    return JSONResponse(status_code=404, content={"message": str(error)})
