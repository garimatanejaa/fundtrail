"""HTTP API. Every front end goes through this, so they all show the same answers."""
import hmac
import logging
from datetime import date

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field

from fundtrail.agent.rules_agent import ask
from fundtrail.rules.application.relations import replaced_by
from fundtrail.rules.application.search import search
from fundtrail.web.tools import router

log = logging.getLogger(__name__)


class Question(BaseModel):
    # Limits keep one request from running up a large model bill.
    question: str = Field(min_length=1, max_length=500, pattern=r"\S")
    as_of: date | None = None


class Search(Question):
    k: int = Field(8, ge=1, le=20)


def create_app(store, embedder, relations, model=None, cache=None, token: str | None = None) -> FastAPI:
    app = FastAPI(title="FundTrail")
    if token:
        @app.middleware("http")
        async def only_the_app(request, call_next):
            sent = request.headers.get("x-fundtrail-token", "")
            if not hmac.compare_digest(sent.encode(), token.encode()):
                return JSONResponse(status_code=401, content={"detail": "Not the FundTrail app."})
            return await call_next(request)

    # A web page on another site cannot reach this by pointing its name at 127.0.0.1.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.state.cache = cache
    app.include_router(router)

    @app.exception_handler(RequestValidationError)
    def invalid(request, error: RequestValidationError):
        # The default reply repeats the input, which may hold a statement password.
        return JSONResponse(status_code=422, content={"detail": [
            {"loc": list(e["loc"]), "msg": e["msg"]} for e in error.errors()]})

    @app.get("/health")
    def health():
        return {"ask": model is not None}

    @app.post("/search")
    def search_rules(body: Search):
        as_of = body.as_of or date.today()
        hits = search(body.question, as_of, body.k, store, embedder)
        details = store.circulars([h.circular_number for h in hits])
        found = []
        for hit in hits:
            title, issued_on, url = details[hit.circular_number]
            found.append({
                "circular_number": hit.circular_number, "clause_no": hit.clause_no, "text": hit.text,
                "history_checked": hit.checked,
                "replaced": replaced_by(relations, hit.circular_number),
                "title": title, "issued_on": issued_on, "url": url,
            })
        return {"as_of": as_of, "hits": found}

    @app.post("/ask")
    def ask_question(body: Question):
        if model is None:
            raise HTTPException(503, "No model is set up. Add one in Settings (or in .env on the command"
                                     " line). Search works without it.")
        try:
            answer = ask(model, lambda q, d: search(q, d, 8, store, embedder), relations,
                         body.question, body.as_of or date.today(), fixed_date=body.as_of is not None)
        except Exception:
            # Provider errors can quote keys, so they go to the server log only.
            log.exception("model call failed")
            raise HTTPException(502, "The model call failed. The API's terminal shows why.") from None
        return {"answer": answer.text, "warnings": answer.warnings}

    return app
