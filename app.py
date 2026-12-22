"""Step 10 (3/3), part b. The service: three endpoints over the forecasts table.

    uvicorn app:app --reload          # then open http://127.0.0.1:8000/docs
    pytest tests/test_api.py -v

    GET /            what is here
    GET /health      is the pipeline alive: newest reading, last run, forecasts on file. 200 for a
                     served station; the "status" field says ok / upstream_lag / broken, same rules
                     as healthcheck.py
    GET /forecast    the forecasts on file for the hours ahead, with the 80% band and the tier
                     of the model that made each one (full / day / short)
                     404 for a sensor without a model, 422 for a sensor_id that is not a number
    GET /stats       live accuracy so far (as issued, never revised) overall, per tier and per model
                     version, next to the walk-forward figures, plus lead time and availability
    GET /stations    every served station, the default one first; /forecast, /stats, /health and
                     /status take its sensor_id and answer for Pashan without one
                     (docs/decisions.md, 2026-12-18 (15) and 2026-12-23 (2))
    GET /status      the same answer as /health under a second name, for web pages: content blockers
                     stop a page from asking onrender.com/health (see the route below)

FastAPI validates the inputs and the outputs against the Pydantic models below, and writes the
interactive documentation at /docs from them. service.py does the database work.
"""

import time
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import service

IST = ZoneInfo("Asia/Kolkata")

app = FastAPI(
    title="Pune AQI forecast",
    version=service.MODEL_VERSION,
    description=(
        f"PM2.5 forecasts 24 hours ahead for "
        f"{'one reference-grade station' if len(service.SERVED) == 1 else f'{len(service.SERVED)} reference-grade stations'}"
        " in Pune (/stations), issued hourly by an "
        "unattended pipeline (OpenAQ -> Postgres -> ridge model). Every forecast is stored once and "
        "scored against the reading that arrives a day later: /stats is the live, out-of-sample record."
    ),
)


# ----------------------------------------------------------------------------- response models
class ForecastRow(BaseModel):
    target_time: datetime = Field(description="the hour being forecast, UTC")
    target_time_ist: str = Field(description="the same hour in Indian Standard Time, for reading")
    lead_hours: float = Field(description="how far ahead this forecast is, from now")
    point: float = Field(description="PM2.5 forecast, µg/m³")
    lower: float = Field(description="10th percentile")
    upper: float = Field(description="90th percentile")
    issued_at: datetime
    tier: str = Field(description="which tier of the model made it: full, day or short (fewer lags)")


class ForecastResponse(BaseModel):
    sensor_id: int
    station: Optional[str]
    model_version: str
    horizon_hours: int
    band: str
    data_as_of: Optional[datetime] = Field(description="the newest reading hour the forecasts used")
    generated_at: datetime
    forecasts: list[ForecastRow]


class HealthResponse(BaseModel):
    status: str = Field(description="ok | upstream_lag | broken")
    commit: str = Field(description="the git commit this API runs, as Render sets it for every build "
                                    "(RENDER_GIT_COMMIT); 'unknown' when it is not set")
    checked_at: datetime
    pipeline: dict
    data: dict
    forecasts: dict


class StatsResponse(BaseModel):
    sensor_id: int
    model_version: str
    live: dict
    live_by_tier: list[dict]
    live_by_version: list[dict]
    lead_time: dict
    availability_7d: dict
    tiers: list[dict]
    walk_forward: Optional[dict]
    trained_on: dict


class StationRow(BaseModel):
    sensor_id: int
    station: Optional[str]
    model_version: str
    weather: Optional[str] = Field(description="the weather field the model reads, previous_day1 or previous_day2; "
                                               "none for a model without weather")


class StationsResponse(BaseModel):
    default: int = Field(description="the station every route answers for when no sensor_id is given")
    stations: list[StationRow]


# ----------------------------------------------------------------------------- how long the server took
@app.middleware("http")
async def server_timing(request: Request, call_next):
    """Add the standard Server-Timing header: the milliseconds this server spent on the request.

    What a visitor waits is this plus the network, and the network can be 50 ms or 4 seconds depending
    on where they sit (measured both, 17-18 Nov). The header separates the part that is ours.
    """
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["Server-Timing"] = f"app;dur={(time.perf_counter() - start) * 1000:.1f}"
    return response


# ----------------------------------------------------------------------------- who may read the answers
# A browser lets a web page read an answer from another address only if that answer says so (CORS).
# The live page is on github.io and this service is on onrender.com, so every answer now says "any page
# may read me". Nothing is given away: the answers are public already, and the service takes no cookies
# and no logins. Only GET is offered, and the page may also read the Server-Timing header.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], expose_headers=["Server-Timing"])


# ----------------------------------------------------------------------------- routes
@app.get("/", include_in_schema=False)
def root():
    return {"service": "pune-aqi", "docs": "/docs",
            "endpoints": ["/health", f"/forecast?sensor_id={service.SENSOR}", "/stats", "/stations"]}


def served(sensor_id):
    """404 unless models/live.json serves a model for this station."""
    if sensor_id not in service.SERVED:
        raise HTTPException(status_code=404, detail=f"no model for sensor {sensor_id}; "
                                                    f"served: {', '.join(map(str, service.SERVED))}")


@app.get("/health", response_model=HealthResponse)
def health(sensor_id: int = Query(service.SENSOR, description="OpenAQ sensor id, one of /stations")):
    served(sensor_id)
    return {**service.health(sensor_id), "commit": service.COMMIT}


@app.get("/status", response_model=HealthResponse, summary="The same answer as /health, for web pages")
def status(sensor_id: int = Query(service.SENSOR, description="OpenAQ sensor id, one of /stations")):
    """The same answer as /health under a second name.

    Content blockers stop a web page from asking any address that starts with onrender.com/health
    (the EasyPrivacy list has the rule ||onrender.com/health; Brave and uBlock Origin use that list).
    On its first day the live page could not read /health in Brave, so it asks here instead.
    /health stays for curl and for monitors, which no blocker touches.
    """
    served(sensor_id)
    return {**service.health(sensor_id), "commit": service.COMMIT}


@app.get("/forecast", response_model=ForecastResponse)
def forecast(sensor_id: int = Query(service.SENSOR, description="OpenAQ sensor id, one of /stations")):
    served(sensor_id)
    data = service.forecast(sensor_id)
    now = datetime.now(timezone.utc)
    rows = []
    for r in data["forecasts"]:
        t = r["target_time"]
        rows.append({**r,
                     "target_time_ist": t.astimezone(IST).strftime("%a %d %b %H:%M IST"),
                     "lead_hours": round((t - now).total_seconds() / 3600, 1)})
    return {**data, "generated_at": now, "forecasts": rows}


@app.get("/stats", response_model=StatsResponse)
def stats(sensor_id: int = Query(service.SENSOR, description="OpenAQ sensor id, one of /stations")):
    served(sensor_id)
    return service.stats(sensor_id)


@app.get("/stations", response_model=StationsResponse, summary="Every served station, the default one first")
def stations():
    return service.stations()
