# SPDX-License-Identifier: GPL-2.0-only
"""The two back ends of the mem0 series of ADR-0064 (phase 4, journal 0401), behind the interface
of lg_backends (apply, query, get, readable, readable_all, ready, close):

- app: mem0's `Memory` (mem0ai 2.2.1) on a Qdrant server, wrapped in Mem0Store, an object with
  the call shapes of LangGraph's BaseStore, so that lg_backends.AppBackend applies the same
  authorization function as in the LangGraph series: the identity from the process, a
  membership table per space and a reader list per memory kept by the application, checked on
  every call. Each space is one mem0 `user_id`; a search passes the space and the scenario's
  filter as mem0 `filters`, as ADR-0064 section 3 says.
- moobfs (hybrid): the vectors stay in the same Qdrant collection, written and searched through
  mem0 by each agent's own process; MoobFS holds one file per memory, <space>/<key>.json, with
  the memory's text and metadata, the metadata also as typed attributes (user.moob.v.kind,
  topic, importance, writer, mem0_id), and the permission of its space. Every call is made by
  a helper process running as the agent's uid (mem0_helper.py). Since the maintainer's
  decision of 2026-12-30 (journal 0401) Qdrant holds no text and no metadata: a point is the
  vector, the space (mem0's user_id), the key, and the path as mem0's text; the vector is
  still the text's (mem0_helper.FileText). Two read paths, both measured:
    post (default): mem0 first. mem0 searches the space; each candidate's file is read as the
          caller, kept when the read succeeds and its metadata matches the filter, up to the
          limit. The domain directory is opened first, so a space the caller may not enter is
          refused (EACCES), as QUERY2 refuses it.
    pre:  MoobFS first. QUERY2 on the space's domain with the filter gives the keys the caller
          may read; mem0 then ranks only those (a `key` in-list filter). No readable key, no
          mem0 call.
  Writes go to mem0 first and the file last, and a forget removes the file first, so that the
  file, which carries the permission, is the last to appear and the first to go.

Ranking (journal 0407, the maintainer's decision of 2026-12-31: an option, off by default):
with RANK_ENV naming a model cache made by mem0_rank_fetch.py, and a venv from
requirements-mem0-rank.txt, make_memory() uses mem0's fastembed embedder with BAAI/bge-small-
en-v1.5 (384 dimensions) instead of MockEmbeddings, mem0 loads its BM25 encoder (fastembed
Qdrant/bm25) and spaCy (lemmatization and entity boosts) itself, and FASTEMBED_CACHE_PATH and
HF_HUB_OFFLINE=1 are set, so that no model is downloaded: a missing file is an error.

No LLM is used or configured to reach one: `add(..., infer=False)` stores the text as given,
search needs embeddings only, and the embedder is mem0's own MockEmbeddings (a constant
10-dimensional vector: similarity is outside ADR-0064, as in ADR-0061 section 11). mem0's
configuration accepts neither a mock embedder nor "no LLM", so make_memory() configures the
LM Studio provider on the discard port (127.0.0.1:9, nothing listens) and then replaces the
instance's embedder with MockEmbeddings and its LLM with NoLLM, which raises if called.
"""
import os
import subprocess
import sys
import threading

import lg_backends as be
import scenario as sc

QUERY_TOP = 10000          # mem0 top_k for an unlimited search (the app filters afterwards)
FIELDS = ("kind", "topic", "importance", "writer")
COLLECTION = "mem0fw"
DIMS = 10                  # MockEmbeddings' dimension
RANK_ENV = "MEM0FW_RANK_CACHE"         # the ranking option's model cache (module docstring)
RANK_MODEL = "BAAI/bge-small-en-v1.5"
RANK_DIMS = 384


def rank_cache():
    """The ranking option's cache directory, or None (the default: MockEmbeddings)."""
    return os.environ.get(RANK_ENV) or None


def offline_env(cache):
    """The environment of an offline ranking run; set before fastembed or huggingface_hub is
    imported (huggingface_hub reads HF_HUB_OFFLINE at import)."""
    os.environ["FASTEMBED_CACHE_PATH"] = cache
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


def embedder_name():
    return (f"fastembed {RANK_MODEL} ({RANK_DIMS} dimensions), BM25 Qdrant/bm25, spaCy"
            if rank_cache() else "mem0.embeddings.mock.MockEmbeddings")


class NoLLM:
    """Set as Memory.llm: the series must never call an LLM."""

    def generate_response(self, *a, **k):
        raise RuntimeError("mem0 series (ADR-0064): an LLM call was attempted")


def make_memory(qdrant, history, api_key=None):
    """A mem0 Memory on the Qdrant server at qdrant ("host:port"), with history in the SQLite
    file history, MockEmbeddings and NoLLM (module docstring)."""
    os.environ.setdefault("MEM0_TELEMETRY", "false")
    rank = rank_cache()
    if rank:
        offline_env(rank)
    from mem0 import Memory
    from mem0.embeddings.mock import MockEmbeddings
    host, port = qdrant.rsplit(":", 1)
    vs = {"collection_name": COLLECTION, "host": host, "port": int(port),
          "embedding_model_dims": RANK_DIMS if rank else DIMS, "https": False}
    if api_key:
        vs["api_key"] = api_key
    inert = {"lmstudio_base_url": "http://127.0.0.1:9/v1"}
    emb = ({"provider": "fastembed", "config": {"model": RANK_MODEL,
                                                "embedding_dims": RANK_DIMS}}
           if rank else {"provider": "lmstudio", "config": dict(inert)})
    m = Memory.from_config({
        "vector_store": {"provider": "qdrant", "config": vs},
        "embedder": emb,
        "llm": {"provider": "lmstudio", "config": dict(inert)},
        "history_db_path": history,
    })
    if not rank:
        m.embedding_model = MockEmbeddings()
    m.llm = NoLLM()
    return m


def warm(memory):
    """Import what mem0 imports lazily, before a helper gives up root: the test users cannot
    read the checkout or the venv on the test host. A search on an empty user id walks the
    search path (spaCy's and fastembed's absent-module paths included)."""
    from mem0.utils.entity_extraction import extract_entities
    from mem0.utils.lemmatization import lemmatize_for_bm25
    lemmatize_for_bm25("warm")
    extract_entities("warm")
    memory.search("warm", filters={"user_id": "__warm__"}, top_k=1, threshold=0.0)


def query_text(flt):
    """mem0's search needs a query string; the scenario's searches are filters only."""
    return " ".join(str(flt[k]) for k in sorted(flt)) or "memory"


def metadata(key, value):
    md = {k: value[k] for k in FIELDS if k in value}
    md["key"] = key
    return md


def value_of(item):
    """A mem0 result (search, get) as the scenario's value."""
    md = dict(item.get("metadata") or {})
    md.pop("key", None)
    md.pop("role", None)
    md["text"] = item.get("memory", "")
    return md


class Mem0Store:
    """mem0's Memory with BaseStore's call shapes (put, get, search, delete) for
    lg_backends.AppBackend. namespace is (space,): the space is the mem0 user_id. The key -> mem0
    id map is the application's (mem0 makes its own ids)."""

    def __init__(self, memory):
        self.m = memory
        self.ids = {}
        self.lock = threading.Lock()

    def put(self, namespace, key, value):
        space = namespace[0]
        with self.lock:
            mid = self.ids.get((space, key))
        if mid is None:
            r = self.m.add(value.get("text") or key, user_id=space,
                           metadata=metadata(key, value), infer=False)
            with self.lock:
                self.ids[(space, key)] = r["results"][0]["id"]
        else:
            self.m.update(mid, metadata=metadata(key, value))

    def get(self, namespace, key):
        with self.lock:
            mid = self.ids.get((namespace[0], key))
        r = self.m.get(mid) if mid else None
        return None if not r else be._Item(namespace, key, value_of(r))

    def delete(self, namespace, key):
        with self.lock:
            mid = self.ids.pop((namespace[0], key), None)
        if mid:
            self.m.delete(mid)

    def search(self, namespace_prefix, *, filter=None, limit=10, offset=0):
        space = namespace_prefix[0]
        flt = dict(filter or {})
        r = self.m.search(query_text(flt), filters=dict(flt, user_id=space),
                          top_k=min(limit + offset, QUERY_TOP), threshold=0.0)
        return [be._Item((space,), x["metadata"]["key"], value_of(x))
                for x in r["results"]][offset:]


class HybridBackend(be.MoobBackend):
    """The hybrid MoobFS back end: lg_backends.MoobBackend's protocol, with mem0_helper.py as
    the helper (one per uid and role). mode is "pre" or "post" (module docstring)."""

    name = "moobfs"

    def __init__(self, root, lower, series, mode, qdrant, histdir, uids=None):
        self.series = series
        here = os.path.dirname(os.path.abspath(__file__))
        self.helpers = {u: subprocess.Popen(
            [sys.executable, os.path.join(here, "mem0_helper.py"), str(u), root, lower, series,
             mode, qdrant, histdir],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            for u in (sc.UIDS + [0] if uids is None else uids)}
