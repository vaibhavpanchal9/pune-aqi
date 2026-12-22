"""Step 10 tests for the API: status codes, shapes, and the arithmetic the route layer adds.

    pytest tests/test_api.py -v

No database: service.health / forecast / stats are replaced with fakes, so these tests check the
HTTP layer -- validation, 404 vs 422 vs 200, the response models, lead_hours and the IST label.
The SQL behind the fakes is exercised by `python service.py` against the real database.
"""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import app as app_module
import service

NOW = datetime.now(timezone.utc)


def fake_forecast(sensor_id=service.SENSOR):
    rows = [{"target_time": NOW + timedelta(hours=h), "point": 40.0 + h, "lower": 30.0 + h,
             "upper": 55.0 + h, "issued_at": NOW - timedelta(hours=2),
             "tier": "short" if h == 1 else "full"} for h in (3, 1, 2)]                        # unsorted on purpose
    return {"sensor_id": sensor_id, "station": "Test station", "model_version": "v1", "horizon_hours": 24,
            "band": "80% interval (residual_ratio)", "data_as_of": NOW - timedelta(hours=22), "forecasts": rows}


def fake_health(sensor_id=service.SENSOR):
    return {"status": "ok", "checked_at": NOW,
            "pipeline": {"last_ok_run": NOW, "hours_since_ok_run": 0.3, "runs_last_24h": 27, "stale_after_hours": 12},
            "data": {"sensor_id": sensor_id, "newest_reading": NOW, "hours_since_newest": 3.1,
                     "upstream_lag_after_hours": 9},
            "forecasts": {"model_version": "v1", "hours_ahead_on_file": 13, "newest_target": NOW, "last_issued": NOW}}


def fake_stats(sensor_id=service.SENSOR):
    return {"sensor_id": sensor_id, "model_version": "v1",
            "live": {"scored_hours": 10, "mae": 7.5, "bias": -1.2, "coverage_80": 0.8, "mean_width": 30.1,
                     "persistence_mae": 9.9, "first_scored": NOW, "last_scored": NOW, "note": "x"},
            "live_by_tier": [{"tier": "full", "scored_hours": 8, "mae": 7.0},
                             {"tier": "short", "scored_hours": 2, "mae": 9.5}],
            "live_by_version": [{"model_version": "v1", "scored_hours": 13, "mae": 33.23},
                                {"model_version": "v2", "scored_hours": 10, "mae": 7.5}],
            "lead_time": {"forecasts_issued": 13, "mean_issue_delay_hours": 12.0, "mean_lead_hours": 12.0,
                          "min_lead_hours": 0.7},
            "availability_7d": {"hours_with_forecast": 10, "hours": 168, "share": 0.06},
            "tiers": [{"name": "full", "features": 21, "needs_hours": 168, "walk_forward": {"mae_folds": 8.66}},
                      {"name": "short", "features": 15, "needs_hours": 3, "walk_forward": {"mae_folds": 9.1}}],
            "walk_forward": {"mae_served": 8.7, "persistence_served": 9.4, "n_served": 7000, "source": "x"},
            "trained_on": {"rows": 10186, "from": "2025-02-25", "through": "2026-11-07"}}


def fake_stations():
    return {"default": service.SENSOR,
            "stations": [{"sensor_id": sensor, "station": f"Station {sensor}", "model_version": spec["version"],
                          "weather": (spec.get("weather") or {}).get("field")} for sensor, spec in service.SERVED.items()]}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(service, "forecast", fake_forecast)
    monkeypatch.setattr(service, "health", fake_health)
    monkeypatch.setattr(service, "stats", fake_stats)
    monkeypatch.setattr(service, "stations", fake_stations)
    return TestClient(app_module.app)


def test_root_points_at_the_docs_and_endpoints(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["docs"] == "/docs" and "/health" in r.json()["endpoints"]


def test_health_is_200_with_the_three_sections(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert set(body) >= {"status", "checked_at", "pipeline", "data", "forecasts"}
    assert body["pipeline"]["runs_last_24h"] == 27


def test_status_is_the_same_answer_as_health(client):
    # content blockers stop a web page from asking onrender.com/health, so the live page asks /status
    r = client.get("/status")
    assert r.status_code == 200 and r.json() == client.get("/health").json()
    assert "/status" in client.get("/openapi.json").json()["paths"]


def test_forecast_default_sensor_is_200_with_rows_and_lead_hours(client):
    r = client.get("/forecast")
    assert r.status_code == 200
    body = r.json()
    assert body["sensor_id"] == service.SENSOR and body["station"] == "Test station"
    assert [row["point"] for row in body["forecasts"]] == [43.0, 41.0, 42.0]      # order as served
    for row in body["forecasts"]:
        assert row["lower"] <= row["point"] <= row["upper"]
        assert row["target_time_ist"].endswith("IST")
    assert [row["tier"] for row in body["forecasts"]] == ["full", "short", "full"]         # the tier is passed through
    leads = [row["lead_hours"] for row in body["forecasts"]]
    assert all(abs(lead - h) < 0.1 for lead, h in zip(leads, (3, 1, 2)))         # computed from now


def test_forecast_for_a_sensor_without_a_model_is_404(client):
    r = client.get("/forecast?sensor_id=999")
    assert r.status_code == 404
    assert "no model" in r.json()["detail"]


def test_forecast_with_a_non_numeric_sensor_is_422(client):
    assert client.get("/forecast?sensor_id=abc").status_code == 422


def test_forecast_with_nothing_on_file_is_200_and_empty(client, monkeypatch):
    def empty(sensor_id=service.SENSOR):
        return {**fake_forecast(sensor_id), "forecasts": [], "data_as_of": None}
    monkeypatch.setattr(service, "forecast", empty)
    r = client.get("/forecast")
    assert r.status_code == 200 and r.json()["forecasts"] == [] and r.json()["data_as_of"] is None


def test_stats_shows_live_next_to_walk_forward(client):
    r = client.get("/stats")
    assert r.status_code == 200
    body = r.json()
    assert body["live"]["mae"] == 7.5 and body["walk_forward"]["mae_served"] == 8.7
    assert body["availability_7d"]["hours"] == 168
    assert [t["name"] for t in body["tiers"]] == ["full", "short"]
    assert {v["model_version"] for v in body["live_by_version"]} == {"v1", "v2"}           # the old record stays visible
    assert sum(t["scored_hours"] for t in body["live_by_tier"]) == body["live"]["scored_hours"]


def test_docs_are_generated(client):
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths) >= {"/health", "/forecast", "/stats"}


# ---------------------------------------------------------------- the short cache in front of the database
def test_cached_reuses_an_answer_then_asks_again_after_it_expires():
    import time
    calls = []

    @service.cached(0.05)
    def slow(x=1):
        calls.append(x)
        return {"x": x, "n": len(calls)}

    assert slow() == slow() == {"x": 1, "n": 1}          # second call: no new work
    assert slow(2)["n"] == 2 and len(calls) == 2         # a different argument is a different answer
    time.sleep(0.06)
    assert slow()["n"] == 3                              # expired: asked again


def test_cached_never_remembers_an_error():
    state = {"fail": True}

    @service.cached(60)
    def flaky():
        if state["fail"]:
            raise RuntimeError("database asleep")
        return "ok"

    with pytest.raises(RuntimeError):
        flaky()
    state["fail"] = False
    assert flaky() == "ok"                               # the failure was not cached


def test_the_three_endpoint_queries_are_cached():
    for fn, name in [(service.health, "health"), (service.forecast, "forecast"), (service.stats, "stats")]:
        assert hasattr(fn, "cache_clear") and service.CACHE_SECONDS[name] > 0


# ---------------------------------------------------------------- the server reports its own time
def test_every_answer_says_how_long_the_server_took(client):
    for path in ("/", "/health", "/forecast", "/stats", "/forecast?sensor_id=1"):     # the 404 too
        header = client.get(path).headers["server-timing"]
        assert header.startswith("app;dur=")
        assert 0 <= float(header.split("dur=")[1]) < 5000


# ---------------------------------------------------------------- a web page on another address may read the answers
PAGE = "https://vaibhavpanchal9.github.io"            # where the live page is; any other address is answered the same


def test_a_web_page_on_another_address_may_read_every_answer(client):
    for path in ("/", "/health", "/status", "/forecast", "/stats", "/forecast?sensor_id=1"):     # the 404 too
        headers = client.get(path, headers={"Origin": PAGE}).headers
        assert headers["access-control-allow-origin"] == "*"                    # public data: any page may read it
        assert headers["access-control-expose-headers"] == "Server-Timing"      # and may see the server's own time
        assert headers["server-timing"].startswith("app;dur=")


def test_another_address_may_only_read(client):
    ask = {"Origin": PAGE, "Access-Control-Request-Method": "GET"}              # what a browser asks beforehand
    allowed = client.options("/forecast", headers=ask)
    assert allowed.status_code == 200 and allowed.headers["access-control-allow-methods"] == "GET"
    for method in ("POST", "PUT", "DELETE"):
        refused = client.options("/forecast", headers={**ask, "Access-Control-Request-Method": method})
        assert refused.status_code == 400


def test_no_cookies_or_logins_are_accepted_from_another_address(client):
    headers = client.get("/health", headers={"Origin": PAGE}).headers
    assert "access-control-allow-credentials" not in headers


# ---------------------------------------------------------------- several stations (docs/decisions.md, 2026-12-18 (15))
OTHER = 12236443                                         # Mhada Colony, as a second served station
NIGDI = 12236457                                         # Transport Nagar-Nigdi, served since the launch


@pytest.fixture
def two(client, monkeypatch):
    """A second served station next to Pashan, as models/live.json may list it after the launch."""
    weathered = {**service.SPEC, "sensor_id": OTHER, "version": "v3", "weather": {"field": "previous_day1"}}
    monkeypatch.setattr(service, "SERVED", {service.SENSOR: service.SPEC, OTHER: weathered})
    return client


def test_since_the_launch_the_api_serves_pashan_with_v2_and_nigdi_with_v3():
    """The real list (docs/decisions.md, 2026-12-23 (2)). Pashan stays the station that is answered without a sensor."""
    assert {sensor: spec["version"] for sensor, spec in service.SERVED.items()} == {12238693: "v2", NIGDI: "v3"}
    assert (service.SENSOR, service.MODEL_VERSION) == (12238693, "v2")


def test_forecast_and_stats_answer_for_every_served_station(two):
    for path in ("/forecast", "/stats"):
        r = two.get(f"{path}?sensor_id={OTHER}")
        assert r.status_code == 200 and r.json()["sensor_id"] == OTHER


@pytest.mark.parametrize("path", ["/status", "/health"])
def test_status_and_health_answer_for_every_served_station_too(two, path):
    r = two.get(f"{path}?sensor_id={OTHER}")
    assert r.status_code == 200 and r.json()["data"]["sensor_id"] == OTHER and "commit" in r.json()
    assert two.get(path).json()["data"]["sensor_id"] == service.SENSOR             # without a sensor: Pashan, as before


def test_without_a_sensor_id_every_route_answers_for_pashan_as_before(two):
    assert two.get("/forecast").json()["sensor_id"] == service.SENSOR
    assert two.get("/stats").json()["sensor_id"] == service.SENSOR
    assert two.get("/status").json()["data"]["sensor_id"] == service.SENSOR


@pytest.mark.parametrize("path", ["/forecast", "/stats", "/status", "/health"])
def test_a_station_that_is_not_served_is_404(two, path):
    r = two.get(f"{path}?sensor_id=999")
    assert r.status_code == 404 and "no model" in r.json()["detail"]


@pytest.mark.parametrize("path", ["/status", "/health"])
def test_a_sensor_that_is_not_a_number_is_422_on_status_and_health_as_on_forecast(client, path):
    assert client.get(f"{path}?sensor_id=abc").status_code == 422


def test_stations_lists_every_served_station_with_the_default_first(two):
    body = two.get("/stations").json()
    assert body["default"] == service.SENSOR
    assert [(s["sensor_id"], s["model_version"], s["weather"]) for s in body["stations"]] == [
        (service.SENSOR, "v2", None), (OTHER, "v3", "previous_day1")]


def test_the_404_names_what_is_served_in_the_same_words_as_before(client):
    # the same sentence as when Pashan was served alone; since the launch it names both sensors
    assert client.get("/forecast?sensor_id=999").json()["detail"] == f"no model for sensor 999; served: {service.SENSOR}, {NIGDI}"


def test_since_the_launch_nigdis_sensor_is_answered_on_every_route(client):
    for path in ("/forecast", "/stats"):
        r = client.get(f"{path}?sensor_id={NIGDI}")
        assert r.status_code == 200 and r.json()["sensor_id"] == NIGDI
    for path in ("/status", "/health"):
        r = client.get(f"{path}?sensor_id={NIGDI}")
        assert r.status_code == 200 and r.json()["data"]["sensor_id"] == NIGDI


def test_the_root_names_the_list_of_stations(client):
    assert "/stations" in client.get("/").json()["endpoints"]


# ---------------------------------------------------------------- which commit the API runs
def test_status_and_health_name_the_commit_the_api_runs(client, monkeypatch):
    monkeypatch.setattr(service, "COMMIT", "06d42a8f1c")
    assert client.get("/status").json()["commit"] == client.get("/health").json()["commit"] == "06d42a8f1c"


def test_the_commit_is_the_one_render_sets_and_unknown_without_render():
    assert service.running_commit({"RENDER_GIT_COMMIT": "06d42a8f1c"}) == "06d42a8f1c"
    assert service.running_commit({}) == service.running_commit({"RENDER_GIT_COMMIT": ""}) == "unknown"
