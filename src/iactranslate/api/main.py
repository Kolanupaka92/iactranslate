"""FastAPI surface for IaCTranslate.

Flow:
    POST   /projects                   -> create a project
    POST   /projects/{id}/upload       -> upload an RVTools/VMware export
    POST   /projects/{id}/run          -> run the pipeline synchronously (422 on policy denial)
    POST   /projects/{id}/jobs         -> run asynchronously; returns a job id (202)
    GET    /jobs/{job_id}              -> job status (+ project summary when done)
    GET    /audit                      -> recent audit events (event-sourced)
    GET    /metrics                    -> Prometheus metrics (unauthenticated, aggregate only)
    GET    /policies                   -> available policy rules
    POST   /projects/{id}/assess       -> pre-migration readiness assessment
    POST   /projects/{id}/recommend    -> compare clouds and recommend one
    POST   /projects/{id}/report       -> client-facing executive report (HTML)
    GET    /projects/{id}              -> status + summary
    GET    /projects/{id}/download     -> download the Terraform project ZIP
    DELETE /projects/{id}              -> delete a project + its workspace
"""
from __future__ import annotations

import logging
import os
import re
import secrets
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, Body, Depends, FastAPI, Form, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from ..agents import build_migration_plan
from ..agents.providers import get_provider
from ..assessment import assess
from ..confidence import score_plan
from ..config import MAX_UPLOAD_BYTES, cors_origins, max_projects_per_account
from ..costing import estimate_costs
from ..crypto import (
    EncryptionUnavailable,
    decrypt_bytes,
    is_encrypted,
    write_file,
)
from ..exec_report import build_executive_report
from ..maturity import maturity_of
from ..normalize import normalize
from ..observability import configure_logging, correlation_id, get_logger, new_correlation_id
from ..pdf import PdfUnavailable
from ..pdf import render as render_pdf
from ..performance import PerformanceFileError, read_performance, with_performance
from ..pipeline import run_pipeline
from ..policy import PolicyViolationError, list_policies
from ..recommend import ScoringWeights, recommend
from ..renderers import list_renderers, renderers_for
from ..renderers import supports as renderer_supports
from ..sources import list_sources, resolve_source
from ..sources.base import InventoryTooLarge, UnsafeSpreadsheet
from ..targets import get_target, list_targets
from ..validation import PlanValidationError
from . import oidc as _oidc
from . import saml as _saml
from .accounts import (
    SESSION_COOKIE,
    EmailTaken,
    InvalidCredentials,
    User,
    create_account_store,
    validate_email,
)
from .audit import create_audit_log
from .auth import require_api_key
from .delivery import (
    deliver_invitation,
    deliver_reset_link,
    deliver_verification_link,
    email_enabled,
)
from .events import Event, EventBus, EventType
from .idempotency import (
    BodyMismatch,
    Conflict,
    IdempotencyStore,
    read_key,
)
from .jobs_sqlite import create_job_queue
from .metrics import Metrics
from .notify import create_notifier
from .orgs import (
    PROJECT_ROLE,
    OrgError,
    OrgRole,
    create_org_store,
    org_at_least,
    parse_org_role,
)
from .ratelimit import limit_auth, limit_reads, limit_writes
from .roles import Role, at_least, create_membership, parse_role
from .store import Project, create_store

logger = get_logger("iactranslate.api")

# Install the JSON handler once, at import of the app module. Doing it here
# rather than in `iactranslate/__init__` keeps library importers free of our
# logging config (see observability.configure_logging).
configure_logging()

app = FastAPI(title="IaCTranslate", version="0.1.0")

# Routes are declared on a router and mounted twice: under `/v1`, and at the
# legacy unprefixed paths. Adding the prefix now costs nothing; adding it after
# clients exist means breaking every one of them, and the first breaking change
# to an unversioned API is the expensive one. The unprefixed mount keeps the web
# app and any existing caller working, and marks itself deprecated so a client
# can discover the move without reading a changelog.
#
# `/health` and `/metrics` stay unversioned deliberately — probes and scrapers
# point at fixed paths and are infrastructure, not API surface.
router = APIRouter()
store = create_store()
accounts = create_account_store()  # None unless IACTRANSLATE_AUTH=session

# Runtime orchestration layer (single-node realization; swap for Redis/Celery +
# Postgres in production — same interfaces). The pipeline stays a pure function.
bus = EventBus()
# Durable when IACTRANSLATE_STORE=sqlite, in-memory otherwise. Handlers are
# registered before the workers start: a durable queue whose workers race
# registration would dead-letter surviving jobs on every restart (ADR 0053).
jobs = create_job_queue(bus)
audit = create_audit_log()
audit.attach(bus)
metrics = Metrics()
metrics.attach(bus)
# Slack / Teams / email when a run ends — None unless a channel is configured
# (ADR 0077). Looks projects up only to add the name when the operator opts in.
notifier = create_notifier(lookup=lambda pid: store.get(pid))
if notifier is not None:
    notifier.attach(bus)

# Who may do what on which project. Separate from the project store because
# a grant belongs to neither the project nor the user alone (see roles.py).
memberships = create_membership()
# Organisations (ADR 0080). Only reachable in multi-tenant mode.
orgs = create_org_store()

# SSO. `None` unless IACTRANSLATE_OIDC_ISSUER is set (ADR 0054).
sso_config = _oidc.config_from_env()
# In the database when there is one, so any instance can finish a login.
sso_logins = _oidc.create_login_store()
# SAML. `None` unless IACTRANSLATE_SAML_IDP_ENTITY_ID is set (ADR 0081).
saml_config = _saml.config_from_env()
saml_requests = _saml.create_request_store() if saml_config is not None else None

# Replay protection for retried writes (ADR 0051).
idempotency = IdempotencyStore()

_ALLOWED_SUFFIXES = {".xlsx", ".xls", ".xlsm", ".csv", ".json"}
_NAME_RE = re.compile(r"^[A-Za-z0-9 ._-]{1,128}$")
_UPLOAD_CHUNK = 1024 * 1024  # 1 MiB

_origins = cors_origins()
if _origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        # Required for the session cookie to cross origins (web app and API are
        # separate origins). Browsers reject credentialed requests against a
        # wildcard origin, so IACTRANSLATE_CORS_ORIGINS must name real origins
        # rather than "*" whenever IACTRANSLATE_AUTH=session.
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


#: Methods that change something and therefore need CSRF protection. `GET` and
#: `HEAD` are excluded because they must be safe — anything that mutates state
#: behind a GET is a bug this check would only be papering over.
_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


@app.middleware("http")
async def _enforce_origin(request: Request, call_next):
    """Reject state-changing requests from origins we do not serve.

    This is what stands in for `SameSite=lax` when a deployment sets
    `IACTRANSLATE_COOKIE_SAMESITE=none` because its web app and API are on
    different sites. With `lax` the browser refuses the cross-site POST itself;
    with `none` it will happily send the cookie, so the server has to decide.

    Checking `Origin` rather than requiring a custom header, because a custom
    header only protects endpoints that take JSON. A cross-site HTML form can
    POST `multipart/form-data` with no preflight at all — which is exactly the
    shape of the upload endpoint, the one carrying customer inventory.

    A missing `Origin` is allowed through: browsers always send it on the
    cross-site requests that matter, and its absence means a non-browser client
    (curl, CI, a bearer-token integration) which CSRF does not apply to — an
    attacker cannot make a browser omit it.
    """
    if (
        request.method in _UNSAFE_METHODS
        and _origins
        and cookie_samesite() == "none"
    ):
        origin = request.headers.get("origin")
        if origin is not None and origin not in _origins:
            logger.warning(
                "rejected cross-origin write", extra={"origin": origin,
                                                      "path": request.url.path}
            )
            return JSONResponse({"detail": "origin not allowed"}, status_code=403)
    return await call_next(request)


class CreateProject(BaseModel):
    name: str
    target: str = "aws"
    source: str = "auto"
    column_map: Optional[Dict[str, str]] = None
    region: Optional[str] = None
    policy: Optional[Dict[str, dict]] = None
    provider: str = "rule"
    #: IaC output format. Validated against the target in the handler rather
    #: than here, because whether it is valid depends on `target` — Bicep is a
    #: fine renderer and a wrong answer for an AWS project.
    renderer: str = "terraform"
    #: Create the project in this organisation (the caller must be a member).
    org_id: Optional[str] = None

    @field_validator("provider")
    @classmethod
    def _valid_provider(cls, v: str) -> str:
        if v not in {"rule", "anthropic"}:
            raise ValueError("provider must be 'rule' or 'anthropic'")
        return v

    @field_validator("name")
    @classmethod
    def _valid_name(cls, v: str) -> str:
        v = v.strip()
        if not _NAME_RE.match(v):
            raise ValueError("name must be 1-128 chars of letters, digits, space, '.', '_', '-'")
        return v


@app.middleware("http")
async def _idempotency(request: Request, call_next):
    """Replay a completed response when a write is retried with the same key.

    Applies only to POST: GET and DELETE are already idempotent by definition,
    and wrapping them would add a cache with no benefit. Only 2xx responses are
    remembered — a caller retrying after a 500 wants another attempt, not the
    500 played back for a day.
    """
    if request.method != "POST":
        return await call_next(request)

    try:
        key = read_key(request.headers)
    except ValueError as e:
        return JSONResponse(status_code=400, content={"detail": str(e)})
    if key is None:
        return await call_next(request)

    body = await request.body()
    user_id = request.cookies.get(SESSION_COOKIE) or None
    cache_key = IdempotencyStore.cache_key(user_id, request.method, request.url.path, key)

    try:
        existing = idempotency.begin(cache_key, IdempotencyStore.fingerprint(body))
    except Conflict as e:
        return JSONResponse(
            status_code=409,
            content={"detail": str(e)},
            headers={"Retry-After": str(e.retry_after)},
        )
    except BodyMismatch as e:
        return JSONResponse(status_code=422, content={"detail": str(e)})

    if existing is not None:
        logger.info("replayed idempotent request", extra={"http.route": request.url.path})
        return Response(
            content=existing.body,
            status_code=existing.status or 200,
            media_type=existing.media_type,
            headers={"Idempotency-Replayed": "true"},
        )

    try:
        response = await call_next(request)
    except Exception:
        idempotency.abandon(cache_key)
        raise

    chunks = [chunk async for chunk in response.body_iterator]
    payload = b"".join(chunks)
    if 200 <= response.status_code < 300:
        idempotency.complete(
            cache_key, response.status_code, payload,
            response.media_type or "application/json",
        )
    else:
        idempotency.abandon(cache_key)
    return Response(
        content=payload,
        status_code=response.status_code,
        headers=dict(response.headers),
        media_type=response.media_type,
    )


@app.middleware("http")
async def _correlate(request: Request, call_next):
    """Give every request an id, and log its outcome exactly once.

    An inbound `X-Request-Id` is honoured so a trace started at the load
    balancer or the web app stays one trace through this service; otherwise we
    mint one. It is echoed back on the response so a user reporting a problem
    can quote the id from their browser's network tab, and every log record
    emitted while handling the request carries it automatically.

    The id is accepted only as an opaque token and truncated: it is attacker
    -controlled input that lands in log files, and unbounded values are a log
    -injection and log-volume problem.
    """
    incoming = request.headers.get("X-Request-Id", "").strip()
    cid = "".join(c for c in incoming if c.isalnum() or c in "-_")[:64] or new_correlation_id()
    token = correlation_id.set(cid)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "request failed",
            extra={
                "http.method": request.method,
                "http.route": request.url.path,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        correlation_id.reset(token)
        raise
    duration = round((time.perf_counter() - started) * 1000, 2)
    response.headers["X-Request-Id"] = cid
    # /health and /metrics are polled continuously by probes and scrapers;
    # logging them at INFO would bury real traffic in heartbeat noise.
    noisy = request.url.path in ("/health", "/metrics")
    logger.log(
        logging.DEBUG if noisy else logging.INFO,
        "request",
        extra={
            "http.method": request.method,
            "http.route": request.url.path,
            "http.status_code": response.status_code,
            "duration_ms": duration,
        },
    )
    correlation_id.reset(token)
    return response


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    """Baseline hardening headers on every response.

    These matter most on `/projects/{id}/report`, which returns HTML that is
    rendered in the user's browser: `nosniff` and a restrictive frame policy
    keep a generated report from being reinterpreted or embedded elsewhere.
    HSTS is only sent over https — asserting it on a plaintext dev server
    would pin localhost to https in the developer's browser.
    """
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if request.url.scheme == "https":
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


@app.exception_handler(Exception)
async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
    # Never leak internals/tracebacks to clients; log server-side with context.
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "internal server error"})


def _safe_filename(name: str) -> str:
    """A project name is user-supplied and lands in a Content-Disposition header,
    where a quote or newline is a header-injection primitive."""
    cleaned = "".join(c if (c.isalnum() or c in " ._-") else "-" for c in name).strip()
    return (cleaned or "report")[:64]


def _summary(project: Project) -> dict:
    data = {
        "id": project.id,
        "name": project.name,
        "target": project.target,
        "source": project.source,
        "region": project.region,
        "provider": project.provider,
        "renderer": project.renderer,
        "status": project.status,
        "org_id": project.org_id,
        # The settings only: the stored file's path is the server's business.
        "performance": ({"percentile": project.performance.get("percentile"),
                         "history_days": project.performance.get("history_days")}
                        if project.performance else None),
    }
    if project.error:
        data["error"] = project.error
    if project.summary:
        data["result"] = project.summary
    return data


def current_user(request: Request) -> Optional[User]:
    """Resolve the session cookie to a user.

    Returns None in single-tenant mode (`IACTRANSLATE_AUTH` unset), where every
    project has `owner_id = None` and the ownership check below degenerates to
    "everything belongs to the one operator" — the historical behavior.
    """
    if accounts is None:
        return None
    user = accounts.user_for_session(request.cookies.get(SESSION_COOKIE, ""))
    if user is None:
        raise HTTPException(401, "not signed in")
    return user


def _role_on(project: Project, user: User) -> Optional[Role]:
    """The higher of the caller's project role and what their org role grants."""
    held = memberships.role_for(project.id, user.id, project.owner_id)
    if project.org_id is not None:
        org_role = orgs.role_of(project.org_id, user.id)
        if org_role is not None:
            via_org = PROJECT_ROLE[org_role]
            if held is None or at_least(via_org, held):
                held = via_org
    return held


def _require_project(pid: str, user: Optional[User], role: Role = Role.VIEWER) -> Project:
    """Fetch a project the caller may access at `role` or above.

    **No access is 404, never 403.** A 403 confirms the id exists, letting an
    attacker enumerate other tenants' projects (ADR 0027). **Insufficient
    access is 403**, because a caller who already holds *some* role knows the
    project exists — 404 would tell them nothing they do not know and would
    make a permissions problem look like a missing resource.

    In single-tenant mode (`IACTRANSLATE_AUTH` unset) every project has
    `owner_id = None` and the one operator is implicitly an admin, which keeps
    the historical behaviour exactly.
    """
    project = store.get(pid)
    if project is None:
        raise HTTPException(404, "project not found")
    if user is None:
        # Single-tenant: the sole operator administers everything. A project
        # that *does* have an owner must not be reachable without a session.
        if project.owner_id is not None:
            raise HTTPException(404, "project not found")
        return project

    held = _role_on(project, user)
    if held is None:
        raise HTTPException(404, "project not found")
    if not at_least(held, role):
        raise HTTPException(
            403,
            f"this action requires the '{role.value}' role; you have '{held.value}'",
        )
    return project


@contextmanager
def _plaintext_upload(project: Project):
    """The project's inventory upload, readable for as long as the block runs."""
    with _plaintext_file(Path(str(project.upload_path))) as readable:
        yield readable


@contextmanager
def _plaintext_file(path: Path):
    """Yield a filesystem path the parsers can read.

    The `Source` protocol is path-based — `detect(path)` sniffs headers and
    `parse(path)` hands the path to pandas — so an encrypted upload has to touch
    the filesystem in the clear to be read at all. This is the single place that
    happens, so the exposure is one auditable window rather than scattered.

    The plaintext copy is created 0600 inside the project's own workspace (same
    volume, so no spill onto a shared `/tmp` with different permissions or a
    different retention policy) and is removed in a `finally`. When encryption
    is off there is no copy — the original path is yielded unchanged.

    Eliminating this window entirely means teaching every source to parse from a
    buffer; that is tracked, not done here.
    """
    blob = path.read_bytes()
    if not is_encrypted(blob):
        yield str(path)
        return
    plaintext = decrypt_bytes(blob)
    tmp = path.with_name(f".plain-{secrets.token_hex(8)}{path.suffix}")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, plaintext)
        os.close(fd)
        fd = None
        yield str(tmp)
    finally:
        if fd is not None:
            os.close(fd)
        tmp.unlink(missing_ok=True)


def _parse_inventory(project: Project) -> List:
    """Parse + normalize the project's upload, mapping any parser failure to 400."""
    try:
        with _plaintext_upload(project) as readable:
            src = resolve_source(readable, project.source)
            vms = normalize(src.parse(readable, column_map=project.column_map))
        # Assess, compare and report must size as the run does, from the performance history
        # when there is one; otherwise they price allocation while the run prices use (ADR 0109).
        perf = project.performance or {}
        if perf.get("path"):
            with _plaintext_file(Path(perf["path"])) as perf_readable:
                vms = with_performance(vms, perf_readable, int(perf.get("percentile", 95)),
                                       float(perf.get("history_days", 30)))
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 — malformed upload must not 500/leak a traceback
        logger.warning("failed to parse uploaded inventory for %s", project.id, exc_info=True)
        raise HTTPException(400, "could not parse the uploaded file as an inventory export") from None
    if not vms:
        raise HTTPException(400, "no workloads found in the uploaded file")
    return vms


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


class Credentials(BaseModel):
    email: str
    password: str


def _require_accounts():
    if accounts is None:
        raise HTTPException(404, "accounts are not enabled on this deployment")
    return accounts


def cookie_samesite() -> str:
    """`SameSite` for the session cookie. `lax` unless a deployment asks.

    `lax` is the default and the safer choice: it blocks cross-site POSTs
    outright, so CSRF is prevented by the *browser* rather than by us.

    It only works when the web app and the API are the same site. A deployment
    that separates them — a Vercel app calling a Cloud Run API — needs `none`,
    or the browser refuses to send the cookie and every request after sign-in
    looks unauthenticated, which is a confusing way to discover this.

    Choosing `none` gives up the browser's CSRF protection, so `_enforce_origin`
    replaces it. Nothing downgrades silently: the default stays `lax` and the
    deployment has to ask for anything else.
    """
    value = (os.getenv("IACTRANSLATE_COOKIE_SAMESITE") or "lax").strip().lower()
    return value if value in {"lax", "strict", "none"} else "lax"


def _set_session_cookie(response: JSONResponse, token: str) -> None:
    """httponly blocks JS access, so XSS cannot read the session."""
    samesite = cookie_samesite()
    response.set_cookie(
        SESSION_COOKIE, token,
        httponly=True,
        samesite=samesite,
        # `SameSite=None` is only honoured on a Secure cookie. Without this the
        # browser drops it entirely, and sign-in appears to succeed and then
        # fails on the very next request.
        secure=True if samesite == "none" else os.getenv("IACTRANSLATE_COOKIE_SECURE", "1") != "0",
        max_age=14 * 24 * 3600,
        path="/",
    )


@router.post("/auth/register", status_code=201)
def register(body: Credentials, request: Request) -> JSONResponse:
    # Throttled by IP and by target email — see ratelimit.limit_auth.
    limit_auth(request, body.email)
    accts = _require_accounts()
    try:
        user = accts.create_user(body.email, body.password)
    except EmailTaken:
        # Same shape as a validation failure — do not confirm which emails exist.
        raise HTTPException(400, "could not create that account") from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    # Queued, so registration takes the same time with or without a mailer.
    deliver_verification_link(user.email, accts.create_verification_token(user.id))
    response = JSONResponse(status_code=201, content={"id": user.id, "email": user.email,
                                                      "email_verified": False})
    _set_session_cookie(response, accts.create_session(user.id))
    logger.info("registered user %s", user.id)
    return response


@router.post("/auth/login")
def login(body: Credentials, request: Request) -> JSONResponse:
    # The most attackable endpoint in the product: it accepts a password and
    # reports whether it was right. Per-email throttling matters as much as
    # per-IP here, since credential stuffing hits one account from many hosts.
    limit_auth(request, body.email)
    accts = _require_accounts()
    try:
        user = accts.authenticate(body.email, body.password)
    except InvalidCredentials:
        raise HTTPException(401, "invalid email or password") from None
    response = JSONResponse(content={"id": user.id, "email": user.email,
                                     "email_verified": user.email_verified})
    _set_session_cookie(response, accts.create_session(user.id))
    return response


@router.post("/auth/logout", status_code=204)
def logout(request: Request) -> Response:
    if accounts is not None:
        accounts.delete_session(request.cookies.get(SESSION_COOKIE, ""))
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


class ForgotPassword(BaseModel):
    email: str


class ResetPassword(BaseModel):
    token: str
    password: str


class ChangePassword(BaseModel):
    current_password: str
    new_password: str


class RunInProgress(Exception):
    """Another run holds this project. Mapped to 409 by the sync endpoint and
    to a failed job by the async one — in neither case is it a server fault."""

    def __init__(self, project_id: str) -> None:
        super().__init__(
            f"a run is already in progress for project {project_id}; "
            "wait for it to finish before starting another"
        )


class DeleteAccount(BaseModel):
    """A session alone must not be enough to destroy an account. A stolen cookie
    can already read the estate; it must not also be able to make the loss
    irreversible. The password is the second factor the flow has."""

    current_password: str


@router.post("/auth/forgot-password", status_code=202)
def forgot_password(body: ForgotPassword, request: Request) -> dict:
    """Start a reset. Always 202, whether or not the account exists.

    Reporting "no such account" here would turn this endpoint into a free
    account-enumeration oracle, undoing the care taken in login and register.
    """
    limit_auth(request, body.email)
    accts = _require_accounts()
    user = accts.get_user_by_email(body.email)
    if user is not None:
        deliver_reset_link(user.email, accts.create_reset_token(user.id))
    return {"status": "if that account exists, a reset link has been sent"}


@router.post("/auth/reset-password", status_code=204)
def reset_password(body: ResetPassword, request: Request) -> Response:
    limit_auth(request)
    accts = _require_accounts()
    user_id = accts.consume_reset_token(body.token)  # single use, even if expired
    if user_id is None:
        raise HTTPException(400, "this reset link is invalid or has expired")
    try:
        accts.set_password(user_id, body.password)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    # A reset is how someone recovers a *compromised* account, so every existing
    # session must die — including the attacker's.
    accts.delete_sessions_for_user(user_id)
    # The link arrived at the address, which is the proof verification asks for.
    accts.mark_email_verified(user_id)
    logger.info("password reset completed for user %s", user_id)
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


class VerifyEmail(BaseModel):
    token: str


#: Off by default: accounts created before verification existed would
#: otherwise lose the ability to start projects on deploy.
ENV_REQUIRE_VERIFIED = "IACTRANSLATE_REQUIRE_VERIFIED_EMAIL"


def _verification_required() -> bool:
    return (os.getenv(ENV_REQUIRE_VERIFIED) or "").strip().lower() in {"1", "true", "yes"}


@router.post("/auth/verify-email", status_code=204)
def verify_email(body: VerifyEmail, request: Request) -> Response:
    """Redeem the emailed link. No session needed: it is often opened on
    another device from the one that registered."""
    limit_auth(request)
    accts = _require_accounts()
    user_id = accts.consume_verification_token(body.token)
    if user_id is None:
        raise HTTPException(400, "this verification link is invalid or has expired")
    logger.info("email verified for user %s", user_id)
    return Response(status_code=204)


@router.post("/auth/verify-email/resend", status_code=202)
def resend_verification(request: Request, user: Optional[User] = Depends(current_user)) -> dict:
    if user is None:
        raise HTTPException(401, "sign in first")
    limit_auth(request, user.email)
    accts = _require_accounts()
    if not user.email_verified:
        deliver_verification_link(user.email, accts.create_verification_token(user.id))
    return {"status": "if the address is unverified, a new link has been sent"}


@router.post("/auth/change-password", status_code=204)
def change_password(
    body: ChangePassword, request: Request, user: Optional[User] = Depends(current_user)
) -> Response:
    """Change your own password. Requires the current one."""
    limit_auth(request)
    accts = _require_accounts()
    if user is None:
        raise HTTPException(401, "not signed in")
    try:
        accts.authenticate(user.email, body.current_password)
    except InvalidCredentials:
        raise HTTPException(403, "current password is incorrect") from None
    try:
        accts.set_password(user.id, body.new_password)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None

    # Drop every session, then re-issue one for this caller: anyone else holding
    # a stolen cookie is signed out, while the person who just changed their
    # password isn't bounced to the login screen for doing the right thing.
    accts.delete_sessions_for_user(user.id)
    response = Response(status_code=204)
    _set_session_cookie(response, accts.create_session(user.id))
    logger.info("password changed for user %s", user.id)
    return response


@router.delete("/auth/me", status_code=204)
def delete_account(
    body: DeleteAccount, request: Request, user: Optional[User] = Depends(current_user)
) -> Response:
    """Delete your own account and everything it owns.

    Until this existed, removing a user meant someone with production database
    access running DELETE by hand — which is both a GDPR-shaped gap and the
    kind of operation that gets done wrong at 2am. This is the self-service
    path, and it is deliberately total: a "deleted" account whose projects
    still sit in a bucket has not been deleted.

    Order matters and is not a transaction, because it crosses stores:
    projects first (their workspaces are files, and a project row without its
    files is merely tidy while files without a row are an orphaned estate on
    disk), then grants, then the account itself — which is atomic in its own
    store. If this is interrupted after the projects are gone but before the
    user is, the caller can simply call it again.
    """
    limit_auth(request)
    accts = _require_accounts()
    if user is None:
        raise HTTPException(401, "not signed in")
    try:
        accts.authenticate(user.email, body.current_password)
    except InvalidCredentials:
        raise HTTPException(403, "current password is incorrect") from None

    # An org this account alone owns, with other members in it, would be left
    # with nobody able to administer it. Refused before anything is deleted.
    stranded = orgs.sole_owner_of_shared(user.id)
    if stranded:
        names = ", ".join(o.name for o in stranded)
        raise HTTPException(409, f"you're the only owner of {names}; make someone else an owner "
                                 "or delete the organisation first")

    # Everything this account owns, including the files.
    owned = store.list_for_owner(user.id)
    for project in owned:
        store.delete(project.id)
        memberships.drop_project(project.id)
        bus.publish(Event(EventType.PROJECT_DELETED, project_id=project.id))

    # Every grant this account holds on someone else's project.
    for pid in memberships.projects_for(user.id):
        memberships.revoke(pid, user.id)
    # Every org membership. An org left empty is deleted; any project still in
    # it (owned by someone else) goes back to its owner.
    for org_id in orgs.remove_user(user.id):
        store.release_org(org_id)

    accts.delete_user(user.id)

    # The id, never the email: the audit trail records that a deletion
    # happened, not who it was — retaining that is what deletion prevents.
    bus.publish(Event(EventType.ACCOUNT_DELETED, detail={"user_id": user.id,
                                                          "projects_removed": len(owned)}))
    logger.info("account %s deleted with %d project(s)", user.id, len(owned))

    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/auth/me")
def whoami(user: Optional[User] = Depends(current_user)) -> dict:
    if user is None:
        return {"authenticated": False, "multi_tenant": False}
    return {"authenticated": True, "multi_tenant": True, "id": user.id, "email": user.email,
            "email_verified": user.email_verified,
            # Whether a "we sent you a link" promise would be true.
            "verification_email": email_enabled(),
            "verification_required": _verification_required()}


#: Page size when the caller asks for one. The default is `MAX_PROJECTS` — the
#: existing cap — so an existing client that sends no paging parameters gets
#: exactly what it got before.
MAX_PAGE = 200


def _link_header(path: str, limit: int, offset: int, total: int) -> Optional[str]:
    """RFC 8288 `Link` relations for the current page."""
    links = []
    if offset + limit < total:
        links.append(f'<{path}?limit={limit}&offset={offset + limit}>; rel="next"')
    if offset > 0:
        links.append(f'<{path}?limit={limit}&offset={max(0, offset - limit)}>; rel="prev"')
        links.append(f'<{path}?limit={limit}&offset=0>; rel="first"')
    return ", ".join(links) or None


@router.get("/projects", dependencies=[Depends(limit_reads)])
def list_projects(
    request: Request,
    response: Response,
    limit: int = MAX_PAGE,
    offset: int = 0,
    user: Optional[User] = Depends(current_user),
) -> list:
    """Projects the caller owns, plus any shared with them.

    A grant the recipient cannot see is a grant that does not work: they would
    have to be told the project id out of band before they could use it.

    **Paged via `Link` and `X-Total-Count` headers (RFC 8288), not an envelope.**
    An envelope is more discoverable, and it was the first thing written here —
    but it changes the response from an array to an object, which is a breaking
    change, and both the `/v1` and legacy mounts share this handler. Shipping
    that one commit after ADR 0049, whose whole argument was not breaking
    clients, would have been incoherent. Headers give real pagination while an
    existing caller that sends no parameters sees no change at all.

    Offset rather than a cursor: this list is per-tenant and bounded by
    `MAX_PROJECTS`. A cursor is the right answer once a list can shift under a
    reader mid-page, and over-engineering at this size.
    """
    if limit < 1 or limit > MAX_PAGE:
        raise HTTPException(400, f"limit must be between 1 and {MAX_PAGE}")
    if offset < 0:
        raise HTTPException(400, "offset must not be negative")

    owned = store.list_for_owner(user.id if user else None)
    if user is None:
        rows = [_summary(p) for p in owned]
    else:
        rows = [{**_summary(p), "role": Role.ADMIN.value, "owner": True} for p in owned]
        seen = {p.id for p in owned}
        shared = [store.get(pid) for pid in memberships.projects_for(user.id)]
        in_orgs = [p for org, _ in orgs.orgs_for(user.id) for p in store.list_for_org(org.id)]
        for project in shared + in_orgs:
            if project is None or project.id in seen:
                continue  # granted then deleted, or already listed
            seen.add(project.id)
            role = _role_on(project, user)
            rows.append({**_summary(project), "role": role.value if role else None,
                         "owner": False})

    response.headers["X-Total-Count"] = str(len(rows))
    link = _link_header(request.url.path, limit, offset, len(rows))
    if link:
        response.headers["Link"] = link
    return rows[offset:offset + limit]


@router.post("/projects", status_code=201, dependencies=[Depends(require_api_key), Depends(limit_writes)])
def create_project(body: CreateProject, user: Optional[User] = Depends(current_user)) -> dict:
    if user is not None and not user.email_verified and _verification_required():
        raise HTTPException(403, "confirm your email address before creating projects")
    if body.org_id is not None:
        # 404 for an org the caller isn't in, like a project: no enumeration.
        if user is None or orgs.role_of(body.org_id, user.id) is None:
            raise HTTPException(404, "organisation not found")
    if body.target not in list_targets():
        raise HTTPException(400, f"target '{body.target}' not supported (available: {', '.join(list_targets())})")
    if body.source not in ("auto", *list_sources()):
        raise HTTPException(400, f"source '{body.source}' not supported (available: auto, {', '.join(list_sources())})")
    if body.policy:
        unknown = set(body.policy) - set(list_policies())
        if unknown:
            raise HTTPException(
                400,
                f"unknown policies {sorted(unknown)} (available: {', '.join(sorted(list_policies()))})",
            )
    # Renderer support is per-target: CloudFormation is an AWS service, Bicep an
    # Azure one. Rejecting here means the caller learns at create time, with the
    # valid list in hand, instead of after uploading an inventory and running a
    # pipeline that cannot produce output.
    if body.renderer not in list_renderers():
        raise HTTPException(
            400,
            f"renderer '{body.renderer}' not supported "
            f"(available: {', '.join(list_renderers())})",
        )
    if not renderer_supports(body.renderer, body.target):
        raise HTTPException(
            400,
            f"renderer '{body.renderer}' cannot target '{body.target}' "
            f"(valid for {body.target}: {', '.join(renderers_for(body.target))})",
        )
    if user is not None and store.count_for_owner(user.id) >= max_projects_per_account():
        # Refused, never evicted: making room by deleting the oldest project
        # would delete work the caller, or another customer, still needs.
        raise HTTPException(409, f"you already have {max_projects_per_account()} projects, the most an "
                                 "account can own; delete one first")
    project = store.create(
        name=body.name, target=body.target, source=body.source,
        column_map=body.column_map, region=body.region, policy=body.policy,
        provider=body.provider, owner_id=user.id if user else None,
        renderer=body.renderer, org_id=body.org_id,
    )
    logger.info("created project %s (target=%s source=%s)", project.id, project.target, project.source)
    bus.publish(Event(EventType.PROJECT_CREATED, project_id=project.id,
                      detail={"target": project.target, "source": project.source}))
    return _summary(project)


@app.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics() -> PlainTextResponse:
    """Prometheus scrape endpoint (counters + an in-flight gauge).

    Unauthenticated like `/health`: scrapers do not send bearer tokens, and the
    payload is aggregate counts only — no project names, paths, or inventory.
    """
    return PlainTextResponse(
        metrics.render(jobs_in_flight=jobs.in_flight()),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


@router.get("/policies")
def policies() -> dict:
    """Available policy rules (name -> description) for building a policy config."""
    return list_policies()


@router.get("/targets")
def targets() -> list:
    """Targets and their advertised capabilities — lets a UI enable features declaratively.

    `renderers` is part of that contract: which IaC formats a cloud can actually
    be emitted as is a property of the target, and a client that has to hardcode
    the answer will eventually disagree with the server about it.
    """
    return [
        {
            "name": name,
            "capabilities": sorted(get_target(name).capabilities),
            "renderers": renderers_for(name),
            # Support is not uniform and saying so is the point: three of these
            # are checked against the real provider on every push, two are not.
            "maturity": maturity_of(name).label,
            "maturity_means": maturity_of(name).means,
        }
        for name in list_targets()
    ]


@router.get("/projects/{pid}", dependencies=[Depends(require_api_key), Depends(limit_reads)])
def get_project(pid: str, user: Optional[User] = Depends(current_user)) -> dict:
    return _summary(_require_project(pid, user, Role.VIEWER))


@router.delete("/projects/{pid}", status_code=204, dependencies=[Depends(require_api_key), Depends(limit_writes)])
def delete_project(pid: str, user: Optional[User] = Depends(current_user)) -> None:
    # Ownership is checked *before* deleting — otherwise any signed-in user
    # could destroy another tenant's project by guessing its id.
    _require_project(pid, user, Role.ADMIN)
    if not store.delete(pid):
        raise HTTPException(404, "project not found")
    memberships.drop_project(pid)
    logger.info("deleted project %s", pid)
    bus.publish(Event(EventType.PROJECT_DELETED, project_id=pid))


@router.post("/projects/{pid}/upload", dependencies=[Depends(require_api_key), Depends(limit_writes)])
async def upload(pid: str, file: UploadFile, user: Optional[User] = Depends(current_user)) -> dict:
    project = _require_project(pid, user, Role.EDITOR)

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _ALLOWED_SUFFIXES:
        raise HTTPException(400, f"unsupported file type '{suffix}' (expected .xlsx, .xls, .xlsm, .csv, or .json)")

    dest = project.workspace / f"upload{suffix}"
    total = 0
    # Buffered rather than streamed to disk because the bytes are encrypted as a
    # unit (one authenticated blob per file). MAX_UPLOAD_BYTES already bounds
    # this — it is the same ceiling the streaming version enforced, and the
    # chunk loop still stops the moment it is crossed, so an oversized upload is
    # never fully buffered.
    chunks: List[bytes] = []
    try:
        while chunk := await file.read(_UPLOAD_CHUNK):
            total += len(chunk)
            if total > MAX_UPLOAD_BYTES:
                raise HTTPException(413, f"file exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit")
            chunks.append(chunk)
        # Off the event loop. This is the one route handler that is `async def`
        # — correctly, because it awaits `file.read()` — and encrypting plus
        # writing 25 MB inside it stalls every other request for 14-70 ms
        # (measured at the MAX_UPLOAD_BYTES ceiling). Non-async handlers are
        # already run in a threadpool by FastAPI, which is why they do not have
        # this problem and why sync handlers are the right choice for the
        # CPU-bound pipeline work elsewhere.
        await run_in_threadpool(write_file, dest, b"".join(chunks))
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    except EncryptionUnavailable as e:
        # Configured-but-broken encryption must not degrade to plaintext.
        dest.unlink(missing_ok=True)
        logger.error("upload rejected: encryption unavailable", extra={"project_id": project.id})
        raise HTTPException(500, str(e)) from e
    finally:
        chunks.clear()

    project.upload_path = dest
    project.status = "uploaded"
    store.save(project)
    logger.info("project %s uploaded %d bytes", project.id, total)
    bus.publish(Event(EventType.PROJECT_UPLOADED, project_id=project.id, detail={"bytes": total}))
    return _summary(project)


async def _receive(file: UploadFile, dest: Path) -> int:
    """Read an upload within MAX_UPLOAD_BYTES and store it encrypted. Returns its size."""
    total = 0
    chunks: List[bytes] = []
    try:
        while chunk := await file.read(_UPLOAD_CHUNK):
            total += len(chunk)
            if total > MAX_UPLOAD_BYTES:
                raise HTTPException(413, f"file exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit")
            chunks.append(chunk)
        await run_in_threadpool(write_file, dest, b"".join(chunks))
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    except EncryptionUnavailable as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(500, str(e)) from e
    finally:
        chunks.clear()
    return total


@router.post("/projects/{pid}/performance", dependencies=[Depends(require_api_key), Depends(limit_writes)])
async def upload_performance(
    pid: str,
    file: UploadFile,
    percentile: int = Form(95),
    history_days: float = Form(30),
    user: Optional[User] = Depends(current_user),
) -> dict:
    """A performance history to size from: one row per machine per sample (ADR 0109)."""
    project = _require_project(pid, user, Role.EDITOR)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".csv", ".xlsx"}:
        raise HTTPException(400, f"unsupported file type '{suffix}' (expected .csv or .xlsx)")
    if not 1 <= percentile <= 100:
        raise HTTPException(400, "percentile must be between 1 and 100")
    if not 1 <= history_days <= 366:
        raise HTTPException(400, "history_days must be between 1 and 366")
    dest = project.workspace / f"performance{suffix}"
    total = await _receive(file, dest)
    # Read it now, so a file with no machine or use columns fails here, not at run.
    try:
        with _plaintext_file(dest) as readable:
            machines = len(await run_in_threadpool(read_performance, readable))
    except (PerformanceFileError, UnsafeSpreadsheet, InventoryTooLarge, ValueError) as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, f"performance file: {e}") from e
    project.performance = {"path": str(dest), "percentile": percentile, "history_days": history_days}
    store.save(project)
    logger.info("project %s performance history: %d bytes, %d machines", project.id, total, machines)
    return {**_summary(project), "performance": {"machines": machines, "percentile": percentile,
                                                 "history_days": history_days}}


@router.delete("/projects/{pid}/performance", dependencies=[Depends(require_api_key), Depends(limit_writes)])
def delete_performance(pid: str, user: Optional[User] = Depends(current_user)) -> dict:
    project = _require_project(pid, user, Role.EDITOR)
    if project.performance and project.performance.get("path"):
        Path(project.performance["path"]).unlink(missing_ok=True)
    project.performance = None
    store.save(project)
    return _summary(project)


def _execute_run(project: Project) -> None:
    """Run the pipeline for a project and update its status/summary in place.

    Raises the original pipeline exceptions (PlanValidationError /
    PolicyViolationError / ValueError) after marking the project failed — the
    caller maps them to HTTP codes (sync) or to a failed job (async).
    """
    out_dir = project.workspace / "project"
    # One run per project at a time, across every instance. Acquired here
    # rather than in the endpoints so the sync and async paths cannot race
    # each other either. Released in `finally` on every exit — including an
    # exception nobody anticipated — because a project stuck on `running`
    # until the lease expires is a worse outcome than any error.
    if not store.try_begin_run(project.id):
        raise RunInProgress(project.id)
    try:
        _execute_run_locked(project, out_dir)
    finally:
        store.end_run(project.id)


def _run_failed(project: Project, failure: str, started: float) -> None:
    bus.publish(Event(EventType.RUN_FAILED, project_id=project.id, detail={
        "target": project.target, "failure": failure,
        "duration_s": round(time.time() - started, 1)}))


def _execute_run_locked(project: Project, out_dir: Path) -> None:
    started = time.time()
    try:
        perf = project.performance or {}
        with _plaintext_upload(project) as readable, (
                _plaintext_file(Path(perf["path"])) if perf.get("path") else nullcontext()) as perf_readable:
            result = run_pipeline(
                input_path=readable,
                perf_path=perf_readable,
                percentile=int(perf.get("percentile", 95)),
                history_days=float(perf.get("history_days", 30)),
                project_name=project.name,
                out_dir=str(out_dir),
                target=project.target,
                source=project.source,
                column_map=project.column_map,
                region=project.region,
                provider=get_provider(get_target(project.target), name=project.provider),
                make_zip=True,
                policy_config=project.policy,
                renderer=project.renderer,
            )
    except (PlanValidationError, PolicyViolationError, ValueError) as e:
        project.status = "failed"
        if isinstance(e, PlanValidationError):
            project.error = "; ".join(e.issues)
        elif isinstance(e, PolicyViolationError):
            project.error = "; ".join(f"[{v.policy}] {v.message}" for v in e.violations)
        else:
            project.error = str(e)
        store.save(project)
        _run_failed(project, "plan validation" if isinstance(e, PlanValidationError)
                    else "policy violation" if isinstance(e, PolicyViolationError)
                    else "invalid input", started)
        raise
    except Exception:
        # Anything nobody anticipated. The API still answers 500 — that is
        # correct, it *is* our fault — but the project must not be left
        # reading "running": the caller would wait on a run that is not
        # happening, and the next attempt would look like a takeover of a
        # live run rather than a retry of a dead one.
        project.status = "failed"
        project.error = "the run stopped unexpectedly; retry, and report it if it recurs"
        store.save(project)
        _run_failed(project, "unexpected error", started)
        raise

    confidence = score_plan(result.plan, result.vms)
    project.project_dir = result.project_dir
    project.zip_path = result.zip_path
    project.status = "completed"
    _costs = estimate_costs(result.plan)
    project.summary = {
        "vm_count": result.plan.vm_count,
        # The itemized total, matching the executive report and the generated
        # README in the same bundle (ADR 0039). `compute_monthly_cost_usd` is
        # kept alongside it so a caller can still see the instance-only figure.
        "estimated_monthly_cost_usd": _costs.total,
        # False for an on-premises target. The UI must render the absence, not
        # the zero — "$0.00" next to five priced clouds reads as free.
        "priced": _costs.priced,
        "pricing_basis": _costs.pricing_basis,
        "compute_monthly_cost_usd": _costs.compute,
        "cost_breakdown": _costs.model_dump(),
        "pricing_source": result.plan.pricing_source,
        # Surfaced so a dashboard can say *why* the numbers are catalog rates
        # rather than leaving a customer to assume they are real market prices.
        "pricing_source_degraded": result.plan.pricing_source_degraded,
        "right_sized_count": sum(1 for c in result.plan.compute if c.right_sized),
        # Workloads larger than anything in the catalog: the plan's size for them
        # is too small, and the console says so (ADR 0086).
        "undersized_count": sum(1 for c in result.plan.compute if c.undersized),
        "disk_too_large_count": sum(1 for c in result.plan.compute if c.disk_too_large),
        # How many machines were sized from a performance history (ADR 0109).
        "sized_from_history_count": sum(
            1 for c in result.plan.compute
            if c.decision and any(e.field == "performance_history" for e in c.decision.evidence)),
        "provider_requested": project.provider,
        "provider_used": result.plan.provider_used,
        "confidence": {
            "overall": confidence.overall,
            "level": confidence.level,
            "factor_averages": confidence.factor_averages,
            "low_confidence_count": len(confidence.low_confidence()),
        },
        "policy_warnings": [
            {"policy": v.policy, "message": v.message, "resource": v.resource}
            for v in (result.policy.warnings if result.policy else [])
        ],
        "trace": (
            {"total_ms": result.trace.total_ms,
             "stages": [{"stage": s.stage, "duration_ms": s.duration_ms} for s in result.trace.stages]}
            if result.trace else None
        ),
        # Each row carries how its size was reached, not just what was chosen.
        # A reviewer's first question about a recommendation is what it rested
        # on, and a table of instance types alone cannot answer it.
        "instances": [
            {
                "vm": c.vm_name,
                "instance_type": c.instance_type,
                "tier": c.tier.value,
                "undersized": c.undersized,
                "disk_too_large": c.disk_too_large,
                "sized_from_history": any(e.field == "performance_history" for e in c.decision.evidence)
                if c.decision else False,
                "basis": c.decision.basis.value if c.decision else None,
                "basis_label": c.decision.basis.label if c.decision else None,
                "evidence": (
                    [{"field": e.field, "value": e.value, "source": e.source}
                     for e in c.decision.evidence] if c.decision else []
                ),
                "assumptions": c.decision.assumptions if c.decision else [],
                "unknowns": c.decision.unknowns if c.decision else [],
            }
            for c in result.plan.compute
        ],
        # Estate-level honesty marker: how many sizes rest on measurement rather
        # than on what somebody once provisioned.
        "measured_sizing_count": sum(
            1 for c in result.plan.compute if c.decision and c.decision.basis.is_measured
        ),
    }
    store.save(project)
    logger.info("project %s generated %d instances", project.id, result.plan.vm_count)
    bus.publish(Event(EventType.RUN_COMPLETED, project_id=project.id, detail={
        "target": project.target, "vm_count": result.plan.vm_count,
        "monthly_cost_usd": round(_costs.total, 2), "priced": _costs.priced,
        "duration_s": round(time.time() - started, 1)}))


@router.post("/projects/{pid}/run", dependencies=[Depends(require_api_key), Depends(limit_writes)])
def run(pid: str, user: Optional[User] = Depends(current_user)) -> dict:
    """Synchronous run — generates in-request. See POST /jobs for the async path."""
    project = _require_project(pid, user, Role.EDITOR)
    if project.upload_path is None:
        raise HTTPException(400, "no file uploaded for this project")
    try:
        _execute_run(project)
    except RunInProgress:
        raise HTTPException(
            409, "a run is already in progress for this project; wait for it to finish"
        ) from None
    except PlanValidationError as e:
        raise HTTPException(422, {"message": "plan failed validation", "issues": e.issues}) from e
    except PolicyViolationError as e:
        msgs = [f"[{v.policy}] {v.message}" for v in e.violations]
        raise HTTPException(422, {"message": "plan violates policy", "violations": msgs}) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return _summary(project)


def _run_project_job(project_id: str) -> None:
    """Durable-queue entry point: look the project up, then run it.

    The queue stores a project id rather than a closure, so the work has to be
    re-resolved from the store on whichever process picks it up — possibly a
    different one from the process that accepted the request.
    """
    project = store.get(project_id)
    if project is None:
        raise RuntimeError(f"project {project_id} no longer exists")
    _execute_run(project)


jobs.register("run", _run_project_job)
jobs.start()


@router.post("/projects/{pid}/jobs", status_code=202, dependencies=[Depends(require_api_key), Depends(limit_writes)])
def create_job(pid: str, user: Optional[User] = Depends(current_user)) -> dict:
    """Asynchronous run — enqueue the pipeline and return a job id to poll."""
    project = _require_project(pid, user, Role.EDITOR)
    if project.upload_path is None:
        raise HTTPException(400, "no file uploaded for this project")
    project.status = "queued"
    store.save(project)
    job = jobs.submit(project.id, lambda: _execute_run(project))
    return job.to_dict()


@router.get("/jobs/{job_id}", dependencies=[Depends(require_api_key), Depends(limit_reads)])
def get_job(job_id: str, user: Optional[User] = Depends(current_user)) -> dict:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "job not found")
    # A job id is a handle to a project, so it inherits that project's access
    # check — otherwise a guessed job id would expose another tenant's summary.
    _require_project(job.project_id, user)
    data = job.to_dict()
    project = store.get(job.project_id)
    if project is not None:
        data["project"] = _summary(project)
    return data


@router.get("/audit", dependencies=[Depends(require_api_key), Depends(limit_reads)])
def get_audit(
    project_id: Optional[str] = None,
    limit: int = 100,
    user: Optional[User] = Depends(current_user),
) -> list:
    """Recent audit events (newest first), scoped to the caller's own projects.

    The unfiltered trail names every tenant's project ids and activity, so in
    multi-tenant mode it is filtered to projects the caller owns rather than
    returned whole.
    """
    if project_id is not None:
        _require_project(project_id, user)
        return [e.to_dict() for e in audit.recent(project_id=project_id, limit=min(limit, 1000))]

    events = audit.recent(limit=min(limit, 1000))
    if user is None:
        return [e.to_dict() for e in events]  # single-tenant: one operator, one trail
    owned = {p.id for p in store.list_for_owner(user.id)}
    return [e.to_dict() for e in events if e.project_id in owned]


@router.post("/projects/{pid}/recommend", dependencies=[Depends(require_api_key), Depends(limit_writes)])
def recommend_cloud(
    pid: str,
    weights: Optional[ScoringWeights] = Body(default=None),
    user: Optional[User] = Depends(current_user),
) -> dict:
    # A recommendation is read-only analysis, but it builds a plan per cloud —
    # five full pipelines of real CPU — so it is gated as work, not as a read.
    # `weights` is optional: no body means the default, neutral weighting, so
    # existing callers are unaffected. Invalid weights are a 422 from the model.
    project = _require_project(pid, user, Role.EDITOR)
    if project.upload_path is None:
        raise HTTPException(400, "no file uploaded for this project")

    vms = _parse_inventory(project)
    try:
        return recommend(vms, weights=weights).model_dump()
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/projects/{pid}/assess", dependencies=[Depends(require_api_key), Depends(limit_writes)])
def assess_estate(pid: str, user: Optional[User] = Depends(current_user)) -> dict:
    project = _require_project(pid, user, Role.EDITOR)
    if project.upload_path is None:
        raise HTTPException(400, "no file uploaded for this project")

    vms = _parse_inventory(project)
    # `resolve_source` sniffs the file to auto-detect, so it needs plaintext too.
    with _plaintext_upload(project) as readable:
        src = resolve_source(readable, project.source)
    a = assess(vms, project_name=project.name, source_platform=src.name)
    return a.model_dump(mode="json")


@router.post(
    "/projects/{pid}/report",
    response_class=HTMLResponse,
    dependencies=[Depends(require_api_key), Depends(limit_writes)],
)
def executive_report(pid: str, include_recommendation: bool = True,
                     format: str = "html",
                     user: Optional[User] = Depends(current_user)) -> Response:
    project = _require_project(pid, user, Role.VIEWER)
    if project.upload_path is None:
        raise HTTPException(400, "no file uploaded for this project")

    vms = _parse_inventory(project)
    with _plaintext_upload(project) as readable:
        src = resolve_source(readable, project.source)
    target = get_target(project.target)
    plan = build_migration_plan(
        vms, project_name=project.name, target=target, region=project.region,
        source_platform=getattr(src, "source_platform", src.name),
    )
    rec = recommend(vms) if include_recommendation else None
    html = build_executive_report(plan, vms, recommendation=rec)

    if format.lower() == "pdf":
        try:
            pdf = render_pdf(html)
        except PdfUnavailable as e:
            # 501, not 500: the request was valid and the server simply does not
            # offer this representation. A 500 would send the caller hunting for
            # a bug that does not exist.
            raise HTTPException(501, str(e)) from e
        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={
                "Content-Disposition":
                    f'attachment; filename="{_safe_filename(project.name)}-report.pdf"'
            },
        )
    if format.lower() != "html":
        raise HTTPException(400, "format must be 'html' or 'pdf'")
    return HTMLResponse(html)


@router.get("/projects/{pid}/download", dependencies=[Depends(require_api_key), Depends(limit_reads)])
def download(pid: str, user: Optional[User] = Depends(current_user)) -> FileResponse:
    project = _require_project(pid, user, Role.VIEWER)
    if not project.zip_path or not Path(project.zip_path).exists():
        raise HTTPException(409, "project has not been generated yet; call /run first")
    return FileResponse(
        path=str(project.zip_path),
        media_type="application/zip",
        filename=f"{project.name}.zip",
    )


class GrantAccess(BaseModel):
    email: str
    role: str = Role.VIEWER.value


@router.get("/projects/{pid}/members", dependencies=[Depends(require_api_key), Depends(limit_reads)])
def list_members(pid: str, user: Optional[User] = Depends(current_user)) -> list:
    """Who has access. Visible to anyone with access — knowing who else can see
    a project is part of understanding your own exposure."""
    project = _require_project(pid, user, Role.VIEWER)
    return memberships.members(pid, project.owner_id)


@router.post("/projects/{pid}/members", status_code=201,
             dependencies=[Depends(require_api_key), Depends(limit_writes)])
def grant_access(pid: str, body: GrantAccess,
                 user: Optional[User] = Depends(current_user)) -> dict:
    """Grant a user a role on this project. Admin only."""
    project = _require_project(pid, user, Role.ADMIN)
    if accounts is None:
        raise HTTPException(400, "sharing requires multi-tenant mode (IACTRANSLATE_AUTH=session)")
    try:
        role = parse_role(body.role)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e

    target_user = accounts.get_user_by_email(body.email)
    if target_user is None:
        # Deliberately explicit: the caller is an admin of this project and is
        # naming someone they intend to work with. Hiding the difference between
        # "no such account" and "granted" would leave them unable to tell a typo
        # from a silent success.
        raise HTTPException(404, f"no account for '{body.email}'")
    if target_user.id == project.owner_id:
        raise HTTPException(400, "the owner already administers this project")

    memberships.grant(pid, target_user.id, role)
    logger.info("granted %s on project %s", role.value, pid,
                extra={"project_id": pid, "role": role.value})
    return {"user_id": target_user.id, "role": role.value, "owner": False}


@router.delete("/projects/{pid}/members/{user_id}",
               dependencies=[Depends(require_api_key), Depends(limit_writes)])
def revoke_access(pid: str, user_id: str,
                  user: Optional[User] = Depends(current_user)) -> dict:
    """Revoke a grant. Admin only, and the owner cannot be removed —
    a project with no administrator is unrecoverable without a database edit."""
    project = _require_project(pid, user, Role.ADMIN)
    if user_id == project.owner_id:
        raise HTTPException(400, "the owner cannot be removed from their own project")
    if not memberships.revoke(pid, user_id):
        raise HTTPException(404, "no such grant on this project")
    logger.info("revoked access on project %s", pid, extra={"project_id": pid})
    return {"revoked": user_id}



# --------------------------------------------------------------------------- #
# Organisations (ADR 0080)
# --------------------------------------------------------------------------- #


class CreateOrg(BaseModel):
    name: str


class RenameOrg(BaseModel):
    name: str


class OrgRoleChange(BaseModel):
    role: str


class InviteMember(BaseModel):
    email: str
    role: str = OrgRole.MEMBER.value


class AcceptInvitation(BaseModel):
    token: str


class MoveProject(BaseModel):
    #: The org to move into, or null to make the project personal again.
    org_id: Optional[str] = None


def _signed_in(user: Optional[User]) -> User:
    if accounts is None:
        raise HTTPException(400, "organisations require multi-tenant mode (IACTRANSLATE_AUTH=session)")
    if user is None:
        raise HTTPException(401, "not signed in")
    return user


def _require_org(org_id: str, user: User, role: OrgRole = OrgRole.MEMBER):
    """Same rule as projects: not a member is 404, too junior is 403."""
    org = orgs.get(org_id)
    held = orgs.role_of(org_id, user.id) if org else None
    if org is None or held is None:
        raise HTTPException(404, "organisation not found")
    if not org_at_least(held, role):
        raise HTTPException(403, f"this needs the '{role.value}' role in the organisation; "
                                 f"you have '{held.value}'")
    return org, held


def _org_summary(org, role: OrgRole) -> dict:
    return {"id": org.id, "name": org.name, "created_at": org.created_at, "role": role.value}


@router.post("/orgs", status_code=201, dependencies=[Depends(limit_writes)])
def create_org(body: CreateOrg, user: Optional[User] = Depends(current_user)) -> dict:
    user = _signed_in(user)
    try:
        org = orgs.create_org(body.name, user.id)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    logger.info("org created", extra={"org_id": org.id, "user_id": user.id})
    return _org_summary(org, OrgRole.OWNER)


@router.get("/orgs", dependencies=[Depends(limit_reads)])
def list_orgs(user: Optional[User] = Depends(current_user)) -> list:
    user = _signed_in(user)
    return [_org_summary(org, role) for org, role in orgs.orgs_for(user.id)]


@router.get("/orgs/{org_id}", dependencies=[Depends(limit_reads)])
def get_org(org_id: str, user: Optional[User] = Depends(current_user)) -> dict:
    user = _signed_in(user)
    org, role = _require_org(org_id, user)
    members = []
    for m in orgs.members(org_id):
        member = accounts.get_user(m["user_id"])
        members.append({**m, "email": member.email if member else None})
    return {**_org_summary(org, role), "members": members,
            "projects": len(store.list_for_org(org_id))}


@router.patch("/orgs/{org_id}", dependencies=[Depends(limit_writes)])
def rename_org(org_id: str, body: RenameOrg, user: Optional[User] = Depends(current_user)) -> dict:
    user = _signed_in(user)
    _require_org(org_id, user, OrgRole.ADMIN)
    try:
        orgs.rename(org_id, body.name)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    org, role = _require_org(org_id, user)
    return _org_summary(org, role)


@router.delete("/orgs/{org_id}", status_code=204, dependencies=[Depends(limit_writes)])
def delete_org(org_id: str, user: Optional[User] = Depends(current_user)) -> Response:
    """Owners only. Projects are not deleted: each goes back to its owner."""
    user = _signed_in(user)
    _require_org(org_id, user, OrgRole.OWNER)
    store.release_org(org_id)
    orgs.delete_org(org_id)
    logger.info("org deleted", extra={"org_id": org_id, "user_id": user.id})
    return Response(status_code=204)


@router.patch("/orgs/{org_id}/members/{member_id}", dependencies=[Depends(limit_writes)])
def change_org_role(org_id: str, member_id: str, body: OrgRoleChange,
                    user: Optional[User] = Depends(current_user)) -> dict:
    user = _signed_in(user)
    _, held = _require_org(org_id, user, OrgRole.ADMIN)
    try:
        role = parse_org_role(body.role)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    current = orgs.role_of(org_id, member_id)
    # Only an owner may make or unmake owners; an admin could otherwise
    # promote themselves past the people who appointed them.
    if (role == OrgRole.OWNER or current == OrgRole.OWNER) and held != OrgRole.OWNER:
        raise HTTPException(403, "only an owner can change who is an owner")
    try:
        orgs.set_role(org_id, member_id, role)
    except OrgError as e:
        raise HTTPException(400, str(e)) from None
    return {"user_id": member_id, "role": role.value}


@router.delete("/orgs/{org_id}/members/{member_id}", dependencies=[Depends(limit_writes)])
def remove_org_member(org_id: str, member_id: str,
                      user: Optional[User] = Depends(current_user)) -> dict:
    """Admins remove members; anyone may remove themselves (leave)."""
    user = _signed_in(user)
    _, held = _require_org(org_id, user)
    if member_id != user.id:
        if not org_at_least(held, OrgRole.ADMIN):
            raise HTTPException(403, "only an admin can remove other members")
        if orgs.role_of(org_id, member_id) == OrgRole.OWNER and held != OrgRole.OWNER:
            raise HTTPException(403, "only an owner can remove an owner")
    try:
        orgs.remove_member(org_id, member_id)
    except OrgError as e:
        raise HTTPException(400, str(e)) from None
    return {"removed": member_id}


@router.post("/orgs/{org_id}/invitations", status_code=201, dependencies=[Depends(limit_writes)])
def invite_member(org_id: str, body: InviteMember, request: Request,
                  user: Optional[User] = Depends(current_user)) -> dict:
    user = _signed_in(user)
    org, held = _require_org(org_id, user, OrgRole.ADMIN)
    # Per inviter, so the endpoint can't be used to mail-bomb an address.
    limit_auth(request, user.email)
    try:
        role = parse_org_role(body.role)
        address = validate_email(body.email)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    if role == OrgRole.OWNER and held != OrgRole.OWNER:
        raise HTTPException(403, "only an owner can invite an owner")
    invitee = accounts.get_user_by_email(address)
    if invitee is not None and orgs.role_of(org_id, invitee.id) is not None:
        raise HTTPException(409, f"{address} is already a member")
    inv, token = orgs.invite(org_id, address, role, user.id)
    deliver_invitation(address, token, org=org.name, inviter=user.email, role=role.value)
    logger.info("org invitation issued", extra={"org_id": org_id, "role": role.value})
    return {**inv.to_dict(), "emailed": email_enabled()}


@router.get("/orgs/{org_id}/invitations", dependencies=[Depends(limit_reads)])
def list_org_invitations(org_id: str, user: Optional[User] = Depends(current_user)) -> list:
    user = _signed_in(user)
    _require_org(org_id, user, OrgRole.ADMIN)
    return [i.to_dict() for i in orgs.pending_for_org(org_id)]


@router.delete("/orgs/{org_id}/invitations/{invitation_id}", status_code=204,
               dependencies=[Depends(limit_writes)])
def withdraw_invitation(org_id: str, invitation_id: str,
                        user: Optional[User] = Depends(current_user)) -> Response:
    user = _signed_in(user)
    _require_org(org_id, user, OrgRole.ADMIN)
    if not orgs.revoke_invitation(org_id, invitation_id):
        raise HTTPException(404, "no such invitation")
    return Response(status_code=204)


@router.get("/invitations", dependencies=[Depends(limit_reads)])
def my_invitations(user: Optional[User] = Depends(current_user)) -> list:
    """Invitations to the caller's address, to accept in the app.

    Empty until the address is verified: otherwise whoever registered someone
    else's address would learn which organisations invited its owner.
    """
    user = _signed_in(user)
    if not user.email_verified:
        return []
    out = []
    for inv in orgs.pending_for_email(user.email):
        org = orgs.get(inv.org_id)
        if org is not None:
            out.append({**inv.to_dict(), "org_name": org.name})
    return out


def _accept(inv, user: User) -> dict:
    try:
        role = orgs.accept(inv, user.id)
    except OrgError as e:
        raise HTTPException(400, str(e)) from None
    org = orgs.get(inv.org_id)
    logger.info("org invitation accepted", extra={"org_id": inv.org_id, "user_id": user.id})
    return _org_summary(org, role)


@router.post("/invitations/accept", dependencies=[Depends(limit_writes)])
def accept_invitation_by_link(body: AcceptInvitation, request: Request,
                              user: Optional[User] = Depends(current_user)) -> dict:
    """From the emailed link. Holding the token shows the mail arrived, so
    a signed-in user with the invited address is verified by accepting."""
    user = _signed_in(user)
    limit_auth(request, user.email)
    inv = orgs.by_token(body.token)
    if inv is None:
        raise HTTPException(400, "this invitation link is invalid or has already been used")
    if inv.email != user.email:
        # Says which address without revealing anything new: the link was
        # sent there, and whoever holds it read that email.
        raise HTTPException(403, f"this invitation is for {inv.email}; sign in with that address")
    result = _accept(inv, user)
    accounts.mark_email_verified(user.id)
    return result


@router.post("/invitations/{invitation_id}/accept", dependencies=[Depends(limit_writes)])
def accept_invitation_in_app(invitation_id: str,
                             user: Optional[User] = Depends(current_user)) -> dict:
    """In the console, without the email. Needs a verified address: otherwise
    whoever registered the invited address first could accept for its owner."""
    user = _signed_in(user)
    inv = orgs.by_id(invitation_id)
    if inv is None or inv.email != user.email:
        raise HTTPException(404, "invitation not found")
    if not user.email_verified:
        raise HTTPException(403, "confirm your email address first, or accept from the emailed link")
    return _accept(inv, user)


@router.post("/invitations/{invitation_id}/decline", status_code=204,
             dependencies=[Depends(limit_writes)])
def decline_invitation(invitation_id: str, user: Optional[User] = Depends(current_user)) -> Response:
    user = _signed_in(user)
    inv = orgs.by_id(invitation_id)
    if inv is None or inv.email != user.email:
        raise HTTPException(404, "invitation not found")
    orgs.decline(inv)
    return Response(status_code=204)


@router.put("/projects/{pid}/org", dependencies=[Depends(require_api_key), Depends(limit_writes)])
def move_project(pid: str, body: MoveProject, user: Optional[User] = Depends(current_user)) -> dict:
    """Move a project into an org, or back to personal.

    Only the project's owner, and only into an org they belong to. Moving
    changes who can see the project, which is the owner's decision; an org
    admin who isn't the owner can't pull someone's project into or out of it.
    """
    user = _signed_in(user)
    project = _require_project(pid, user, Role.ADMIN)
    if project.owner_id != user.id:
        raise HTTPException(403, "only the project's owner can move it")
    if body.org_id is not None:
        _require_org(body.org_id, user)
    store.set_org(pid, body.org_id)
    project = store.get(pid)
    return _summary(project)


def _federated_user(accts, email: str, proven: bool) -> User:
    """The account an identity provider signs in as, shared by OIDC and SAML."""
    user = accts.get_user_by_email(email)
    if user is None:
        # Just-in-time provisioning. The password is random and never used —
        # an SSO account must not also be reachable by password, or the identity
        # provider stops being the only way in.
        user = accts.create_user(email, secrets.token_urlsafe(32))
        logger.info("provisioned user from sso", extra={"user_id": user.id})
    elif proven and not user.email_verified:
        # Pre-account takeover: anyone could have registered this address with
        # a password before its real owner first signed in with SSO. Linking
        # would hand the owner an account the squatter can still open. The
        # provider has just proven ownership, so the unproven password and
        # every session it made are revoked.
        accts.set_password(user.id, secrets.token_urlsafe(32))
        accts.delete_sessions_for_user(user.id)
        logger.warning("sso claimed an unverified account; its password and sessions were revoked",
                       extra={"user_id": user.id})
    # Only the provider's assertion counts. With trust_unverified_email the
    # operator accepted an unasserted address, which proves nothing.
    if proven:
        accts.mark_email_verified(user.id)
    return accts.get_user(user.id)


@router.get("/auth/methods")
def auth_methods() -> dict:
    """How to sign in here, for the sign-in screen. Public: it says which
    buttons to draw, nothing about any account."""
    return {"password": accounts is not None,
            "saml": accounts is not None and saml_config is not None,
            "oidc": accounts is not None and sso_config is not None,
            # What to call the OIDC provider on its button, when known.
            "oidc_name": _oidc.provider_name(sso_config) if accounts is not None else None}


def _app_url(path: str) -> str:
    return os.getenv("IACTRANSLATE_APP_URL", "http://localhost:3000").rstrip("/") + path


def _require_saml():
    if saml_config is None:
        raise HTTPException(404, "SAML single sign-on is not configured on this deployment")
    return saml_config


@router.get("/auth/saml/metadata")
def saml_metadata() -> Response:
    """This service provider's metadata, for registering it with the IdP."""
    return Response(_saml.sp_metadata(_require_saml()), media_type="application/samlmetadata+xml")


@router.get("/auth/saml/login", dependencies=[Depends(limit_auth)])
def saml_login() -> Response:
    """Send the browser to the IdP with a fresh request.

    The request id goes in a cookie as well as the database, so the response
    is accepted only in the browser that asked for it (no login CSRF).
    SameSite=None because the IdP's POST back is cross-site.
    """
    config = _require_saml()
    _require_accounts()
    request_id = saml_requests.begin()
    response = Response(status_code=302, headers={"Location": _saml.redirect_url(config, request_id)})
    response.set_cookie(_saml.REQUEST_COOKIE, request_id, max_age=_saml.REQUEST_TTL_SECONDS,
                        httponly=True, secure=True, samesite="none", path="/")
    return response


@router.post("/auth/saml/acs", dependencies=[Depends(limit_auth)])
def saml_acs(request: Request, SAMLResponse: str = Form(""), RelayState: str = Form("")) -> Response:  # noqa: N803 — SAML's field names
    """The IdP posts the signed response here. Success sets the session and
    returns the browser to the console. Failure returns it to sign-in with a
    generic message; the reason goes to the log, where it helps the operator
    without telling a prober which check they tripped."""
    config = _require_saml()
    accts = _require_accounts()
    request_id = request.cookies.get(_saml.REQUEST_COOKIE, "")
    try:
        # Single use before anything else, so a replay can't race the original.
        if not saml_requests.consume(request_id):
            raise _saml.SamlError("no outstanding request for this browser (expired, replayed or unsolicited)")
        name_id, email = _saml.validate_response(config, SAMLResponse, request_id)
    except _saml.SamlError as e:
        logger.warning("saml response rejected", extra={"reason": str(e)})
        failed = Response(status_code=303, headers={"Location": _app_url("/console?sso=failed")})
        failed.delete_cookie(_saml.REQUEST_COOKIE, path="/")
        return failed

    user = _federated_user(accts, email, proven=True)
    response = Response(status_code=303, headers={"Location": _app_url("/console")})
    response.delete_cookie(_saml.REQUEST_COOKIE, path="/")
    _set_session_cookie(response, accts.create_session(user.id))
    logger.info("saml login", extra={"user_id": user.id, "subject": name_id})
    return response


@router.get("/auth/sso/login", dependencies=[Depends(limit_auth)])
def sso_login(request: Request) -> Response:
    """Start the authorization-code flow: redirect the browser to the provider."""
    if sso_config is None:
        raise HTTPException(404, "single sign-on is not configured on this deployment")
    _require_accounts()
    login = sso_logins.begin()
    try:
        url = _oidc.authorization_url(sso_config, login)
    except _oidc.OidcError as e:
        logger.error("sso login could not start", exc_info=True)
        raise HTTPException(502, f"identity provider unavailable: {e}") from e
    # 302 rather than a JSON body: this is a browser flow, and the caller is a
    # browser following a link. The state cookie ties the callback to this
    # browser (login CSRF); Lax suffices for the provider's top-level GET back.
    response = Response(status_code=302, headers={"Location": url})
    response.set_cookie(_oidc.STATE_COOKIE, login.state, max_age=int(_oidc.STATE_TTL_SECONDS),
                        httponly=True, secure=True, samesite="lax", path="/")
    return response


@router.get("/auth/sso/callback", dependencies=[Depends(limit_auth)])
def sso_callback(request: Request, code: str = "", state: str = "", error: str = "") -> Response:
    """Complete the flow: validate the ID token, sign in, return to the console.

    Any failure sends the browser to `/console?sso=failed` with a generic
    message. The reason is logged: it can name issuers, audiences and claim
    contents, which helps the operator and would help someone probing.
    """
    if sso_config is None:
        raise HTTPException(404, "single sign-on is not configured on this deployment")
    accts = _require_accounts()
    expected_state = request.cookies.get(_oidc.STATE_COOKIE, "")
    try:
        if error:
            raise _oidc.OidcError(f"identity provider returned an error: {error[:200]}")
        if not code or not state:
            raise _oidc.OidcError("callback is missing code or state")
        # This browser must be the one that started this login (login CSRF).
        if not expected_state or not secrets.compare_digest(expected_state, state):
            raise _oidc.OidcError("state does not match this browser's login")
        login = sso_logins.consume(state)
        tokens = _oidc.exchange_code(sso_config, code, login.verifier)
        id_token = tokens.get("id_token") if isinstance(tokens, dict) else None
        if not id_token:
            raise _oidc.OidcError("token response carried no id_token")
        claims = _oidc.verify_id_token(sso_config, id_token, login.nonce)
        subject, email = _oidc.identity_from_claims(sso_config, claims)
    except _oidc.OidcError as e:
        logger.warning("sso callback rejected", extra={"reason": str(e)})
        failed = Response(status_code=303, headers={"Location": _app_url("/console?sso=failed")})
        failed.delete_cookie(_oidc.STATE_COOKIE, path="/")
        return failed

    user = _federated_user(accts, email, proven=claims.get("email_verified") is True)
    response = Response(status_code=303, headers={"Location": _app_url("/console")})
    response.delete_cookie(_oidc.STATE_COOKIE, path="/")
    _set_session_cookie(response, accts.create_session(user.id))
    logger.info("sso login", extra={"user_id": user.id, "subject": subject})
    return response


# --------------------------------------------------------------------------- #
# Mounting
# --------------------------------------------------------------------------- #

API_VERSION = "v1"
_DEPRECATION_NOTE = (
    'unversioned paths are deprecated; use /v1'
)

app.include_router(router, prefix=f"/{API_VERSION}")

# Legacy, unprefixed mount. Kept so the web app and any existing caller keep
# working; removing it is a breaking change and belongs in a major release.
app.include_router(router, include_in_schema=False)


@app.middleware("http")
async def _deprecate_unversioned(request: Request, call_next):
    """Mark responses served from the legacy unprefixed paths.

    A client should be able to discover the move without reading a changelog,
    and a deployment should be able to measure how much traffic still needs
    migrating before the legacy mount is removed. `/health` and `/metrics` are
    versionless by design and are not flagged.
    """
    response = await call_next(request)
    path = request.url.path
    if not path.startswith(f"/{API_VERSION}/") and path not in ("/health", "/metrics"):
        response.headers.setdefault("Deprecation", "true")
        response.headers.setdefault("Warning", f'299 - "{_DEPRECATION_NOTE}"')
        response.headers.setdefault("Link", f'</{API_VERSION}{path}>; rel="successor-version"')
    return response
