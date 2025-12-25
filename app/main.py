import os
import sqlite3
from datetime import date
from typing import Dict, List

import requests
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, field_validator

from app.ui import STATIC_DIR, UI_HTML_PATH

DB_PATH = os.getenv("DB_PATH", "weather.db")
OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude={lat}&longitude={lon}"
    "&daily=temperature_2m_min,temperature_2m_max,precipitation_sum,windspeed_10m_max"
    "&timezone=auto"
)

app = FastAPI(title="Weather Comfort API")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.executescript(
        """
    PRAGMA foreign_keys = ON;

    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      email TEXT NOT NULL UNIQUE,
      lat REAL NOT NULL,
      lon REAL NOT NULL,
      days INTEGER NOT NULL DEFAULT 3,
      is_verified INTEGER NOT NULL DEFAULT 1,
      created_at DATETIME NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS weather_day(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL,
      source TEXT NOT NULL,
      for_date DATE NOT NULL,
      t_min_c REAL,
      t_max_c REAL,
      rain_mm REAL,
      wind_mps REAL,
      created_at DATETIME NOT NULL DEFAULT (datetime('now')),
      UNIQUE(user_id, source, for_date),
      FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS comfort_score(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL,
      for_date DATE NOT NULL,
      score INTEGER CHECK(score BETWEEN 0 AND 100),
      created_at DATETIME NOT NULL DEFAULT (datetime('now')),
      UNIQUE(user_id, for_date),
      FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """
    )
    conn.commit()
    conn.close()


init_db()


class RegisterIn(BaseModel):
    email: EmailStr
    lat: float
    lon: float
    days: int = 3

    @field_validator("lat")
    @classmethod
    def _lat(cls, v):
        if not -90 <= v <= 90:
            raise ValueError("lat must be in [-90;90]")
        return v

    @field_validator("lon")
    @classmethod
    def _lon(cls, v):
        if not -180 <= v <= 180:
            raise ValueError("lon must be in [-180;180]")
        return v

    @field_validator("days")
    @classmethod
    def _days(cls, v):
        if not 1 <= v <= 10:
            raise ValueError("days must be 1..10")
        return v


class RegisterOut(BaseModel):
    user_id: int
    status: str


class RunIn(BaseModel):
    user_id: int


class DayOut(BaseModel):
    date: date
    t_min: float
    t_max: float
    rain_mm: float
    wind_mps: float
    score: int


class RunOut(BaseModel):
    status: str
    days_processed: int
    result: List[DayOut]


class HistoryOut(BaseModel):
    user_id: int
    items: List[DayOut]


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def comfort_score(t_min: float, t_max: float, rain_mm: float, wind_mps: float) -> int:
    t_avg = (t_min + t_max) / 2.0
    temp_points = 60 - min(abs(t_avg - 21), 60)
    wind_penalty = 0 if wind_mps <= 2 else min((wind_mps - 2) * 3, 20)
    rain_penalty = min(rain_mm * 2, 20)
    return int(round(clamp(temp_points - wind_penalty - rain_penalty, 0, 100)))


def fetch_open_meteo(lat: float, lon: float, days: int) -> List[Dict]:
    url = OPEN_METEO_URL.format(lat=lat, lon=lon)
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    j = r.json()

    time_arr = j["daily"]["time"][:days]
    tmin = j["daily"]["temperature_2m_min"][:days]
    tmax = j["daily"]["temperature_2m_max"][:days]
    rain = j["daily"]["precipitation_sum"][:days]
    wind_kmh = j["daily"]["windspeed_10m_max"][:days]

    out = []
    for i, dt in enumerate(time_arr):
        out.append(
            {
                "date": dt,
                "t_min": float(tmin[i]),
                "t_max": float(tmax[i]),
                "rain_mm": float(rain[i]),
                "wind_mps": float(wind_kmh[i] / 3.6),
                "source": "open-meteo",
            }
        )
    return out


@app.post("/register", response_model=RegisterOut, tags=["auth"])
def register(payload: RegisterIn):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM users WHERE email=?", (payload.email,))
    row = cur.fetchone()

    if row:
        user_id = row["id"]
        cur.execute(
            "UPDATE users SET lat=?, lon=?, days=? WHERE id=?",
            (payload.lat, payload.lon, payload.days, user_id),
        )
    else:
        cur.execute(
            "INSERT INTO users(email, lat, lon, days, is_verified) VALUES (?, ?, ?, ?, 1)",
            (payload.email, payload.lat, payload.lon, payload.days),
        )
        user_id = cur.lastrowid

    conn.commit()
    conn.close()
    return {"user_id": user_id, "status": "ok"}


@app.post("/comfort/run", response_model=RunOut, tags=["comfort"])
def run(payload: RunIn):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, email, lat, lon, days, is_verified FROM users WHERE id=?",
        (payload.user_id,),
    )
    u = cur.fetchone()

    if not u:
        conn.close()
        raise HTTPException(404, "User not found")
    if u["is_verified"] != 1:
        conn.close()
        raise HTTPException(403, "Email not verified")

    lat, lon, days = float(u["lat"]), float(u["lon"]), int(u["days"])
    try:
        rows = fetch_open_meteo(lat, lon, days)
    except Exception as e:
        conn.close()
        raise HTTPException(502, f"Weather provider error: {e}")

    result = []
    for r in rows:
        d = r["date"]
        cur.execute(
            """
            INSERT INTO weather_day(user_id, source, for_date, t_min_c, t_max_c, rain_mm, wind_mps)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, source, for_date) DO UPDATE SET
              t_min_c=excluded.t_min_c, t_max_c=excluded.t_max_c,
              rain_mm=excluded.rain_mm, wind_mps=excluded.wind_mps
        """,
            (
                u["id"],
                r["source"],
                d,
                r["t_min"],
                r["t_max"],
                r["rain_mm"],
                r["wind_mps"],
            ),
        )

        sc = comfort_score(r["t_min"], r["t_max"], r["rain_mm"], r["wind_mps"])
        cur.execute(
            """
            INSERT INTO comfort_score(user_id, for_date, score)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, for_date) DO UPDATE SET score=excluded.score
        """,
            (u["id"], d, sc),
        )

        result.append(
            {
                "date": d,
                "t_min": round(r["t_min"], 1),
                "t_max": round(r["t_max"], 1),
                "rain_mm": round(r["rain_mm"], 1),
                "wind_mps": round(r["wind_mps"], 1),
                "score": sc,
            }
        )

    conn.commit()
    conn.close()
    return {"status": "ok", "days_processed": len(result), "result": result}


@app.get("/comfort/history", response_model=HistoryOut, tags=["comfort"])
def history(user_id: int = Query(..., ge=1)):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM users WHERE id=?", (user_id,))
    if not cur.fetchone():
        conn.close()
        raise HTTPException(404, "User not found")

    cur.execute(
        """
      SELECT cs.for_date, cs.score, wd.t_min_c, wd.t_max_c, wd.rain_mm, wd.wind_mps
      FROM comfort_score cs
      LEFT JOIN weather_day wd
        ON wd.user_id = cs.user_id AND wd.for_date = cs.for_date
      WHERE cs.user_id = ?
      ORDER BY cs.for_date DESC
      LIMIT 30
    """,
        (user_id,),
    )

    items = []
    for r in cur.fetchall():
        items.append(
            {
                "date": r[0],
                "t_min": float(r[2]) if r[2] is not None else 0.0,
                "t_max": float(r[3]) if r[3] is not None else 0.0,
                "rain_mm": float(r[4]) if r[4] is not None else 0.0,
                "wind_mps": float(r[5]) if r[5] is not None else 0.0,
                "score": int(r[1]),
            }
        )

    conn.close()
    return {"user_id": user_id, "items": items}


@app.get("/", tags=["meta"])
def root():
    return {"ok": True, "docs": "/docs"}


@app.get("/ui", include_in_schema=False)
def ui():
    return FileResponse(str(UI_HTML_PATH), media_type="text/html; charset=utf-8")
