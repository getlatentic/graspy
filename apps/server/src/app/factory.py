"""Builds the app: the REST API, the tutor over A2A and the MCP server.

Everything is wired here, not in a lifespan hook: the Workers ASGI adapter
runs lifespan once per request.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from typing import Any
from urllib.parse import urlsplit

import dspy
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from .agent.lazy_a2a import LazyA2ARoutes
from .agent.memory import ConversationStore, InMemoryConversationStore
from .agent.tutor import Tutor
from .api.account_deletion_routes import account_deletion_router
from .api.account_parent_routes import parent_session_router
from .api.account_pin_routes import parent_pin_router
from .api.account_routes import account_router
from .api.account_voice_routes import account_voice_router
from .api.anonymous_chat import anonymous_turn_refusal, edge_address
from .api.chat_access import chat_refusal
from .api.chat_routes import chat_router
from .api.education_routes import education_router
from .api.learner_routes import learner_router
from .api.routes import api_router
from .api.service_consent import session_consent_refusal
from .api.thread_routes import thread_router
from .api.tv_sign_in_routes import tv_sign_in_router
from .api.voice_routes import voice_router
from .caller import Keeping
from .config.cors import build_origin_rules, origin_matcher
from .domains.curriculum.service import CurriculumService
from .domains.lesson.service import LessonService
from .domains.path.service import LearningPathService
from .domains.subjects.kept import InMemoryKeptSubjects, KeptSubjects
from .domains.subjects.service import SubjectService
from .learner.store import InMemoryLearnerStore, LearnerStore
from .lessons.makers import LessonMaking, TaskLessonMaking
from .lessons.run import LessonRunner
from .lessons.store import InMemoryLessonStore, LessonStore
from .llm.client import build_lm, configure_cache
from .llm.context import ModelContextMiddleware
from .mcp.protocol import Server
from .mcp.routes import MCP_PATH, PUBLIC_MCP_PATH, mcp_routes
from .mcp.views import LocalViews, Views
from .security import firebase_admin
from .security.guard import SessionMiddleware
from .security.headers import SecurityHeadersMiddleware
from .security.rate_limit import Budgets, RateLimitMiddleware
from .security.session import resolve_secret
from .settings import Settings, get_settings
from .threads.store import ThreadStore
from .timing import ServerTimingMiddleware
from .turns.durable import DurableTurns
from .voice.keeping import NO_VOICE, BoundVoice

logger = logging.getLogger(__name__)

DEV_ORIGINS = ["http://localhost:5173", "http://localhost:3000"]


def create_app(
    settings: Settings | None = None,
    *,
    conversations: ConversationStore | None = None,
    lessons: LessonStore | None = None,
    learners: LearnerStore | None = None,
    making: LessonMaking | None = None,
    views: Views | None = None,
    budgets: Budgets | None = None,
    voice: Any | None = None,
    threads: ThreadStore | None = None,
    turns: DurableTurns | None = None,
    class_subjects: KeptSubjects | None = None,
) -> FastAPI:
    """The keyword arguments are the Worker's bindings; without them
    everything is kept in memory, no request budget applies and voice lessons
    are unavailable. ``voice`` is the Worker's env, which the voice modules
    read their bindings from."""
    settings = settings or get_settings()
    if settings.is_deployed and voice is None:
        raise ValueError(
            f"Consent cannot be enforced in {settings.app_env} without the Worker's bindings"
        )
    lm = build_lm(settings)
    logger.info("Serving with model: %s", lm.model)
    configure_cache()

    app = _bare_app(settings)
    session_secret = resolve_secret(settings)
    origins = _origins(settings)
    _add_middleware(app, settings, origins, session_secret, budgets, lm)
    _add_exception_handlers(app)
    keeping = _keeping(
        lessons,
        learners,
        making,
        conversations,
        lm,
        voice,
        threads or _local_threads(),
        budgets,
        class_subjects,
    )
    _add_state(app, settings, session_secret, origins, keeping, views)
    app.state.voice = voice
    app.state.turns = turns
    app.state.tv_db = voice.DB if voice is not None else _local_database()
    app.state.pairing_limiter = budgets.pairing if budgets else None
    app.state.pin_limiter = budgets.pin if budgets else None

    app.include_router(api_router, prefix="/api")
    app.include_router(learner_router, prefix="/api")
    app.include_router(thread_router, prefix="/api")
    app.include_router(chat_router, prefix="/api")
    app.include_router(account_router, prefix="/api")
    app.include_router(account_deletion_router, prefix="/api")
    app.include_router(parent_session_router, prefix="/api")
    app.include_router(parent_pin_router, prefix="/api")
    app.include_router(account_voice_router, prefix="/api")
    app.include_router(tv_sign_in_router, prefix="/api")
    app.include_router(education_router, prefix="/api")
    app.include_router(voice_router, prefix="/api")
    tutor = Tutor(keeping.conversations, app.state.path_service)
    app.routes.append(
        LazyA2ARoutes(
            settings.a2a_path_prefix,
            lambda: _a2a_routes(settings, tutor, keeping, turns, _admit(app)),
        )
    )
    app.routes.extend(mcp_routes())
    return app


def _admit(app: FastAPI):
    """What the A2A tutor asks before it begins a turn: a visitor with no account is limited."""

    def admit(session, headers, chat, turn):
        return anonymous_turn_refusal(
            app.state.tv_db, session, edge_address(headers), chat, turn
        )

    return admit


def _a2a_routes(
    settings: Settings,
    tutor: Tutor,
    keeping: Keeping,
    turns: DurableTurns | None,
    admit,
) -> list:
    """The A2A routes, built, and the SDK imported, by the first A2A request."""
    from .agent.a2a import a2a_routes

    return a2a_routes(settings, tutor, keeping, turns, admit)


def _bare_app(settings: Settings) -> FastAPI:
    expose_docs = not settings.is_deployed
    return FastAPI(
        title="graspy API",
        version="0.1.0",
        docs_url="/api/docs" if expose_docs else None,
        redoc_url="/api/redoc" if expose_docs else None,
        openapi_url="/api/openapi.json" if expose_docs else None,
        swagger_ui_oauth2_redirect_url=None,
    )


def _keeping(
    lessons: LessonStore | None,
    learners: LearnerStore | None,
    making: LessonMaking | None,
    conversations: ConversationStore | None,
    lm: dspy.LM,
    voice: Any | None,
    threads: ThreadStore,
    budgets: Budgets | None,
    class_subjects: KeptSubjects | None,
) -> Keeping:
    lessons = lessons or InMemoryLessonStore()
    learners = learners or InMemoryLearnerStore()
    making = making or TaskLessonMaking(
        LessonRunner(LessonService(), lessons, learners, lm)
    )
    return Keeping(
        learners=learners,
        lessons=lessons,
        making=making,
        conversations=conversations or InMemoryConversationStore(),
        threads=threads,
        voice=NO_VOICE if voice is None else BoundVoice(voice),
        generate=budgets.generate if budgets else None,
        class_subjects=class_subjects or InMemoryKeptSubjects(),
    )


def _local_database():
    """Imported only here: a Worker keeps its data in D1 and has no SQLite."""
    from .local_d1 import LocalD1

    return LocalD1()


def _local_threads() -> ThreadStore:
    return ThreadStore(_local_database())


def _add_state(
    app: FastAPI,
    settings: Settings,
    session_secret: str,
    origins: list[str],
    keeping: Keeping,
    views: Views | None,
) -> None:
    app.state.settings = settings
    app.state.session_secret = session_secret
    app.state.curriculum_service = CurriculumService()
    app.state.subject_service = SubjectService()
    app.state.path_service = LearningPathService()
    app.state.keeping = keeping
    app.state.firebase_admin = firebase_admin.configured(settings)
    app.state.origin_allowed = origin_matcher(origins)
    app.state.framing_hosts = origins
    public = urlsplit(settings.public_base_url)
    app.state.mcp = Server(
        views=views or LocalViews(),
        origin=f"{public.scheme}://{public.netloc}",
        keeping=keeping,
    )
    app.state.mcp_public = replace(app.state.mcp, spoken_only=True)


def _origins(settings: Settings) -> list[str]:
    origins = settings.cors_origins or DEV_ORIGINS
    if "*" in origins:
        raise ValueError(
            'CORS_ORIGINS cannot be "*": the A2A client sends credentialed '
            "requests, which require an explicit origin allowlist."
        )
    return origins


async def _session_refusal(app: FastAPI, session, path: str, settings: Settings):
    """The tutor chat (A2A) is for an account's learner or a visitor with a visitor session, whose
    turns are limited where the turn starts; MCP, which carries the lessons' cards, needs only the
    consent a learner's session already implies."""
    prefix = "/" + settings.a2a_path_prefix.strip("/")
    if path == prefix or path.startswith(f"{prefix}/"):
        return await chat_refusal(app, session)
    return await session_consent_refusal(app, session)


def _add_middleware(
    app: FastAPI,
    settings: Settings,
    origins: list[str],
    session_secret: str,
    budgets: Budgets | None,
    lm: dspy.LM,
) -> None:
    """Added innermost first; the last added is outermost. CORS wraps every
    rejection below it, or a 401 or 429 reaches the browser as an opaque
    network error."""
    app.add_middleware(ModelContextMiddleware, lm=lm)
    app.add_middleware(
        SessionMiddleware,
        prefixes=(settings.a2a_path_prefix, MCP_PATH),
        secret=session_secret,
        open_paths=(PUBLIC_MCP_PATH,),
        check=lambda session, path: _session_refusal(app, session, path, settings),
    )
    if budgets is not None:
        app.add_middleware(
            RateLimitMiddleware,
            budgets=budgets,
            agent_prefix=settings.a2a_path_prefix,
            mcp_path=MCP_PATH,
        )
    exact_origins, origin_regex = build_origin_rules(origins)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=exact_origins,
        allow_origin_regex=origin_regex,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        # Starlette echoes the requested headers rather than "*", which stays
        # valid with credentials; the A2A client's headers vary by version.
        allow_headers=["*"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(ServerTimingMiddleware)


def _add_exception_handlers(app: FastAPI) -> None:
    def rejection(path: str, errors: list) -> JSONResponse:
        # Without the rejected value: echoing it reflects attacker bytes and
        # turns an oversized parameter into an oversized response.
        detail = [
            {key: value for key, value in error.items() if key != "input"}
            for error in errors
        ]
        logger.warning("Rejected request to %s: %d problem(s)", path, len(detail))
        return JSONResponse(
            status_code=422,
            content={"error": "Invalid request", "detail": jsonable_encoder(detail)},
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_parameters(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return rejection(request.url.path, exc.errors())

    # A handler building a model from parameters the parser accepted.
    @app.exception_handler(ValidationError)
    async def invalid_request(request: Request, exc: ValidationError) -> JSONResponse:
        return rejection(
            request.url.path, exc.errors(include_url=False, include_input=False)
        )
