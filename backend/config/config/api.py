from ninja import NinjaAPI
from ninja.security import django_auth

from core.api import router as core_router
from extraction.api import router as extraction_router
from protocols.api import router as protocols_router

# Endpoints require a logged-in session unless they set auth=None.
api = NinjaAPI(title="Protocol to Config", version="0.1.0", auth=django_auth)

api.add_router("/", core_router, tags=["System"])
api.add_router("/protocols", protocols_router, tags=["Protocols"])
api.add_router("/protocols", extraction_router, tags=["Drafts"])
