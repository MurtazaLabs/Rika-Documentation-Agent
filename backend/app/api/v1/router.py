"""Versioned API router (``/api/v1``).

Projects, documents, uploads, ingestion jobs, retrieval, chat,
conversations, project intelligence and settings live here.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import (
    chat,
    conversations,
    corpus,
    documents,
    intelligence,
    jobs,
    projects,
    references,
    search,
    settings,
    system,
    uploads,
)

api_router = APIRouter()
api_router.include_router(projects.router)
api_router.include_router(documents.router)
api_router.include_router(corpus.router)
api_router.include_router(uploads.router)
api_router.include_router(jobs.router)
api_router.include_router(search.router)
api_router.include_router(references.router)
api_router.include_router(chat.router)
api_router.include_router(conversations.router)
api_router.include_router(intelligence.router)
api_router.include_router(settings.router)
api_router.include_router(system.router)
