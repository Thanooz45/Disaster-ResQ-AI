"""Deterministic, explicitly fictional demo dataset seeder."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.provenance import utc_now
from app.core.security import hash_password
from app.db.models import (
    AffectedArea,
    Alert,
    AnalysisJob,
    AuditLog,
    DataSource,
    Demand,
    Depot,
    Event,
    EvidenceAsset,
    Inventory,
    ModelRegistry,
    Observation,
    ReferenceLayer,
    ResourceType,
    ResponseTeam,
    Role,
    Task,
    TeamLocation,
    User,
    UserRole,
)

DEMO_PASSWORD = "DemoPass!2026"

DEMO_USERS = [
    ("viewer@demo.local", "Demo Viewer", "viewer"),
    ("analyst@demo.local", "Demo Analyst", "analyst"),
    ("coordinator@demo.local", "Demo Coordinator", "coordinator"),
    ("approver@demo.local", "Demo Approver", "approver"),
    ("admin@demo.local", "Demo Admin", "admin"),
    ("rescue@demo.local", "Demo Rescue Team", "rescue_team"),
]

# Fixed deterministic UUIDs so repeated seeds and docs stay consistent
DEMO_EVENT_ID = "11111111-1111-4111-8111-111111111101"
DEMO_AREA_LOWLAND_ID = "22222222-2222-4222-8222-222222222201"
DEMO_AREA_EMBANKMENT_ID = "22222222-2222-4222-8222-222222222202"
DEMO_AREA_UNSCORED_ID = "22222222-2222-4222-8222-222222222203"


def seed_demo_data(db: Session, enable_demo_users: bool = True) -> Dict[str, str]:
    """Idempotently seed roles, demo users, fictional flood scenario, and Phase 1/2 fixtures."""
    now = utc_now()

    role_map: Dict[str, Role] = {}
    for role_name, desc in [
        ("viewer", "Read dashboards, maps, and reports"),
        ("analyst", "Create events, upload evidence, run and review analyses"),
        ("coordinator", "Edit priorities, resource plans, teams, tasks, and draft alerts"),
        ("approver", "Approve/decline team assignments and approve/send alerts"),
        ("admin", "Manage users, settings, and integrations"),
        ("data_analyst", "Data ingestion and candidate-feature review"),
        ("disaster_management_officer", "Incident and response-plan approval"),
        ("rescue_team", "View approved assignments and submit field reports"),
    ]:
        role = db.execute(select(Role).where(Role.name == role_name)).scalar_one_or_none()
        if not role:
            role = Role(name=role_name, description=desc)
            db.add(role)
            db.flush()
        role_map[role_name] = role

    coordinator_user = None
    if enable_demo_users:
        for email, display_name, role_name in DEMO_USERS:
            user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
            if not user:
                user = User(
                    email=email,
                    display_name=display_name,
                    password_hash=hash_password(DEMO_PASSWORD),
                    is_active=True,
                )
                db.add(user)
                db.flush()
                db.add(UserRole(user_id=user.id, role_id=role_map[role_name].id))
            if role_name == "coordinator":
                coordinator_user = user
        db.flush()

    existing_event = db.execute(select(Event).where(Event.id == DEMO_EVENT_ID)).scalar_one_or_none()
    if existing_event:
        db.commit()
        return {"event_id": existing_event.id, "seeded": "already_present"}

    # Data sources
    pop_source = DataSource(
        provider="Synthetic Census Sandbox",
        dataset_name="Fictional Ward Population Grid 250m",
        licence="CC-BY-4.0 (Synthetic Demo)",
        coverage="Kalindi Basin Demo AOI",
        resolution="250m grid",
        update_cadence="annual-synthetic",
        configured_state="demo",
    )
    infra_source = DataSource(
        provider="Synthetic Civic GIS",
        dataset_name="Fictional Critical Facilities & Road Network",
        licence="ODbL-compatible (Synthetic Demo)",
        coverage="Kalindi Basin Demo AOI",
        resolution="vector",
        update_cadence="static-demo",
        configured_state="demo",
    )
    db.add_all([pop_source, infra_source])
    db.flush()

    # Model registry (honest unavailable / baseline entries)
    db.add_all(
        [
            ModelRegistry(
                name="unet-flood-seg",
                version="0.0.0-untrained",
                task="flood_segmentation",
                artifact_hash=None,
                artifact_uri=None,
                training_data_ref="None configured",
                preprocessing={"band_order": ["R", "G", "B", "NIR"], "tile_size": 512, "crs": "EPSG:4326"},
                labels=["non_water", "flood_water"],
                status="not_configured",
                limitations=["No verified trained weights configured; demo mode emits synthetic sample polygons only."],
            ),
            ModelRegistry(
                name="risk-baseline",
                version="risk-baseline-v1",
                task="risk_prediction",
                training_data_ref="Deterministic rule baseline (no ML training data)",
                preprocessing={"inputs": ["observed_water_level", "severity_level", "access_isolation"]},
                labels=["low", "moderate", "high", "critical"],
                status="baseline",
                limitations=["Deterministic weighted heuristic; not a calibrated ML forecast."],
            ),
            ModelRegistry(
                name="damage-detector",
                version="0.0.0-not-configured",
                task="damage_detection",
                status="not_configured",
                limitations=["Optional Phase extension; requires labelled pre/post disaster building dataset."],
            ),
        ]
    )

    # Fictional Flood Event
    event = Event(
        id=DEMO_EVENT_ID,
        name="Demo Kalindi Basin Flood (Synthetic)",
        hazard_type="flood",
        status="active",
        area_of_interest={
            "type": "Polygon",
            "coordinates": [[[77.56, 12.94], [77.64, 12.94], [77.64, 13.00], [77.56, 13.00], [77.56, 12.94]]],
        },
        started_at=now - timedelta(hours=3),
        observed_at=now - timedelta(minutes=25),
        received_at=now,
        freshness="current",
        source_name="synthetic_training_scenario",
        data_mode="demo",
        description=(
            "Explicitly fictional demonstration flood scenario across three synthetic river-basin sectors "
            "for testing intelligence, priority scoring, cost optimisation, and human-approved coordination."
        ),
        limitations=[
            "Synthetic demonstration data only — does not represent real flood observations or live casualties.",
            "Population and facility counts are fictional gridded estimates.",
        ],
        created_by=coordinator_user.id if coordinator_user else None,
        version=1,
    )
    db.add(event)
    db.flush()

    # Reference layers: population grid cells, critical facilities, road segments
    db.add_all(
        [
            ReferenceLayer(
                event_id=event.id,
                source_id=pop_source.id,
                layer_type="population_grid",
                name="Fictional Grid Cell — Lowland South",
                geometry={
                    "type": "Polygon",
                    "coordinates": [[[77.57, 12.95], [77.60, 12.95], [77.60, 12.975], [77.57, 12.975], [77.57, 12.95]]],
                },
                properties={"population": 12500, "resolution_m": 250},
                data_mode="demo",
                source_name="Synthetic Census Sandbox",
                observed_at=now - timedelta(days=30),
                received_at=now,
                freshness="current",
                licence="CC-BY-4.0 (Synthetic Demo)",
            ),
            ReferenceLayer(
                event_id=event.id,
                source_id=pop_source.id,
                layer_type="population_grid",
                name="Fictional Grid Cell — East Embankment",
                geometry={
                    "type": "Polygon",
                    "coordinates": [[[77.60, 12.96], [77.63, 12.96], [77.63, 12.985], [77.60, 12.985], [77.60, 12.96]]],
                },
                properties={"population": 6400, "resolution_m": 250},
                data_mode="demo",
                source_name="Synthetic Census Sandbox",
                observed_at=now - timedelta(days=30),
                received_at=now,
                freshness="current",
                licence="CC-BY-4.0 (Synthetic Demo)",
            ),
            ReferenceLayer(
                event_id=event.id,
                source_id=infra_source.id,
                layer_type="critical_facility",
                name="Kalindi Community Clinic (Demo)",
                geometry={"type": "Point", "coordinates": [77.585, 12.962]},
                properties={"category": "clinic"},
                data_mode="demo",
                source_name="Synthetic Civic GIS",
                observed_at=now - timedelta(days=10),
                received_at=now,
                freshness="current",
                licence="ODbL-compatible (Synthetic Demo)",
            ),
            ReferenceLayer(
                event_id=event.id,
                source_id=infra_source.id,
                layer_type="critical_facility",
                name="South Ward Relief Shelter (Demo)",
                geometry={"type": "Point", "coordinates": [77.590, 12.968]},
                properties={"category": "shelter"},
                data_mode="demo",
                source_name="Synthetic Civic GIS",
                observed_at=now - timedelta(days=10),
                received_at=now,
                freshness="current",
                licence="ODbL-compatible (Synthetic Demo)",
            ),
            ReferenceLayer(
                event_id=event.id,
                source_id=infra_source.id,
                layer_type="critical_facility",
                name="East Basin Substation (Demo)",
                geometry={"type": "Point", "coordinates": [77.614, 12.972]},
                properties={"category": "power_substation"},
                data_mode="demo",
                source_name="Synthetic Civic GIS",
                observed_at=now - timedelta(days=10),
                received_at=now,
                freshness="current",
                licence="ODbL-compatible (Synthetic Demo)",
            ),
            ReferenceLayer(
                event_id=event.id,
                source_id=infra_source.id,
                layer_type="road_network",
                name="Central Artery Segment A",
                geometry={"type": "LineString", "coordinates": [[77.570, 12.985], [77.585, 12.975], [77.585, 12.962]]},
                properties={"segment_id": "R1", "speed_kmh": 35},
                data_mode="demo",
                source_name="Synthetic Civic GIS",
                observed_at=now - timedelta(days=5),
                received_at=now,
                freshness="current",
            ),
            ReferenceLayer(
                event_id=event.id,
                source_id=infra_source.id,
                layer_type="road_network",
                name="Bypass Link B",
                geometry={"type": "LineString", "coordinates": [[77.570, 12.985], [77.605, 12.985], [77.615, 12.972], [77.585, 12.962]]},
                properties={"segment_id": "R2", "speed_kmh": 30},
                data_mode="demo",
                source_name="Synthetic Civic GIS",
                observed_at=now - timedelta(days=5),
                received_at=now,
                freshness="current",
            ),
            ReferenceLayer(
                event_id=event.id,
                source_id=infra_source.id,
                layer_type="road_network",
                name="Depot Spur C",
                geometry={"type": "LineString", "coordinates": [[77.575, 12.950], [77.585, 12.962]]},
                properties={"segment_id": "R3", "speed_kmh": 25},
                data_mode="demo",
                source_name="Synthetic Civic GIS",
                observed_at=now - timedelta(days=5),
                received_at=now,
                freshness="current",
            ),
        ]
    )

    # Demo evidence asset + demo analysis job + 2 reviewed affected areas + 1 unscored outer area
    evidence = EvidenceAsset(
        event_id=event.id,
        kind="geojson_footprint",
        filename="demo_kalindi_sar_pass.geojson",
        media_type="application/geo+json",
        size_bytes=512,
        sha256="0" * 64,
        storage_uri="demo://synthetic/demo_kalindi_sar_pass.geojson",
        footprint=event.area_of_interest,
        crs="EPSG:4326",
        captured_at=now - timedelta(minutes=40),
        data_mode="demo",
        source_name="Synthetic SAR Pass Fixture",
        observed_at=now - timedelta(minutes=40),
        received_at=now,
        freshness="current",
        licence="Synthetic Demo",
        upload_status="ready",
        created_by=coordinator_user.id if coordinator_user else None,
    )
    db.add(evidence)
    db.flush()

    job = AnalysisJob(
        event_id=event.id,
        job_type="flood_segmentation",
        evidence_asset_ids=[evidence.id],
        status="succeeded",
        progress=100,
        capability="demo",
        message="Synthetic demo flood extent fixture loaded (no trained PyTorch weights used).",
        model_version="demo-fixture-v1",
        options={"tile_size": 512},
        started_at=now - timedelta(minutes=20),
        completed_at=now - timedelta(minutes=19),
        created_by=coordinator_user.id if coordinator_user else None,
    )
    db.add(job)
    db.flush()

    area_lowland = AffectedArea(
        id=DEMO_AREA_LOWLAND_ID,
        event_id=event.id,
        analysis_job_id=job.id,
        name="Sector A — Lowland Wards (Demo)",
        geometry={
            "type": "Polygon",
            "coordinates": [[[77.575, 12.955], [77.598, 12.955], [77.598, 12.972], [77.575, 12.972], [77.575, 12.955]]],
        },
        area_class="severe_inundation",
        severity_level=84.0,
        access_isolation_score=72.0,
        area_m2=4_700_000.0,
        confidence=None,
        review_status="accepted",
        is_original_model_output=True,
        model_version="demo-fixture-v1",
        limitations=["Synthetic polygon fixture; confidence omitted because no calibrated model ran."],
        data_mode="demo",
        source_name="Synthetic SAR Pass Fixture",
        observed_at=now - timedelta(minutes=40),
        received_at=now,
        freshness="current",
    )
    area_embankment = AffectedArea(
        id=DEMO_AREA_EMBANKMENT_ID,
        event_id=event.id,
        analysis_job_id=job.id,
        name="Sector B — East Embankment (Demo)",
        geometry={
            "type": "Polygon",
            "coordinates": [[[77.605, 12.965], [77.624, 12.965], [77.624, 12.980], [77.605, 12.980], [77.605, 12.965]]],
        },
        area_class="moderate_inundation",
        severity_level=62.0,
        access_isolation_score=45.0,
        area_m2=3_400_000.0,
        confidence=None,
        review_status="accepted",
        is_original_model_output=True,
        model_version="demo-fixture-v1",
        limitations=["Synthetic polygon fixture; confidence omitted because no calibrated model ran."],
        data_mode="demo",
        source_name="Synthetic SAR Pass Fixture",
        observed_at=now - timedelta(minutes=40),
        received_at=now,
        freshness="current",
    )
    area_unscored = AffectedArea(
        id=DEMO_AREA_UNSCORED_ID,
        event_id=event.id,
        analysis_job_id=job.id,
        name="Sector C — Outer Fringe (No Sensor Coverage)",
        geometry={
            "type": "Polygon",
            "coordinates": [[[77.562, 12.986], [77.574, 12.986], [77.574, 12.996], [77.562, 12.996], [77.562, 12.986]]],
        },
        area_class="suspected_inundation",
        severity_level=None,
        access_isolation_score=None,
        area_m2=1_400_000.0,
        confidence=None,
        review_status="proposed",
        is_original_model_output=True,
        model_version="demo-fixture-v1",
        limitations=["Outside population grid and facility reference coverage; demonstrates unscored state."],
        data_mode="demo",
        source_name="Synthetic SAR Pass Fixture",
        observed_at=now - timedelta(minutes=40),
        received_at=now,
        freshness="current",
    )
    db.add_all([area_lowland, area_embankment, area_unscored])
    db.flush()

    # Resources, depots, inventory, and demands
    rt_water = ResourceType(
        name="Clean Water Kit (20L)",
        unit="kit",
        category="water_sanitation",
        currency="INR",
        default_unit_cost=450.0,
        is_integer_unit=True,
    )
    rt_food = ResourceType(
        name="Emergency Ration Pack",
        unit="pack",
        category="food",
        currency="INR",
        default_unit_cost=650.0,
        is_integer_unit=True,
    )
    rt_med = ResourceType(
        name="First-Aid Medical Kit",
        unit="kit",
        category="medical",
        currency="INR",
        default_unit_cost=1200.0,
        is_integer_unit=True,
    )
    db.add_all([rt_water, rt_food, rt_med])
    db.flush()

    depot_central = Depot(
        name="Central Relief Depot (Demo)",
        geometry={"type": "Point", "coordinates": [77.575, 12.950]},
        status="active",
        capacity_metadata={"max_pallets": 400},
        data_mode="demo",
        source_name="Synthetic Logistics Registry",
        observed_at=now - timedelta(minutes=15),
        received_at=now,
        freshness="current",
    )
    depot_north = Depot(
        name="North Staging Hub (Demo)",
        geometry={"type": "Point", "coordinates": [77.610, 12.990]},
        status="active",
        capacity_metadata={"max_pallets": 250},
        data_mode="demo",
        source_name="Synthetic Logistics Registry",
        observed_at=now - timedelta(minutes=15),
        received_at=now,
        freshness="current",
    )
    db.add_all([depot_central, depot_north])
    db.flush()

    db.add_all(
        [
            Inventory(depot_id=depot_central.id, resource_type_id=rt_water.id, quantity=300, reserved_quantity=0, unit_cost=450.0, currency="INR"),
            Inventory(depot_id=depot_central.id, resource_type_id=rt_food.id, quantity=200, reserved_quantity=0, unit_cost=650.0, currency="INR"),
            Inventory(depot_id=depot_central.id, resource_type_id=rt_med.id, quantity=60, reserved_quantity=0, unit_cost=1200.0, currency="INR"),
            Inventory(depot_id=depot_north.id, resource_type_id=rt_water.id, quantity=180, reserved_quantity=0, unit_cost=480.0, currency="INR"),
            Inventory(depot_id=depot_north.id, resource_type_id=rt_food.id, quantity=150, reserved_quantity=0, unit_cost=670.0, currency="INR"),
            Inventory(depot_id=depot_north.id, resource_type_id=rt_med.id, quantity=40, reserved_quantity=0, unit_cost=1250.0, currency="INR"),
        ]
    )

    db.add_all(
        [
            Demand(
                event_id=event.id,
                area_id=area_lowland.id,
                resource_type_id=rt_water.id,
                requested_quantity=260,
                priority_weight=1.5,
                assumptions="Estimated 1 kit per 50 exposed residents over 48h (synthetic).",
                entered_by=coordinator_user.id if coordinator_user else None,
            ),
            Demand(
                event_id=event.id,
                area_id=area_lowland.id,
                resource_type_id=rt_food.id,
                requested_quantity=180,
                priority_weight=1.4,
                assumptions="48h household ration estimate (synthetic).",
                entered_by=coordinator_user.id if coordinator_user else None,
            ),
            Demand(
                event_id=event.id,
                area_id=area_embankment.id,
                resource_type_id=rt_water.id,
                requested_quantity=150,
                priority_weight=1.1,
                assumptions="Estimated 48h emergency supply (synthetic).",
                entered_by=coordinator_user.id if coordinator_user else None,
            ),
            Demand(
                event_id=event.id,
                area_id=area_embankment.id,
                resource_type_id=rt_med.id,
                requested_quantity=50,
                priority_weight=1.2,
                assumptions="Clinic resupply assumption (synthetic).",
                entered_by=coordinator_user.id if coordinator_user else None,
            ),
        ]
    )

    # Phase 2: Response teams, locations, tasks, observations, and draft alert
    t1 = ResponseTeam(
        name="Swift Water Unit Alpha (Demo)",
        callsign="SWU-ALPHA",
        capabilities=["water_rescue", "evacuation"],
        capacity=8,
        status="available",
        base_geometry={"type": "Point", "coordinates": [77.570, 12.985]},
        contact_ref="demo-radio-ch-1",
        data_mode="demo",
        source_name="demo_team_registry",
    )
    t2 = ResponseTeam(
        name="Medical Triage Support Bravo (Demo)",
        callsign="MED-BRAVO",
        capabilities=["medical_support", "shelter_ops"],
        capacity=6,
        status="available",
        base_geometry={"type": "Point", "coordinates": [77.575, 12.950]},
        contact_ref="demo-radio-ch-2",
        data_mode="demo",
        source_name="demo_team_registry",
    )
    t3 = ResponseTeam(
        name="Logistics Relief Charlie (Demo)",
        callsign="LOG-CHARLIE",
        capabilities=["supply_delivery", "water_rescue"],
        capacity=5,
        status="available",
        base_geometry={"type": "Point", "coordinates": [77.610, 12.990]},
        contact_ref="demo-radio-ch-3",
        data_mode="demo",
        source_name="demo_team_registry",
    )
    t4_stale = ResponseTeam(
        name="Reserve Unit Delta (Stale Location)",
        callsign="RES-DELTA",
        capabilities=["water_rescue"],
        capacity=4,
        status="available",
        base_geometry={"type": "Point", "coordinates": [77.630, 12.945]},
        contact_ref="demo-radio-ch-4",
        data_mode="demo",
        source_name="demo_team_registry",
    )
    db.add_all([t1, t2, t3, t4_stale])
    db.flush()

    db.add_all(
        [
            TeamLocation(team_id=t1.id, geometry={"type": "Point", "coordinates": [77.570, 12.985]}, observed_at=now - timedelta(minutes=10), received_at=now, source_name="demo_gps_ping", freshness="current"),
            TeamLocation(team_id=t2.id, geometry={"type": "Point", "coordinates": [77.575, 12.950]}, observed_at=now - timedelta(minutes=12), received_at=now, source_name="demo_gps_ping", freshness="current"),
            TeamLocation(team_id=t3.id, geometry={"type": "Point", "coordinates": [77.610, 12.990]}, observed_at=now - timedelta(minutes=15), received_at=now, source_name="demo_gps_ping", freshness="current"),
            TeamLocation(team_id=t4_stale.id, geometry={"type": "Point", "coordinates": [77.630, 12.945]}, observed_at=now - timedelta(hours=8), received_at=now, source_name="demo_gps_ping", freshness="stale"),
        ]
    )

    db.add_all(
        [
            Task(
                event_id=event.id,
                area_id=area_lowland.id,
                task_type="evacuation_support",
                title="Boat Evacuation — Sector A Lowland Wards",
                priority=1,
                required_capability="water_rescue",
                required_people=4,
                status="open",
                created_by=coordinator_user.id if coordinator_user else None,
            ),
            Task(
                event_id=event.id,
                area_id=area_lowland.id,
                task_type="medical_support",
                title="Mobile Clinic Staffing — South Ward Shelter",
                priority=2,
                required_capability="medical_support",
                required_people=4,
                status="open",
                created_by=coordinator_user.id if coordinator_user else None,
            ),
            Task(
                event_id=event.id,
                area_id=area_embankment.id,
                task_type="supply_delivery",
                title="Water & Kit Drop — Sector B East Embankment",
                priority=3,
                required_capability="supply_delivery",
                required_people=3,
                status="open",
                created_by=coordinator_user.id if coordinator_user else None,
            ),
        ]
    )

    # Observations including a timestamped road closure on Segment R1 so routing demonstrates bypass R2!
    db.add_all(
        [
            Observation(
                event_id=event.id,
                observation_type="water_level",
                geometry={"type": "Point", "coordinates": [77.586, 12.963]},
                value=1.85,
                unit="m",
                notes="Synthetic gauge reading in Lowland Ward (demo).",
                observed_at=now - timedelta(minutes=20),
                received_at=now,
                source_name="Synthetic Gauge Station #1",
                data_mode="demo",
                freshness="current",
                review_status="reviewed",
            ),
            Observation(
                event_id=event.id,
                observation_type="road_closure",
                geometry={"type": "Point", "coordinates": [77.585, 12.975]},
                value=1.0,
                unit="closed",
                notes="Segment R1 flooded per synthetic patrol report; bypass via R2.",
                observed_at=now - timedelta(minutes=18),
                received_at=now,
                source_name="Synthetic Field Report",
                data_mode="demo",
                freshness="current",
                review_status="reviewed",
            ),
        ]
    )

    db.add(
        Alert(
            event_id=event.id,
            audience="Sector A & B Residents (Demo)",
            channel="mock_outbox",
            language="en",
            title="[DEMO] Flood Water Advisory — Kalindi Basin",
            body=(
                "DEMO ADVISORY: Rising water levels (1.85m synthetic gauge) observed in Sector A Lowland Wards. "
                "Central Artery R1 is reported flooded. Verify local official guidance before travel."
            ),
            source_facts=["Synthetic Gauge Station #1 (1.85m)", "Sector A Lowland Wards reviewed area"],
            data_mode="demo",
            expires_at=now + timedelta(hours=12),
            status="draft",
            created_by=coordinator_user.id if coordinator_user else None,
        )
    )

    db.add(
        AuditLog(
            actor_id=coordinator_user.id if coordinator_user else None,
            actor_email=coordinator_user.email if coordinator_user else "system",
            action="DEMO_SEED_INITIALIZED",
            entity_type="event",
            entity_id=event.id,
            reason="Initial deterministic fictional demo scenario seeded.",
        )
    )

    db.commit()
    return {"event_id": event.id, "seeded": "created"}


if __name__ == "__main__":
    from app.db.session import SessionLocal

    session = SessionLocal()
    try:
        res = seed_demo_data(session, enable_demo_users=True)
        print(f"Seed result: {res}")
    finally:
        session.close()
