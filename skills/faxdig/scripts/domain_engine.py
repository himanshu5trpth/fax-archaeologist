"""Domain engine for Fax Archaeologist (faxdig)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from evidence_store import EvidenceStore, SourceRecord, TenantIsolationError
from neurosymbolic import (
    GateDecision,
    GateInput,
    KGNode,
    KnowledgeHyperGraph,
    QualifiedRelation,
    WorkflowDAG,
    check_required_event,
    draft_gate,
    sanitize_untrusted_text,
)
from ontology_io import export_jsonld, validate_graph_shapes

SKILL_NAME = 'Fax Archaeologist'
SKILL_SLUG = 'fax-archaeologist'
ALIAS = 'faxdig'
VERSION = "0.1.0"
QUIP = "Excavating 14-page upside-down faxes so nobody files Uncle Bob's knee X-ray in Aunt Clara's chart."


def run_workflow(
    data: Dict[str, Any],
    subcommand: str = 'inspect',
    dry_run: bool = False,
    config: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    tenant_id = str(data.get("tenant_id") or (config or {}).get("tenant_id") or "")
    subject_id = str(data.get("subject_id") or "")
    policy_version = data.get("policy_version")
    feed_current = bool(data.get("feed_current", False))
    scope_complete = bool(data.get("scope_complete", False))

    if not tenant_id:
        raise TenantIsolationError("Missing tenant_id; cross-tenant guard blocked execution.")

    store = EvidenceStore(tenant_id=tenant_id)
    graph = KnowledgeHyperGraph(tenant_id=tenant_id)
    dag = WorkflowDAG()

    pages = data.get("pages", [])
    tokens = set()
    seen_hashes = {}
    duplicates = []
    findings = []
    for p in pages:
        pg = p["page"]
        tok = p.get("patient_token", "UNKNOWN")
        tokens.add(tok)
        h = p["sha256"]
        clean_text = sanitize_untrusted_text(p.get("text", ""))
        rec = SourceRecord(tenant_id=tenant_id, subject_id=subject_id, record_id=f"page-{pg}", record_type="FaxPage", version="1", effective_at="2026-12-10T08:00:00Z", recorded_at="2026-12-10T08:00:00Z", payload={"text": clean_text, "sha256": h})
        store.add_record(rec)
        graph.add_node(KGNode(f"page-{pg}", "DocumentPage", f"Page {pg} ({p.get('doc_type', 'unknown')})", {"patient_token": tok}))
        if h in seen_hashes:
            duplicates.append((pg, seen_hashes[h]))
            findings.append({"kind": "duplicate_page", "status": "observed", "item": f"page-{pg}", "detail": f"Exact hash match with page {seen_hashes[h]}; candidate duplicate.", "owner": "him-staff"})
        else:
            seen_hashes[h] = pg

    mixed = len(tokens - {"UNKNOWN"}) > 1
    if mixed:
        findings.append({"kind": "mixed_patient_quarantine", "status": "conflicting", "item": subject_id, "detail": f"Conflicting patient tokens in batch ({', '.join(sorted(tokens))}); quarantined, zero chart attachment.", "owner": "him-supervisor"})
        graph.add_hyperedge(QualifiedRelation(f"quarantine-{subject_id}", "BatchQuarantine", {"batch": subject_id, "tokens": ",".join(sorted(tokens))}, tuple(f"page-{p['page']}" for p in pages), "fax-intake", str(policy_version or "v1"), "conflicting"))
    else:
        tok = next(iter(tokens), "UNKNOWN")
        findings.append({"kind": "routing_proposal", "status": "observed", "item": subject_id, "detail": f"Proposed single-patient bundle ({len(pages)} pages) for {tok}; awaits staff confirmation.", "owner": "him-staff"})

    decision = draft_gate(GateInput(
        tenant_matches=True,
        subject_verified=not mixed and bool(tokens - {"UNKNOWN"}),
        authorized=True,
        source_current=feed_current,
        evidence_complete=scope_complete,
        conflict_present=mixed,
        policy_version_known=bool(policy_version),
    ))

    repo_root = Path(__file__).resolve().parents[3]
    ctx_path = repo_root / "ontology" / "context.jsonld"
    if not ctx_path.exists():
        ctx_path = Path(__file__).resolve().parents[1] / "assets" / "context.jsonld"
    jsonld = export_jsonld(graph, ctx_path)
    shape_errors = validate_graph_shapes(jsonld)
    if shape_errors:
        decision = GateDecision.REVIEW

    return {
        "skill": SKILL_NAME,
        "slug": SKILL_SLUG,
        "alias": ALIAS,
        "version": VERSION,
        "subcommand": subcommand,
        "dry_run": dry_run,
        "tenant_id": tenant_id,
        "subject_id": subject_id,
        "decision": decision.value,
        "feed_current": feed_current,
        "scope_complete": scope_complete,
        "findings": findings,
        "shape_errors": shape_errors,
        "record_count": len(store.all_records()),
        "node_count": len(graph.nodes),
        "hyperedge_count": len(graph.hyperedges),
        "jsonld": jsonld,
    }
