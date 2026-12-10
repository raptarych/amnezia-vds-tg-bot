"""Authenticated administrator operations for device-scoped Telemost sessions."""

from __future__ import annotations

import io
from typing import Annotated, Literal

import qrcode
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..deps import require_secret
from ..telemost import TelemostError, TelemostManager

router = APIRouter(
    prefix="/telemost/accesses",
    tags=["telemost"],
    dependencies=[Depends(require_secret)],
)


class AccessCreate(BaseModel):
    label: str = Field(min_length=1, max_length=80)


class AccessAction(BaseModel):
    action: Literal["restart", "recreate", "revoke"]


class AccessView(BaseModel):
    id: str
    label: str
    status: str
    desired: bool
    link: str | None = None
    error: str | None = None
    created: float
    updated: float


def manager(request: Request) -> TelemostManager:
    m = getattr(request.app.state, "telemost", None)
    if m is None:
        raise HTTPException(503, "Telemost management is disabled")
    return m


def call(fn, *args):
    try:
        return fn(*args)
    except TelemostError as exc:
        raise HTTPException(exc.status, str(exc)) from None


@router.get("", response_model=list[AccessView])
def list_accesses(m: Annotated[TelemostManager, Depends(manager)]):
    return m.list()


@router.post("", response_model=AccessView, status_code=202)
def create_access(
    body: AccessCreate,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    m: Annotated[TelemostManager, Depends(manager)],
):
    return call(m.create, body.label, idempotency_key)


@router.get("/{access_id}", response_model=AccessView)
def get_access(access_id: str, m: Annotated[TelemostManager, Depends(manager)]):
    return call(m.get, access_id)


@router.post("/{access_id}/actions", response_model=AccessView, status_code=202)
def act(
    access_id: str, body: AccessAction, m: Annotated[TelemostManager, Depends(manager)]
):
    return call(m.action, access_id, body.action)


@router.get("/{access_id}/qr")
def get_qr(access_id: str, m: Annotated[TelemostManager, Depends(manager)]):
    row = call(m.get, access_id)
    if row["status"] != "ready" or not row["link"]:
        raise HTTPException(409, "Access is not ready")
    image = qrcode.make(row["link"])
    out = io.BytesIO()
    image.save(out, format="PNG")
    return Response(
        out.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"}
    )
