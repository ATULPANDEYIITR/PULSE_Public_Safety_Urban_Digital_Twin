from __future__ import annotations

import csv
import io
import sqlite3
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from pulse.app import create_app


INCIDENT = {
    "title": "Road obstruction at junction",
    "category": "traffic",
    "severity": 3,
    "description": "A fallen branch is blocking one lane.",
    "zone_id": "CENTRAL-01",
    "latitude": 26.8467,
    "longitude": 80.9462,
}


def create_incident(client: TestClient, headers: dict[str, str], payload=None):
    response = client.post("/api/v1/incidents", json=payload or INCIDENT, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_health_endpoints_and_security_headers(client: TestClient) -> None:
    root = client.get("/")
    live = client.get("/health/live")
    assert root.status_code == 200
    assert root.json()["console"] == "/console"
    ready = client.get("/health/ready")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.headers["x-content-type-options"] == "nosniff"
    assert ready.headers["x-frame-options"] == "DENY"
    assert ready.headers["cache-control"] == "no-store"
    request_id = ready.headers["x-request-id"]
    assert str(UUID(request_id)) == request_id


def test_incident_event_history_is_append_only(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    created = create_incident(client, auth_headers)
    repository = client.app.state.repository

    update_statement = (
        "UPDATE incident_events SET to_status = 'resolved' WHERE incident_id = ?"
    )
    delete_statement = "DELETE FROM incident_events WHERE incident_id = ?"

    for statement in (update_statement, delete_statement):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            with repository._connection() as connection:
                connection.execute(statement, (created["id"],))

    history = client.get(
        f"/api/v1/incidents/{created['id']}/events",
        headers=auth_headers,
    )
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["to_status"] == "open"


def test_readiness_fails_when_required_schema_is_missing(client: TestClient) -> None:
    with client.app.state.repository._connection() as connection:
        connection.execute("DROP TABLE incident_events")

    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is not ready"


def test_readiness_fails_when_event_protection_trigger_is_missing(
    client: TestClient,
) -> None:
    with client.app.state.repository._connection() as connection:
        connection.execute("DROP TRIGGER incident_events_prevent_delete")

    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is not ready"


def test_create_get_and_list_incident(client: TestClient, auth_headers: dict[str, str]) -> None:
    created = create_incident(client, auth_headers)
    assert created["title"] == INCIDENT["title"]
    assert created["status"] == "open"
    assert created["reported_at"].endswith("Z")

    fetched = client.get(f"/api/v1/incidents/{created['id']}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == created["id"]

    listed = client.get("/api/v1/incidents", headers=auth_headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [created["id"]]


def test_write_endpoints_require_configured_api_key(client: TestClient) -> None:
    response = client.post("/api/v1/incidents", json=INCIDENT)
    assert response.status_code == 401
    assert client.get("/api/v1/overview").status_code == 401

    invalid = client.post(
        "/api/v1/incidents", json=INCIDENT, headers={"X-API-Key": "wrong"}
    )
    assert invalid.status_code == 401


def test_incident_validation_rejects_invalid_coordinates_and_extra_fields(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    missing_pair = {**INCIDENT, "longitude": None}
    assert client.post(
        "/api/v1/incidents", json=missing_pair, headers=auth_headers
    ).status_code == 422

    out_of_range = {**INCIDENT, "latitude": 91}
    assert client.post(
        "/api/v1/incidents", json=out_of_range, headers=auth_headers
    ).status_code == 422

    with_person_data = {**INCIDENT, "person_name": "Not accepted"}
    assert client.post(
        "/api/v1/incidents", json=with_person_data, headers=auth_headers
    ).status_code == 422


def test_status_lifecycle_and_conflict_handling(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    created = create_incident(client, auth_headers)
    incident_id = created["id"]

    acknowledged = client.patch(
        f"/api/v1/incidents/{incident_id}/status",
        json={"status": "acknowledged"},
        headers=auth_headers,
    )
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "acknowledged"

    dispatched = client.patch(
        f"/api/v1/incidents/{incident_id}/status",
        json={"status": "dispatched"},
        headers=auth_headers,
    )
    assert dispatched.status_code == 200
    assert dispatched.json()["status"] == "dispatched"

    resolved = client.patch(
        f"/api/v1/incidents/{incident_id}/status",
        json={"status": "resolved"},
        headers=auth_headers,
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"

    repeated = client.patch(
        f"/api/v1/incidents/{incident_id}/status",
        json={"status": "resolved"},
        headers=auth_headers,
    )
    assert repeated.status_code == 200

    invalid_transition = client.patch(
        f"/api/v1/incidents/{incident_id}/status",
        json={"status": "dispatched"},
        headers=auth_headers,
    )
    assert invalid_transition.status_code == 409


def test_missing_incident_returns_404(client: TestClient, auth_headers: dict[str, str]) -> None:
    assert client.get("/api/v1/incidents/not-a-real-id", headers=auth_headers).status_code == 404
    assert (
        client.get("/api/v1/incidents/not-a-real-id/events", headers=auth_headers).status_code
        == 404
    )
    response = client.patch(
        "/api/v1/incidents/not-a-real-id/status",
        json={"status": "acknowledged"},
        headers=auth_headers,
    )
    assert response.status_code == 404


def test_incident_event_history_is_chronological_and_idempotent(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    created = create_incident(client, auth_headers)
    url = f"/api/v1/incidents/{created['id']}/events"

    assert client.get(url).status_code == 401
    initial = client.get(url, headers=auth_headers)
    assert initial.status_code == 200
    assert len(initial.json()) == 1
    assert initial.json()[0]["event_type"] == "created"
    assert initial.json()[0]["from_status"] is None
    assert initial.json()[0]["to_status"] == "open"

    transition = client.patch(
        f"/api/v1/incidents/{created['id']}/status",
        json={"status": "acknowledged"},
        headers=auth_headers,
    )
    assert transition.status_code == 200

    invalid_reverse_transition = client.patch(
        f"/api/v1/incidents/{created['id']}/status",
        json={"status": "open"},
        headers=auth_headers,
    )
    assert invalid_reverse_transition.status_code == 409

    repeated = client.patch(
        f"/api/v1/incidents/{created['id']}/status",
        json={"status": "acknowledged"},
        headers=auth_headers,
    )
    assert repeated.status_code == 200

    history = client.get(url, headers=auth_headers)
    assert history.status_code == 200
    assert [
        (event["event_type"], event["from_status"], event["to_status"])
        for event in history.json()
    ] == [
        ("created", None, "open"),
        ("status_changed", "open", "acknowledged"),
    ]

    second_page = client.get(url, params={"limit": 1, "offset": 1}, headers=auth_headers)
    assert second_page.status_code == 200
    assert len(second_page.json()) == 1
    assert second_page.json()[0]["event_type"] == "status_changed"


def test_filters_pagination_and_sql_safe_zone_values(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    create_incident(client, auth_headers)
    second = {
        **INCIDENT,
        "title": "Water supply disruption",
        "category": "infrastructure",
        "zone_id": "WEST-02",
        "severity": 5,
    }
    create_incident(client, auth_headers, second)

    filtered = client.get(
        "/api/v1/incidents?severity=5&zone_id=WEST-02", headers=auth_headers
    )
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["zone_id"] == "WEST-02"

    paged = client.get("/api/v1/incidents?limit=1&offset=1", headers=auth_headers)
    assert paged.status_code == 200
    assert len(paged.json()) == 1

    hostile_value = client.get(
        "/api/v1/incidents",
        params={"zone_id": "' OR 1=1 --"},
        headers=auth_headers,
    )
    assert hostile_value.status_code == 200
    assert hostile_value.json() == []


def test_overview_and_geojson_snapshot(client: TestClient, auth_headers: dict[str, str]) -> None:
    mapped = create_incident(client, auth_headers)
    unmapped = {
        "title": "Power interruption reported",
        "category": "infrastructure",
        "severity": 2,
        "zone_id": "NORTH-03",
    }
    create_incident(client, auth_headers, unmapped)

    overview = client.get("/api/v1/overview", headers=auth_headers).json()
    assert overview["total_incidents"] == 2
    assert overview["active_incidents"] == 2
    assert overview["by_severity"]["3"] == 1
    assert overview["by_severity"]["2"] == 1
    assert overview["by_zone"] == [
        {"zone_id": "CENTRAL-01", "incident_count": 1},
        {"zone_id": "NORTH-03", "incident_count": 1},
    ]

    snapshot = client.get("/api/v1/twin/snapshot", headers=auth_headers).json()
    assert snapshot["type"] == "FeatureCollection"
    assert len(snapshot["features"]) == 1
    feature = snapshot["features"][0]
    assert feature["properties"]["id"] == mapped["id"]
    assert feature["geometry"]["coordinates"] == [80.9462, 26.8467]


def test_production_disables_writes_without_an_api_key(tmp_path) -> None:
    application = create_app(
        database_path=tmp_path / "production.db",
        api_key=None,
        environment="production",
    )
    with TestClient(application) as production_client:
        response = production_client.post("/api/v1/incidents", json=INCIDENT)
        read_response = production_client.get("/api/v1/overview")
    assert response.status_code == 503
    assert read_response.status_code == 503


def test_production_rejects_short_api_key(tmp_path) -> None:
    try:
        create_app(
            database_path=tmp_path / "weak-key.db",
            api_key="weak-key",
            environment="production",
        )
    except ValueError as error:
        assert "at least 32 characters" in str(error)
    else:
        raise AssertionError("A short production API key must be rejected")


def test_wildcard_cors_origin_is_rejected(tmp_path) -> None:
    try:
        create_app(
            database_path=tmp_path / "wildcard-cors.db",
            environment="test",
            cors_origins=["*"],
        )
    except ValueError as error:
        assert "wildcard is not allowed" in str(error)
    else:
        raise AssertionError("Wildcard CORS must be rejected")


def test_cors_allows_only_configured_normalized_origin(tmp_path) -> None:
    application = create_app(
        database_path=tmp_path / "cors.db",
        api_key="cors-test-key",
        environment="test",
        cors_origins=["https://trusted.example/", "https://trusted.example"],
    )
    assert application.state.settings.cors_origins == ("https://trusted.example",)

    with TestClient(application) as cors_client:
        allowed = cors_client.options(
            "/api/v1/overview",
            headers={
                "Origin": "https://trusted.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        blocked = cors_client.options(
            "/api/v1/overview",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "https://trusted.example"
    assert blocked.status_code == 400
    assert "access-control-allow-origin" not in blocked.headers


def test_cors_rejects_paths_unsupported_schemes_and_invalid_ports(tmp_path) -> None:
    for invalid_origin in (
        "https://trusted.example/api",
        "ftp://trusted.example",
        "https://trusted.example:invalid",
    ):
        try:
            create_app(
                database_path=tmp_path / "invalid-cors.db",
                environment="test",
                cors_origins=[invalid_origin],
            )
        except ValueError:
            continue
        raise AssertionError(f"Invalid CORS origin was accepted: {invalid_origin}")


def test_in_memory_database_persists_across_request_connections() -> None:
    application = create_app(
        database_path=":memory:",
        api_key="memory-test-key",
        environment="test",
    )
    headers = {"X-API-Key": "memory-test-key"}
    with TestClient(application) as memory_client:
        created = create_incident(memory_client, headers)
        fetched = memory_client.get(
            f"/api/v1/incidents/{created['id']}",
            headers=headers,
        )
        events = memory_client.get(
            f"/api/v1/incidents/{created['id']}/events",
            headers=headers,
        )

    assert fetched.status_code == 200
    assert fetched.json()["id"] == created["id"]
    assert events.status_code == 200
    assert len(events.json()) == 1


def test_data_persists_after_application_restart(tmp_path) -> None:
    database_path = tmp_path / "persistent.db"
    first_app = create_app(database_path=database_path, api_key="same-key", environment="test")
    with TestClient(first_app) as first_client:
        headers = {"X-API-Key": "same-key"}
        created = create_incident(first_client, headers)
        transition = first_client.patch(
            f"/api/v1/incidents/{created['id']}/status",
            json={"status": "acknowledged"},
            headers=headers,
        )
        assert transition.status_code == 200

    second_app = create_app(database_path=database_path, api_key="same-key", environment="test")
    with TestClient(second_app) as second_client:
        response = second_client.get(
            f"/api/v1/incidents/{created['id']}",
            headers={"X-API-Key": "same-key"},
        )
        events = second_client.get(
            f"/api/v1/incidents/{created['id']}/events",
            headers={"X-API-Key": "same-key"},
        )
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]
    assert events.status_code == 200
    assert [event["to_status"] for event in events.json()] == ["open", "acknowledged"]



def test_incident_csv_export_is_authenticated_filtered_and_formula_safe(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    create_incident(client, auth_headers)
    formula_title = '=HYPERLINK("https://attacker.example","open")'
    filtered_incident = {
        **INCIDENT,
        "title": formula_title,
        "severity": 5,
        "zone_id": "WEST-02",
    }
    create_incident(client, auth_headers, filtered_incident)

    unauthorized = client.get("/api/v1/incidents/export.csv")
    assert unauthorized.status_code == 401

    response = client.get(
        "/api/v1/incidents/export.csv",
        params={"zone_id": "WEST-02", "severity": 5, "limit": 1000, "offset": 0},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert 'attachment; filename="pulse-incidents.csv"' in response.headers[
        "content-disposition"
    ]

    records = list(csv.reader(io.StringIO(response.text)))
    assert records[0] == [
        "id",
        "title",
        "category",
        "severity",
        "status",
        "description",
        "zone_id",
        "latitude",
        "longitude",
        "reported_at",
        "updated_at",
    ]
    assert len(records) == 2
    assert records[1][1] == "'" + formula_title
    assert records[1][3] == "5"
    assert records[1][6] == "WEST-02"

    empty_page = client.get(
        "/api/v1/incidents/export.csv",
        params={"zone_id": "WEST-02", "limit": 1, "offset": 1},
        headers=auth_headers,
    )
    assert empty_page.status_code == 200
    assert len(list(csv.reader(io.StringIO(empty_page.text)))) == 1

    oversized_page = client.get(
        "/api/v1/incidents/export.csv",
        params={"limit": 10001},
        headers=auth_headers,
    )
    assert oversized_page.status_code == 422



def test_operator_console_and_first_party_assets_are_served(client: TestClient) -> None:
    console = client.get("/console")
    script = client.get("/assets/app.js")
    stylesheet = client.get("/assets/app.css")

    assert console.status_code == 200
    assert console.headers["content-type"].startswith("text/html")
    assert 'src="/assets/app.js"' in console.text
    assert 'href="/assets/app.css"' in console.text
    assert '<dialog id="history-dialog"' in console.text
    assert "default-src 'self'" in console.headers["content-security-policy"]
    assert "Content-Security-Policy" in script.headers
    assert script.status_code == 200
    assert script.headers["content-type"].split(";")[0] in {"text/javascript", "application/javascript"}
    assert "sessionStorage" in script.text
    assert 'elements.apiKey.value = ""' in script.text
    connect_start = script.text.index("async function connect()")
    connect_success = script.text.index("await loadDashboard(true)", connect_start)
    key_persisted = script.text.index('sessionStorage.setItem("pulse.apiKey"', connect_start)
    assert key_persisted > connect_success
    assert "textContent" in script.text
    assert "showModal" in script.text
    assert "/events?limit=100&offset=0" in script.text
    assert stylesheet.status_code == 200
    assert stylesheet.headers["content-type"].startswith("text/css")


def test_incident_search_and_pagination_metadata(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    create_incident(client, auth_headers)
    create_incident(
        client,
        auth_headers,
        {
            **INCIDENT,
            "title": "Water supply disruption",
            "description": "Water interruption in the western sector.",
            "zone_id": "WEST-02",
        },
    )
    create_incident(
        client,
        auth_headers,
        {
            **INCIDENT,
            "title": "Power interruption",
            "category": "infrastructure",
            "zone_id": "NORTH-03",
        },
    )

    first_page = client.get(
        "/api/v1/incidents",
        params={"limit": 2, "offset": 0},
        headers=auth_headers,
    )
    assert first_page.status_code == 200
    assert len(first_page.json()) == 2
    assert first_page.headers["x-total-count"] == "3"
    assert first_page.headers["x-has-more"] == "true"

    second_page = client.get(
        "/api/v1/incidents",
        params={"limit": 2, "offset": 2},
        headers=auth_headers,
    )
    assert len(second_page.json()) == 1
    assert second_page.headers["x-total-count"] == "3"
    assert second_page.headers["x-has-more"] == "false"

    searched = client.get(
        "/api/v1/incidents",
        params={"q": "WATER", "limit": 25, "offset": 0},
        headers=auth_headers,
    )
    assert searched.status_code == 200
    assert len(searched.json()) == 1
    assert searched.json()[0]["zone_id"] == "WEST-02"
    assert searched.headers["x-total-count"] == "1"
    assert searched.headers["x-has-more"] == "false"

    exported = client.get(
        "/api/v1/incidents/export.csv",
        params={"q": "water", "limit": 100},
        headers=auth_headers,
    )
    assert exported.status_code == 200
    assert "Water supply disruption" in exported.text
    assert "Road obstruction at junction" not in exported.text



def test_fastapi_api_documentation_remains_usable_with_console_csp(client: TestClient) -> None:
    swagger = client.get("/docs")
    redoc = client.get("/redoc")

    assert swagger.status_code == 200
    assert "swagger-ui" in swagger.text
    assert "content-security-policy" not in swagger.headers
    assert redoc.status_code == 200
    assert "redoc" in redoc.text.lower()
    assert "content-security-policy" not in redoc.headers
