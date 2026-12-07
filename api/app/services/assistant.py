"""Grounded multi-step AI/logical decision assistant with deterministic fallback."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.weather import fetch_weather_summary
from app.core.config import Settings
from app.db.models import (
    AffectedArea,
    Alert,
    DamageObservation,
    Event,
    EvidenceAsset,
    ImpactAssessment,
    Observation,
    OptimisationRun,
    PriorityAssessment,
    ReferenceLayer,
    Task,
    TeamAssignment,
)
from app.services.damage_cost import estimate_land_damage_costs

PROMPT_VERSION = "nrsc-agentic-v2"


def run_grounded_assistant(
    db: Session,
    *,
    event: Event,
    question: str,
    settings: Settings,
) -> Dict[str, Any]:
    """Run a 4-agent NRSC/ISRO-aligned grounded orchestrator over saved event facts."""
    evidence_count = len(db.execute(select(EvidenceAsset).where(EvidenceAsset.event_id == event.id)).scalars().all())
    areas = db.execute(select(AffectedArea).where(AffectedArea.event_id == event.id)).scalars().all()
    damage_obs = db.execute(select(DamageObservation).where(DamageObservation.event_id == event.id)).scalars().all()
    impacts = db.execute(select(ImpactAssessment).where(ImpactAssessment.event_id == event.id)).scalars().all()
    priorities = (
        db.execute(
            select(PriorityAssessment)
            .where(PriorityAssessment.event_id == event.id)
            .order_by(PriorityAssessment.rank.asc().nullslast())
        )
        .scalars()
        .all()
    )
    opt_runs = (
        db.execute(
            select(OptimisationRun)
            .where(OptimisationRun.event_id == event.id)
            .order_by(OptimisationRun.created_at.desc())
        )
        .scalars()
        .all()
    )
    closures = (
        db.execute(
            select(Observation)
            .where(Observation.event_id == event.id, Observation.observation_type == "road_closure")
        )
        .scalars()
        .all()
    )
    tasks = db.execute(select(Task).where(Task.event_id == event.id)).scalars().all()
    assignments = db.execute(select(TeamAssignment).where(TeamAssignment.event_id == event.id)).scalars().all()
    alerts = db.execute(select(Alert).where(Alert.event_id == event.id)).scalars().all()
    ref_layers = db.execute(select(ReferenceLayer).where(ReferenceLayer.event_id == event.id)).scalars().all()
    roads = [r for r in ref_layers if r.layer_type == "road_network"]

    from app.services.geospatial import geometry_centroid_lonlat

    lon, lat = geometry_centroid_lonlat(event.area_of_interest)
    wx = fetch_weather_summary(settings.weather_provider, latitude=lat, longitude=lon)

    proposed_areas = [a for a in areas if a.review_status == "proposed"]
    accepted_areas = [a for a in areas if a.review_status in {"accepted", "edited"}]
    saved_plans = [r for r in opt_runs if r.is_saved_plan]
    proposed_assigns = [a for a in assignments if a.status == "proposed"]
    draft_alerts = [a for a in alerts if a.status == "draft"]

    # Baseline parametric rebuild cost from stored reference facilities & roads
    baseline_cost = estimate_land_damage_costs(
        buildings=[],
        reference_layers=ref_layers,
        affected_areas=areas,
        currency="INR",
        regional_cost_index=1.0,
    )
    ref_rebuild_inr = baseline_cost["summary"]["total_rebuild_cost"]
    exposed_pop = sum(int(i.population_estimate or 0) for i in impacts)

    # Specialized Agent Outputs (NRSC / ISRO Multimodal Agentic AI Framework)
    seg_mode = "trained_weights" if settings.flood_model_path else "not_configured"
    dmg_mode = "trained_weights" if settings.damage_model_path else "not_configured"
    accepted_dmg = [d for d in damage_obs if d.review_state == "accepted"]

    agents: List[Dict[str, Any]] = [
        {
            "agent_name": "Imagery & EO Detection Agent",
            "role": "SAR / Optical / UAV Evidence & Damage Interpretation",
            "status": "reviewed" if (accepted_areas or accepted_dmg) else "pending_review",
            "findings": [
                f"{evidence_count} uploaded/registered EO/UAV/GeoJSON evidence asset(s) linked to event '{event.name}'.",
                f"Flood sectors: {len(accepted_areas)} human-reviewed, {len(proposed_areas)} proposed awaiting analyst check.",
                f"Building damage detections: {len(damage_obs)} total ({len(accepted_dmg)} accepted); flood_seg={seg_mode}, xview2_dmg={dmg_mode}.",
            ],
            "recommendation": (
                f"Verify {len(proposed_areas)} pending polygon(s) in '3. Review' or upload UAV/post-event imagery in '2. Evidence'."
                if proposed_areas
                else "EO polygons reviewed; ready for exposure & rebuild cost aggregation."
            ),
        },
        {
            "agent_name": "Damage & Rebuild Cost Agent",
            "role": "Public/Private Infrastructure Loss & Parametric Rebuild Estimation",
            "status": "computed" if impacts else "needs_exposure_run",
            "findings": [
                f"Estimated exposed population across reviewed impact records: {exposed_pop:,} people ({len(impacts)} sector impact record(s)).",
                f"Stored reference public facilities & road network rebuild baseline: INR {ref_rebuild_inr:,.0f} (excluding un-scanned OSM private buildings).",
            ],
            "recommendation": "On '1. Map', click '+ Real Buildings' then 'Estimate Building/Infra Cost' to compute exact per-building rebuild budgets & days across all public/private structures.",
        },
        {
            "agent_name": "Spatial Accessibility & Routing Agent",
            "role": "Road Network Closures, Street Rerouting & Weather Constraints",
            "status": "closure_alert" if closures else "clear_in_records",
            "findings": [
                f"{len(closures)} active road_closure report(s) monitored across {len(roads)} reference road corridor(s) (provider={settings.routing_provider}).",
                (
                    f"Weather ({wx.payload['source_name']}): rain={wx.payload.get('rain_mm')} mm, 24h forecast={wx.payload.get('precipitation_24h_forecast_mm')} mm."
                    if wx.status == "ok" and wx.payload
                    else f"Weather feed status: {wx.status} ({wx.provider})."
                ),
            ],
            "recommendation": (
                "Use 'Custom Directions & Reroute' on '1. Map' for turn-by-turn OpenStreetMap street detours bypassing roadblocks (visual verification required before travel)."
                if closures or settings.routing_provider == "osrm_street"
                else "Verify road accessibility on '1. Map' before dispatching response convoys."
            ),
        },
        {
            "agent_name": "Coordinator & Resource Planning Agent",
            "role": "Priority Ranking, OR-Tools Allocation & Human Approval Gates",
            "status": "saved_plan" if saved_plans else "action_required",
            "findings": [
                (
                    f"Top priority sector: score={priorities[0].overridden_score or priorities[0].score}, rank=1."
                    if priorities
                    else "Priority scores have not been computed yet."
                ),
                f"Cost optimisation runs: {len(opt_runs)} ({len(saved_plans)} saved); Teams proposals pending approval: {len(proposed_assigns)}; Draft alerts: {len(draft_alerts)}.",
            ],
            "recommendation": "All dispatches and public alerts require explicit human Approver sign-off (never automated).",
        },
    ]

    # Logical reasoning chain strictly grounded in saved DB facts
    reasoning_chain: List[str] = [
        f"Event '{event.name}' is '{event.status}' (data_mode={event.data_mode}, freshness={event.freshness}).",
        f"Evidence & Areas: {evidence_count} evidence asset(s); {len(accepted_areas)} accepted/edited sector(s), {len(proposed_areas)} pending review.",
    ]
    if priorities:
        top = priorities[0]
        top_name = next((a.name for a in areas if a.id == top.area_id), top.area_id[:8])
        reasoning_chain.append(
            f"Top Priority: '{top_name}' (score={top.overridden_score or top.score}, coverage={round(top.coverage * 100)}%, status={top.status})."
        )
    else:
        reasoning_chain.append("Priority gap: No priority assessment computed yet; exposure & priority calculation is required.")

    if closures:
        notes = "; ".join(c.notes or "Road blocked" for c in closures)
        reasoning_chain.append(
            f"Roadblock Alert: {len(closures)} active road_closure report(s) ({notes}) across {len(roads)} road segment(s) -> street routing detours around blocked corridors."
        )
    reasoning_chain.append(
        f"Reference Rebuild Baseline: INR {ref_rebuild_inr:,.0f} across saved critical facilities & roads (+ per-building OSM scan available on Map)."
    )
    if opt_runs:
        latest = opt_runs[0]
        reasoning_chain.append(
            f"Latest Cost Plan '{latest.scenario_name}': status={latest.solver_status}, total={latest.cost_total} {latest.currency}, saved={latest.is_saved_plan}."
        )
    if wx.status == "ok" and wx.payload:
        reasoning_chain.append(
            f"Weather ({wx.payload['source_name']}): rain={wx.payload.get('rain_mm')}mm, 24h forecast={wx.payload.get('precipitation_24h_forecast_mm')}mm."
        )

    # Context-aware ordered next steps
    next_steps: List[str] = []
    q_lower = question.lower()
    if proposed_areas:
        next_steps.append(f"Step 1 (Review): Open '3. Review' and accept/reject/edit the {len(proposed_areas)} unreviewed sector(s).")
    if not impacts or not priorities:
        next_steps.append("Step 2 (Priority): Open '4. Priority' and click 'Compute Exposure, Risk & Priority'.")
    if not saved_plans:
        next_steps.append("Step 3 (Cost Plan): Open '5. Cost Plan', run OR-Tools CBC, and save the reviewed allocation plan.")
    if closures or "route" in q_lower or "road" in q_lower or "direction" in q_lower:
        next_steps.append(
            f"Step 4 (Street Rerouting): Open 'Custom Directions & Reroute' on '1. Map' for turn-by-turn street instructions bypassing the {len(closures)} reported roadblock(s)."
        )
    if "damage" in q_lower or "building" in q_lower or "cost" in q_lower or "rebuild" in q_lower:
        next_steps.append(
            "Step (Building Rebuild Cost): On '1. Map', click '+ Real Buildings', then click any building or run 'Estimate Building/Infra Cost' for structural + MEP + debris rebuild breakdown."
        )
    if tasks and not assignments:
        next_steps.append("Step 5 (Teams): Open '6. Teams & Routes' and click 'Generate Proposals' for open tasks.")
    if proposed_assigns:
        next_steps.append(
            f"Step 6 (Approver Gate): Have an Approver review the {len(proposed_assigns)} proposed team assignment(s) (no autonomous dispatch)."
        )
    if draft_alerts:
        next_steps.append(
            f"Step 7 (Alert Gate): Open '7. Alerts' as Approver to approve and explicitly confirm send for {len(draft_alerts)} draft alert(s)."
        )
    if not next_steps:
        next_steps.append("All Phase 1 & Phase 2 stages have saved records. Monitor '7. Alerts' observations and weather updates.")

    agent_digest = "\n".join(
        f"[{a['agent_name']} ({a['status']})]: " + " ".join(a["findings"]) + f" -> {a['recommendation']}"
        for a in agents
    )
    deterministic_answer = (
        f"NRSC Multi-Agent Situation Brief ({event.name}):\n{agent_digest}\n\n"
        + "Reasoning Chain:\n"
        + "\n".join(f"- {line}" for line in reasoning_chain)
        + "\n\nRecommended Next Steps:\n"
        + "\n".join(f"{idx + 1}. {step}" for idx, step in enumerate(next_steps))
    )

    mode = "multi_agent_deterministic_grounded"
    model_used = PROMPT_VERSION
    answer_text = deterministic_answer

    # Optional LLM narrative refinement ONLY when explicitly configured with credentials
    llm_prov = (settings.llm_provider or "none").strip().lower()
    if llm_prov == "openai" and settings.llm_api_key:
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json={
                    "model": settings.llm_model or "gpt-4o-mini",
                    "temperature": 0.1,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a disaster decision-support assistant. Summarize ONLY the provided verified facts "
                                "and next steps clearly for a human coordinator. Never invent numbers, never claim a route is safe, "
                                "and never authorize dispatch."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"Question: {question}\n\nVerified Facts:\n{deterministic_answer}",
                        },
                    ],
                },
                timeout=8.0,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            if content:
                answer_text = content
                mode = "llm_grounded_openai"
                model_used = settings.llm_model or "gpt-4o-mini"
        except Exception:
            # Safe fallback to deterministic grounded synthesis
            mode = "multi_agent_deterministic_fallback"
    elif llm_prov == "gemini" and settings.llm_api_key:
        try:
            model_name = settings.llm_model or "gemini-2.5-flash"
            resp = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={settings.llm_api_key}",
                json={
                    "contents": [
                        {
                            "parts": [
                                {
                                    "text": (
                                        "Summarize ONLY these verified disaster facts and steps clearly without inventing any numbers "
                                        f"or asserting route safety.\n\nQuestion: {question}\n\n{deterministic_answer}"
                                    )
                                }
                            ]
                        }
                    ]
                },
                timeout=8.0,
            )
            resp.raise_for_status()
            parts = resp.json()["candidates"][0]["content"]["parts"]
            if parts and parts[0].get("text"):
                answer_text = parts[0]["text"]
                mode = "llm_grounded_gemini"
                model_used = model_name
        except Exception:
            mode = "multi_agent_deterministic_fallback"

    return {
        "label": "GENERATED — Grounded in saved event records; human review required",
        "mode": mode,
        "prompt_version": PROMPT_VERSION,
        "model_used": model_used,
        "answer": answer_text,
        "agents": agents,
        "reasoning_chain": reasoning_chain,
        "next_steps": next_steps,
        "citations": {
            "event_id": event.id,
            "data_mode": event.data_mode,
            "evidence_count": evidence_count,
            "areas_count": len(areas),
            "closures_count": len(closures),
            "opt_runs_count": len(opt_runs),
            "reference_rebuild_cost_inr": ref_rebuild_inr,
        },
    }
