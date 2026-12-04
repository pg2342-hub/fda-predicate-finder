"""Claude calls, recorded for replay.

Rank and table calls share one cached system prompt and go out as Message Batches (half price).
ClaudeLLM records every call to runs/claude/calls.json; ReplayLLM serves the recordings so CI and the
demo rebuild with no API key and no spend.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from .agent import SYSTEM

MODEL = os.environ.get("PF_MODEL", "claude-opus-5-5")
PRICE_IN, PRICE_OUT, PRICE_CACHE_READ, PRICE_CACHE_WRITE = 4.0 / 1e6, 20.0 / 1e6, 0.4 / 1e6, 5.0 / 1e6
RUNS = Path(__file__).resolve().parents[1] / "runs" / "claude"


def key(kind: str, payload: str) -> str:
    return hashlib.sha256(f"{kind}\n{payload}".encode()).hexdigest()[:16]


def _cost(u, batch: bool) -> float:
    c = (u.input_tokens * PRICE_IN + u.output_tokens * PRICE_OUT
         + (u.cache_read_input_tokens or 0) * PRICE_CACHE_READ
         + (u.cache_creation_input_tokens or 0) * PRICE_CACHE_WRITE)
    return c * (0.5 if batch else 1.0)


class ClaudeLLM:
    def __init__(self):
        import anthropic

        self.client = anthropic.Anthropic()
        self.system = [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}]
        self.calls: dict = {}

    def _params(self, schema: dict, payload: str) -> dict:
        return dict(model=MODEL, max_tokens=16000, system=self.system,
                    output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                    messages=[{"role": "user", "content": payload}])

    def _record(self, k, kind, payload, msg, batch, t0):
        if msg.stop_reason == "refusal":
            out = {"error": "refusal"}
        elif msg.stop_reason == "max_tokens":
            out = {"error": "max_tokens"}
        else:
            out = json.loads(next(b.text for b in msg.content if b.type == "text"))
        u = msg.usage
        self.calls[k] = {"kind": kind, "input": payload, "out": out, "model": msg.model, "batch": batch,
                         "latency_s": round(time.time() - t0, 1),
                         "usage": {"in": u.input_tokens, "out": u.output_tokens,
                                   "cache_read": u.cache_read_input_tokens or 0,
                                   "cache_write": u.cache_creation_input_tokens or 0},
                         "cost_usd": round(_cost(u, batch), 5)}
        return out

    def call(self, kind: str, schema: dict, payload: str) -> dict:
        k = key(kind, payload)
        if k in self.calls:
            return self.calls[k]["out"]
        t0 = time.time()
        p = self._params(schema, payload)
        msg = self.client.beta.messages.create(**p, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        return self._record(k, kind, payload, msg, False, t0)

    def batch(self, kind: str, schema: dict, payloads: dict[str, str]) -> dict[str, dict]:
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request

        todo = {cid: p for cid, p in payloads.items() if key(kind, p) not in self.calls}
        if todo:
            t0 = time.time()
            b = self.client.messages.batches.create(requests=[
                Request(custom_id=cid, params=MessageCreateParamsNonStreaming(**self._params(schema, p)))
                for cid, p in todo.items()])
            while (b := self.client.messages.batches.retrieve(b.id)).processing_status != "ended":
                time.sleep(20)
            for r in self.client.messages.batches.results(b.id):
                p = todo[r.custom_id]
                if r.result.type == "succeeded":
                    self._record(key(kind, p), kind, p, r.result.message, True, t0)
                else:
                    self.calls[key(kind, p)] = {"kind": kind, "input": p, "out": {"error": r.result.type},
                                                "batch": True, "cost_usd": 0.0, "usage": {}}
        return {cid: self.calls[key(kind, p)]["out"] for cid, p in payloads.items()}

    def save(self, path: Path = RUNS / "calls.json") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.calls, indent=1, ensure_ascii=False))


class ReplayLLM:
    def __init__(self, path: Path = RUNS / "calls.json"):
        self.calls = json.loads(path.read_text())

    def call(self, kind: str, schema: dict, payload: str) -> dict:
        k = key(kind, payload)
        if k not in self.calls:
            raise KeyError(f"no recorded {kind} call for this input; rerun scripts/record.py")
        return self.calls[k]["out"]

    def batch(self, kind: str, schema: dict, payloads: dict[str, str]) -> dict[str, dict]:
        return {cid: self.call(kind, schema, p) for cid, p in payloads.items()}
