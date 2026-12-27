"""What the Mac app runs: set up once, then serve on a free port.

Stdout carries one JSON object per line for the app to read; everything else goes to stderr.
"""
import errno
import json
import os
import socket
import sys
import threading
import traceback
from collections.abc import Callable
from contextlib import redirect_stdout
from pathlib import Path

from fundtrail.rules.application.ingest import fingerprint, ingest_circular
from fundtrail.rules.application.relations import apply_relations, load_relations

Emit = Callable[[dict], None]


def setup(store, embedder, corpus: Callable, relations: Path, emit: Emit) -> None:
    """Everything needed before the first question. Finished work is not repeated."""
    def step(name: str, done: int, total: int) -> None:
        emit({"event": "step", "name": name, "done": done, "total": total})

    step("model", 0, 1)
    embedder.embed_query("warm up")  # downloads the model the first time
    step("circulars", 0, 1)
    circulars = corpus()
    store.create_schema()
    for position, (circular, text) in enumerate(circulars, start=1):
        # A circular is saved whole or not at all; a newer app may split it differently.
        if store.fingerprint(circular.number) != fingerprint(text):
            ingest_circular(circular, text, store, embedder)
        step("index", position, len(circulars))
    apply_relations(store, *load_relations(relations))


def _readable(error: Exception) -> str:
    if isinstance(error, OSError):
        if error.errno == errno.ENOSPC:
            return "The disk is full. Free some space and try again."
        return "Setup could not download what it needs. Check the internet connection and try again."
    return f"Setup failed: {error}"


def _exit_when_closed(stream) -> None:
    """The app holds our stdin open; it closes when the app quits or crashes."""
    def wait() -> None:
        while stream.read(1024):
            pass
        os._exit(0)

    threading.Thread(target=wait, daemon=True).start()


def run(store, embedder, corpus: Callable, relations: Path, env: dict[str, str], cache=None,
        stdin=sys.stdin, out=None) -> int:
    out = out or sys.stdout

    def emit(event: dict) -> None:
        print(json.dumps(event), file=out, flush=True)

    if stdin is not None:
        _exit_when_closed(getattr(stdin, "buffer", stdin))
    with redirect_stdout(sys.stderr):
        try:
            setup(store, embedder, corpus, relations, emit)
        except Exception as error:
            traceback.print_exc()
            emit({"event": "error", "message": _readable(error)})
            return 1
        _serve(store, embedder, load_relations(relations)[0], env, cache, emit)
    return 0


def _serve(store, embedder, relations, env: dict[str, str], cache, emit: Emit) -> None:
    import uvicorn

    from fundtrail.agent.llm import chat_model
    from fundtrail.web.api import create_app

    try:
        model = chat_model(env)
    except SystemExit as reason:
        model = None
        print(f"Ask is off, search works: {reason}", file=sys.stderr)
    app = create_app(store, embedder, relations, model, cache, token=env.get("FUNDTRAIL_TOKEN"))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))  # a free port, told to the app over our own output
    listener.listen()
    emit({"event": "ready", "port": listener.getsockname()[1]})
    uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[listener])
