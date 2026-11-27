"""OpenAI-compatible proxy in front of vLLM with response caching and auditing.

Run `python main.py verify-audit` to check the audit log hash chain.
"""

import asyncio
import base64
import hashlib
import json
import logging
import os
import secrets
import sqlite3
import sys
import threading
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

load_dotenv()

VLLM_BASE_URL = os.getenv("VLLM_BASE_URL", "http://127.0.0.1:8000")
API_KEY = os.getenv("API_KEY", "")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nomic-ai/nomic-embed-text-v1.5")
EMBEDDING_REVISION = os.getenv(
    "EMBEDDING_REVISION", "e9b6763023c676ca8431644204f50c2b100d9aab"
)
# Nomic models expect a task prefix; this one suits text-to-text similarity.
EMBEDDING_PREFIX = os.getenv("EMBEDDING_PREFIX", "clustering: ")
# Bounds memory and latency; the model itself accepts 8192.
EMBEDDING_MAX_TOKENS = int(os.getenv("EMBEDDING_MAX_TOKENS", "2048"))
SIMILARITY_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "0.95"))
SEMANTIC_CACHE = os.getenv("SEMANTIC_CACHE_ENABLED", "false").lower() == "true"
DATA_DIR = os.getenv("PROXY_DATA_DIR", "/app/data")
UPSTREAM_TIMEOUT = float(os.getenv("UPSTREAM_TIMEOUT_S", "600"))
MAX_BODY_BYTES = int(os.getenv("MAX_BODY_BYTES", str(1024 * 1024)))

logger = logging.getLogger("uvicorn.error")


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class AuditLog:
    """Append-only, hash-chained audit records in SQLite.

    Triggers block updates and deletes, and the chain exposes edits made by
    bypassing them. Someone with write access to the file can still rewrite the
    whole chain, so copy the latest hash off the host to detect that.
    """

    FIELDS = (
        "id",
        "created_at",
        "model",
        "request",
        "response",
        "status",
        "cache",
    )

    def __init__(self, path: str):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(
            """
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS audit_records (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                id TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                model TEXT NOT NULL,
                request TEXT NOT NULL,
                response TEXT NOT NULL,
                status INTEGER NOT NULL,
                cache TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                hash TEXT NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS audit_no_update
                BEFORE UPDATE ON audit_records
                BEGIN SELECT RAISE(ABORT, 'audit records are immutable'); END;
            CREATE TRIGGER IF NOT EXISTS audit_no_delete
                BEFORE DELETE ON audit_records
                BEGIN SELECT RAISE(ABORT, 'audit records are immutable'); END;
            """
        )

    def append(self, **record: Any) -> None:
        record["id"] = str(uuid.uuid4())
        record["created_at"] = datetime.now(UTC).isoformat()
        values = [record[name] for name in self.FIELDS]
        columns = ",".join([*self.FIELDS, "previous_hash", "hash"])
        marks = ",".join("?" * (len(self.FIELDS) + 2))
        with self.lock, self.db:
            row = self.db.execute(
                "SELECT hash FROM audit_records ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            previous = row[0] if row else ""
            self.db.execute(
                f"INSERT INTO audit_records ({columns}) VALUES ({marks})",
                [*values, previous, digest(canonical([previous, *values]))],
            )

    def page(self, limit: int, before: int | None) -> tuple[list[dict], int | None]:
        with self.lock:
            cursor = self.db.execute(
                f"SELECT seq,{','.join(self.FIELDS)},hash FROM audit_records "
                "WHERE (? IS NULL OR seq < ?) ORDER BY seq DESC LIMIT ?",
                (before, before, limit + 1),
            )
            names = [column[0] for column in cursor.description]
            rows = [dict(zip(names, row)) for row in cursor.fetchall()]
        next_before = rows[limit - 1]["seq"] if len(rows) > limit else None
        return rows[:limit], next_before

    def verify(self) -> tuple[bool, int, str]:
        previous, count = "", 0
        query = (
            f"SELECT {','.join(self.FIELDS)},previous_hash,hash "
            "FROM audit_records ORDER BY seq"
        )
        for *values, stored_previous, stored_hash in self.db.execute(query):
            expected = digest(canonical([previous, *values]))
            if stored_previous != previous or stored_hash != expected:
                return False, count, previous
            previous, count = stored_hash, count + 1
        return True, count, previous


class ResponseCache:
    """Exact and semantic cache for non-streamed chat completions.

    A semantic match is only considered between requests that are identical
    apart from the text of the final user message.
    """

    def __init__(self, path: str):
        import chromadb
        from chromadb.config import Settings
        from sentence_transformers import SentenceTransformer

        self.embedder = SentenceTransformer(
            EMBEDDING_MODEL, revision=EMBEDDING_REVISION, device="cpu"
        )
        self.embedder.max_seq_length = min(
            EMBEDDING_MAX_TOKENS, self.embedder.max_seq_length
        )
        client = chromadb.PersistentClient(
            path=path, settings=Settings(anonymized_telemetry=False)
        )
        # Vectors from different models cannot share a collection.
        version = digest(
            canonical([EMBEDDING_MODEL, EMBEDDING_REVISION, EMBEDDING_PREFIX])
        )
        self.collection = client.get_or_create_collection(
            name=f"responses-{version[:12]}", metadata={"hnsw:space": "cosine"}
        )
        self.lock = threading.Lock()

    def _semantic_parts(self, body: dict) -> tuple[str, str] | None:
        last = body["messages"][-1]
        text = last.get("content")
        if last.get("role") != "user" or not isinstance(text, str) or not text:
            return None
        # Longer text is truncated by the embedder, so distinct prompts that
        # share a prefix would look identical.
        tokens = self.embedder.tokenizer.encode(EMBEDDING_PREFIX + text)
        if len(tokens) > self.embedder.max_seq_length:
            return None
        rest = {**last, "content": None}
        scope = {**body, "messages": [*body["messages"][:-1], rest]}
        return digest(canonical(scope)), text

    def _embed(self, text: str) -> list[float]:
        return self.embedder.encode(
            EMBEDDING_PREFIX + text, normalize_embeddings=True
        ).tolist()

    def get(self, body: dict) -> tuple[str, str] | None:
        with self.lock:
            exact = self.collection.get(
                ids=[digest(canonical(body))], include=["metadatas"]
            )
            if exact["ids"]:
                return "exact", exact["metadatas"][0]["response"]
            parts = self._semantic_parts(body) if SEMANTIC_CACHE else None
            if parts is None:
                return None
            scope, text = parts
            near = self.collection.query(
                query_embeddings=[self._embed(text)],
                n_results=1,
                where={"scope": scope},
                include=["metadatas", "distances"],
            )
        if near["ids"][0] and near["distances"][0][0] <= 1 - SIMILARITY_THRESHOLD:
            return "semantic", near["metadatas"][0][0]["response"]
        return None

    def put(self, body: dict, response: str) -> None:
        key = digest(canonical(body))
        with self.lock:
            # Requests unfit for semantic matching get a scope nothing else has.
            scope, text = self._semantic_parts(body) or (key, key)
            self.collection.upsert(
                ids=[key],
                embeddings=[self._embed(text)],
                metadatas=[{"scope": scope, "response": response}],
            )


class Problem(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        headers: dict | None = None,
        errors: list | None = None,
    ):
        super().__init__(code)
        self.status, self.code, self.detail = status, code, detail
        self.headers, self.errors = headers, errors


def problem_response(request: Request, problem: Problem) -> JSONResponse:
    content = {
        "type": "about:blank",
        "title": problem.code.replace("_", " ").capitalize(),
        "status": problem.status,
        "detail": problem.detail,
        "code": problem.code,
        "request_id": getattr(request.state, "request_id", None),
    }
    if problem.errors:
        content["errors"] = problem.errors
    return JSONResponse(
        content,
        status_code=problem.status,
        headers=problem.headers,
        media_type="application/problem+json",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not API_KEY:
        raise RuntimeError("API_KEY must be set")
    os.makedirs(DATA_DIR, exist_ok=True)
    app.state.audit = AuditLog(os.path.join(DATA_DIR, "audit.db"))
    app.state.cache = ResponseCache(os.path.join(DATA_DIR, "chroma"))
    async with httpx.AsyncClient(
        base_url=VLLM_BASE_URL,
        timeout=httpx.Timeout(UPSTREAM_TIMEOUT, connect=5.0),
        headers={"Authorization": f"Bearer {API_KEY}"},
    ) as client:
        app.state.vllm = client
        yield


app = FastAPI(title="vLLM cache and audit proxy", lifespan=lifespan)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request.state.request_id = str(uuid.uuid4())
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("request %s failed", request.state.request_id)
        response = problem_response(
            request, Problem(500, "internal_error", "An unexpected error occurred.")
        )
    response.headers["X-Request-ID"] = request.state.request_id
    return response


@app.exception_handler(Problem)
async def handle_problem(request: Request, problem: Problem):
    return problem_response(request, problem)


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(request: Request, error: StarletteHTTPException):
    code = {404: "not_found", 405: "method_not_allowed"}.get(
        error.status_code, "request_failed"
    )
    return problem_response(
        request, Problem(error.status_code, code, str(error.detail), error.headers)
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, error: RequestValidationError):
    errors = [
        {"field": ".".join(str(p) for p in item["loc"][1:]), "code": item["type"]}
        for item in error.errors()
    ]
    return problem_response(
        request,
        Problem(422, "validation_failed", "Invalid request.", errors=errors),
    )


def authenticate(request: Request) -> None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    candidates = [token] if scheme.lower() == "bearer" else []
    candidates.append(request.headers.get("x-api-key", ""))
    expected = API_KEY.encode()
    if not any(secrets.compare_digest(c.encode(), expected) for c in candidates):
        raise Problem(
            401,
            "unauthorized",
            "A valid API key is required.",
            {"WWW-Authenticate": "Bearer"},
        )


async def read_chat_request(request: Request) -> dict:
    media_type = request.headers.get("content-type", "").split(";")[0].strip()
    if media_type != "application/json":
        raise Problem(415, "unsupported_media_type", "Send application/json.")
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY_BYTES:
            raise Problem(413, "body_too_large", "The request body is too large.")
    try:
        body = json.loads(raw)
    except ValueError:
        raise Problem(400, "malformed_json", "The body is not valid JSON.") from None
    if not isinstance(body, dict):
        raise Problem(422, "validation_failed", "The body must be a JSON object.")
    messages = body.get("messages")
    invalid = []
    if not isinstance(body.get("model"), str):
        invalid.append({"field": "model", "code": "required"})
    if not (
        isinstance(messages, list)
        and messages
        and all(isinstance(m, dict) for m in messages)
    ):
        invalid.append({"field": "messages", "code": "required"})
    if invalid:
        raise Problem(422, "validation_failed", "Invalid request.", errors=invalid)
    return body


def upstream_problem(request: Request, error: Exception) -> Problem:
    logger.error("request %s upstream: %r", request.state.request_id, error)
    if isinstance(error, httpx.ConnectError):
        return Problem(
            503,
            "model_unavailable",
            "The model server is not ready.",
            {"Retry-After": "30"},
        )
    if isinstance(error, httpx.TimeoutException):
        return Problem(504, "upstream_timeout", "The model server timed out.")
    return Problem(502, "upstream_error", "The model server failed.")


def rejected(request: Request, response: httpx.Response) -> Problem:
    logger.warning(
        "request %s upstream %s: %s",
        request.state.request_id,
        response.status_code,
        response.text[:2000],
    )
    if 400 <= response.status_code < 500:
        return Problem(
            response.status_code,
            "model_rejected_request",
            "The model server rejected the request. Check the model name, "
            "parameters and context length.",
        )
    return Problem(502, "upstream_error", "The model server failed.")


@app.post("/v1/chat/completions", dependencies=[Depends(authenticate)])
async def chat_completions(request: Request):
    body = await read_chat_request(request)
    audit: AuditLog = request.app.state.audit
    cache: ResponseCache = request.app.state.cache
    vllm: httpx.AsyncClient = request.app.state.vllm

    async def record(status: int, response: str, source: str) -> None:
        await asyncio.to_thread(
            audit.append,
            model=body["model"],
            request=canonical(body),
            response=response,
            status=status,
            cache=source,
        )

    streaming = bool(body.get("stream"))
    use_cache = not streaming and "no-cache" not in request.headers.get(
        "cache-control", ""
    )
    if use_cache:
        try:
            hit = await asyncio.to_thread(cache.get, body)
        except Exception:
            logger.exception("request %s cache read", request.state.request_id)
            hit = None
        if hit:
            source, cached = hit
            await record(200, cached, source)
            return JSONResponse(json.loads(cached), headers={"X-Cache": source})

    try:
        upstream = await vllm.send(
            vllm.build_request("POST", "/v1/chat/completions", json=body),
            stream=streaming,
        )
    except httpx.HTTPError as error:
        problem = upstream_problem(request, error)
        await record(problem.status, problem.code, "miss")
        raise problem from None

    if upstream.status_code != 200:
        await upstream.aread()
        await upstream.aclose()
        problem = rejected(request, upstream)
        await record(problem.status, upstream.text, "miss")
        raise problem

    if streaming:

        async def relay():
            received = bytearray()
            status = 499  # client went away
            try:
                async for chunk in upstream.aiter_bytes():
                    received.extend(chunk)
                    yield chunk
                status = 200
            except httpx.HTTPError as error:
                status = upstream_problem(request, error).status
                raise
            finally:
                # Synchronous so a client disconnect cannot cancel the write.
                audit.append(
                    model=body["model"],
                    request=canonical(body),
                    response=received.decode(errors="replace"),
                    status=status,
                    cache="stream",
                )
                await upstream.aclose()

        return StreamingResponse(relay(), media_type="text/event-stream")

    payload = upstream.json()
    text = canonical(payload)
    await record(200, text, "miss")
    complete = all(c.get("finish_reason") == "stop" for c in payload["choices"])
    if use_cache and complete:
        try:
            await asyncio.to_thread(cache.put, body, text)
        except Exception:
            logger.exception("request %s cache write", request.state.request_id)
    return JSONResponse(payload, headers={"X-Cache": "miss"})


@app.get("/v1/models", dependencies=[Depends(authenticate)])
async def list_models(request: Request):
    try:
        upstream = await request.app.state.vllm.get("/v1/models")
    except httpx.HTTPError as error:
        raise upstream_problem(request, error) from None
    if upstream.status_code != 200:
        raise rejected(request, upstream)
    return upstream.json()


@app.get("/v1/audit-records", dependencies=[Depends(authenticate)])
async def list_audit_records(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = None,
):
    before = None
    if cursor:
        try:
            before = int(base64.urlsafe_b64decode(cursor.encode()))
        except ValueError:
            raise Problem(400, "invalid_cursor", "The cursor is not valid.") from None
    items, next_before = await asyncio.to_thread(
        request.app.state.audit.page, limit, before
    )
    for item in items:
        del item["seq"]
    next_cursor = (
        base64.urlsafe_b64encode(str(next_before).encode()).decode()
        if next_before
        else None
    )
    return {"items": items, "next_cursor": next_cursor}


@app.get("/health")
async def health(request: Request):
    try:
        upstream = await request.app.state.vllm.get("/health", timeout=5.0)
        upstream.raise_for_status()
    except httpx.HTTPError as error:
        raise upstream_problem(request, error) from None
    return {"status": "ok"}


if __name__ == "__main__":
    if sys.argv[1:] != ["verify-audit"]:
        sys.exit("usage: python main.py verify-audit")
    ok, count, head = AuditLog(os.path.join(DATA_DIR, "audit.db")).verify()
    print(f"{'OK' if ok else 'BROKEN'}: {count} valid records, head {head}")
    sys.exit(0 if ok else 1)
