"""Admin observability and per-user agent performance API."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_admin
from app.core.config import get_settings
from app.core.db import get_db
from app.models.rti import AgentEvalRun, RTIApplication
from app.models.user import User

router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


def _mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    local, domain = email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def _mask_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    if len(phone) <= 4:
        return "****"
    return f"{'*' * (len(phone) - 4)}{phone[-4:]}"


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


@router.get("/overview")
async def admin_overview(
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return aggregate user, RTI funnel, and agent telemetry metrics."""
    total_users = (await db.execute(select(func.count(User.id)))).scalar_one() or 0
    active_users = (
        await db.execute(select(func.count(func.distinct(RTIApplication.user_id))).where(RTIApplication.user_id.isnot(None)))
    ).scalar_one() or 0

    over_time_rows = (
        await db.execute(
            select(
                func.date(RTIApplication.created_at).label("day"),
                func.count(RTIApplication.id).label("count"),
            )
            .group_by(func.date(RTIApplication.created_at))
            .order_by(func.date(RTIApplication.created_at))
        )
    ).all()
    requests_over_time = [{"date": str(row.day), "count": int(row.count)} for row in over_time_rows]

    funnel_rows = (
        await db.execute(
            select(RTIApplication.status, func.count(RTIApplication.id)).group_by(RTIApplication.status)
        )
    ).all()
    stage_funnel = {str(status_val): int(cnt) for status_val, cnt in funnel_rows}

    eval_agg = (
        await db.execute(
            select(
                func.avg(AgentEvalRun.latency_ms),
                func.coalesce(func.sum(AgentEvalRun.input_tokens), 0),
                func.coalesce(func.sum(AgentEvalRun.output_tokens), 0),
                func.coalesce(func.sum(AgentEvalRun.est_cost_usd), 0.0),
                func.count(AgentEvalRun.lint_passed),
                func.coalesce(func.sum(case((AgentEvalRun.lint_passed.is_(True), 1), else_=0)), 0),
            )
        )
    ).one()

    avg_latency_ms = float(eval_agg[0]) if eval_agg[0] is not None else 0.0
    total_input_tokens = int(eval_agg[1] or 0)
    total_output_tokens = int(eval_agg[2] or 0)
    total_est_cost_usd = float(eval_agg[3] or 0.0)
    lint_total = int(eval_agg[4] or 0)
    lint_passed_count = int(eval_agg[5] or 0)
    lint_pass_rate = (lint_passed_count / lint_total) if lint_total > 0 else 0.0

    pio_agg = (
        await db.execute(
            select(
                func.count(RTIApplication.pio_confidence),
                func.coalesce(
                    func.sum(case((RTIApplication.pio_confidence == "verified", 1), else_=0)),
                    0,
                ),
            )
        )
    ).one()
    pio_total = int(pio_agg[0] or 0)
    pio_verified = int(pio_agg[1] or 0)
    pio_verified_rate = (pio_verified / pio_total) if pio_total > 0 else 0.0

    return {
        "total_users": int(total_users),
        "active_users": int(active_users),
        "requests_over_time": requests_over_time,
        "stage_funnel": stage_funnel,
        "avg_latency_ms": round(avg_latency_ms, 2),
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_est_cost_usd": round(total_est_cost_usd, 6),
        "lint_pass_rate": round(lint_pass_rate, 4),
        "pio_verified_rate": round(pio_verified_rate, 4),
    }


@router.get("/users")
async def admin_list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return paginated user list with masked PII and aggregate RTI/agent metrics."""
    total = (await db.execute(select(func.count(User.id)))).scalar_one() or 0
    offset = (page - 1) * page_size
    users = (
        await db.execute(
            select(User).order_by(User.created_at.desc()).offset(offset).limit(page_size)
        )
    ).scalars().all()

    items: list[dict[str, Any]] = []
    for u in users:
        rti_count = (
            await db.execute(select(func.count(RTIApplication.id)).where(RTIApplication.user_id == u.id))
        ).scalar_one() or 0
        eval_row = (
            await db.execute(
                select(
                    func.count(AgentEvalRun.id),
                    func.avg(AgentEvalRun.latency_ms),
                    func.coalesce(func.sum(AgentEvalRun.est_cost_usd), 0.0),
                ).where(AgentEvalRun.user_id == u.id)
            )
        ).one()
        items.append(
            {
                "id": u.id,
                "email_masked": _mask_email(u.email),
                "phone_masked": _mask_phone(u.phone),
                "role": u.role,
                "preferred_language": u.preferred_language,
                "created_at": _iso(u.created_at),
                "rti_count": int(rti_count),
                "eval_run_count": int(eval_row[0] or 0),
                "avg_latency_ms": round(float(eval_row[1]), 2) if eval_row[1] is not None else 0.0,
                "total_est_cost_usd": round(float(eval_row[2] or 0.0), 6),
            }
        )

    return {
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "items": items,
    }


@router.get("/users/{user_id}")
async def admin_user_detail(
    user_id: str,
    debug: bool = Query(False),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return user's RTI sessions and per-agent eval breakdown (PII masked unless DEBUG & debug=true)."""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    settings = get_settings()
    include_debug = bool(settings.debug and debug)

    rtis = (
        await db.execute(
            select(RTIApplication)
            .where(RTIApplication.user_id == user_id)
            .order_by(RTIApplication.created_at.desc())
        )
    ).scalars().all()

    eval_runs = (
        await db.execute(
            select(AgentEvalRun)
            .where(AgentEvalRun.user_id == user_id)
            .order_by(AgentEvalRun.created_at.desc())
        )
    ).scalars().all()

    by_agent: dict[str, dict[str, Any]] = {}
    for run in eval_runs:
        bucket = by_agent.setdefault(
            run.agent_name,
            {
                "agent_name": run.agent_name,
                "run_count": 0,
                "success_count": 0,
                "total_latency_ms": 0,
                "latency_samples": 0,
                "total_est_cost_usd": 0.0,
            },
        )
        bucket["run_count"] += 1
        if run.status == "success":
            bucket["success_count"] += 1
        if run.latency_ms is not None:
            bucket["total_latency_ms"] += run.latency_ms
            bucket["latency_samples"] += 1
        if run.est_cost_usd is not None:
            bucket["total_est_cost_usd"] += run.est_cost_usd

    agent_breakdown = [
        {
            "agent_name": b["agent_name"],
            "run_count": b["run_count"],
            "success_rate": round(b["success_count"] / b["run_count"], 4) if b["run_count"] else 0.0,
            "avg_latency_ms": (
                round(b["total_latency_ms"] / b["latency_samples"], 2)
                if b["latency_samples"]
                else 0.0
            ),
            "total_est_cost_usd": round(b["total_est_cost_usd"], 6),
        }
        for b in by_agent.values()
    ]

    user_payload: dict[str, Any] = {
        "id": user.id,
        "email_masked": _mask_email(user.email),
        "phone_masked": _mask_phone(user.phone),
        "role": user.role,
        "preferred_language": user.preferred_language,
        "created_at": _iso(user.created_at),
        "debug_unmasked": include_debug,
    }
    if include_debug:
        user_payload["email"] = user.email
        user_payload["phone"] = user.phone
        user_payload["full_name"] = user.full_name

    rti_payloads = []
    for r in rtis:
        item: dict[str, Any] = {
            "id": r.id,
            "status": r.status,
            "spoken_language": r.spoken_language,
            "output_language": r.output_language,
            "pio_confidence": r.pio_confidence,
            "created_at": _iso(r.created_at),
        }
        if include_debug:
            item["facts_json"] = r.facts_json
            item["draft_json"] = r.draft_json
        rti_payloads.append(item)

    return {
        "user": user_payload,
        "rtis": rti_payloads,
        "agent_breakdown": agent_breakdown,
        "agent_eval_runs": [
            {
                "id": er.id,
                "rti_id": er.rti_id,
                "agent_name": er.agent_name,
                "stage": er.stage,
                "language": er.language,
                "latency_ms": er.latency_ms,
                "input_tokens": er.input_tokens,
                "output_tokens": er.output_tokens,
                "est_cost_usd": er.est_cost_usd,
                "lint_passed": er.lint_passed,
                "pio_confidence": er.pio_confidence,
                "status": er.status,
                "error_code": er.error_code,
                "created_at": _iso(er.created_at),
            }
            for er in eval_runs
        ],
    }
