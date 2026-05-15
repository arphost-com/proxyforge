import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .api import (
    admins,
    api_tokens,
    auth,
    client,
    pac,
    socks_users,
    stats,
    system,
    tenants,
)
from .config import settings
from .db import Base, SessionLocal, engine
from . import migrate
from .models import AdminUser
from .security import hash_admin_password
from .services import proxies, stats_tailer

log = logging.getLogger(__name__)


def _bootstrap(session: Session) -> None:
    """Create the bootstrap platform admin if no admin exists yet."""
    if session.query(AdminUser).count() > 0:
        return
    admin = AdminUser(
        email=settings.bootstrap_admin_email,
        password_hash=hash_admin_password(settings.bootstrap_admin_password),
        is_platform_admin=True,
        tenant_id=None,
        enabled=True,
    )
    session.add(admin)
    session.commit()
    log.warning(
        "bootstrapped platform admin %s — change the password immediately",
        settings.bootstrap_admin_email,
    )


def create_app() -> FastAPI:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.dante_dir.mkdir(parents=True, exist_ok=True)

    Base.metadata.create_all(bind=engine)
    migrate.run(engine)

    with SessionLocal() as session:
        _bootstrap(session)
        # Render the current state on every backend boot so a fresh container
        # picks up DB-stored users without needing an admin action first.
        try:
            proxies.apply_all(session)
        except Exception:  # noqa: BLE001 — never fail boot on a reload error
            log.exception("initial proxy render failed; continuing anyway")

    app = FastAPI(title="proxyforge", version="0.1.0")

    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(auth.router)
    app.include_router(admins.router)
    app.include_router(api_tokens.router)
    app.include_router(tenants.router)
    app.include_router(socks_users.router)
    app.include_router(stats.router)
    app.include_router(system.router)
    app.include_router(pac.router)
    app.include_router(client.router)

    # Kick off the squid log tailer as a daemon thread. The lifespan
    # of FastAPI is the process lifespan, so we don't need to add a
    # shutdown hook — daemon threads die with the interpreter.
    stats_tailer.start()

    return app


app = create_app()
