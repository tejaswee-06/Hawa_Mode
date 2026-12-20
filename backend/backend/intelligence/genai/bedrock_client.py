"""Amazon Bedrock Runtime wrapper (Converse API). Optional by design: every failure maps to a typed error
that the orchestrator turns into the deterministic fallback. Credentials come ONLY from the standard AWS
credential chain (env vars / SSO / role) - never from this code base - and are never logged."""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from typing import Any

log = logging.getLogger("hawa.bedrock")


class BedrockError(Exception):
    code = "bedrock_error"


class BedrockNotConfigured(BedrockError):
    code = "not_configured"


class BedrockUnavailable(BedrockError):
    code = "unavailable"


class BedrockTimeout(BedrockError):
    code = "timeout"


class BedrockInvalidResponse(BedrockError):
    code = "invalid_response"


class BedrockAdvisor:
    def __init__(self, region: str, model_id: str, timeout_s: float = 8.0, max_tokens: int = 300, runtime_client: Any | None = None):
        self.region, self.model_id, self.timeout_s, self.max_tokens = region, model_id, timeout_s, max_tokens
        self._client = runtime_client

    @property
    def client(self):
        if self._client is None:
            try:
                import boto3
                from botocore.config import Config
            except ImportError as exc:  # pragma: no cover
                raise BedrockUnavailable("boto3 is not installed") from exc
            cfg = Config(region_name=self.region, connect_timeout=min(3.0, self.timeout_s), read_timeout=self.timeout_s, retries={"max_attempts": 1, "mode": "standard"})
            self._client = boto3.client("bedrock-runtime", config=cfg)
        return self._client

    def _converse(self, system: str, user: str) -> str:
        resp = self.client.converse(
            modelId=self.model_id,
            system=[{"text": system}],
            messages=[{"role": "user", "content": [{"text": user}]}],
            inferenceConfig={"maxTokens": self.max_tokens, "temperature": 0.1, "topP": 0.9},
        )
        try:
            parts = resp["output"]["message"]["content"]
            return "".join(p["text"] for p in parts if "text" in p)
        except (KeyError, TypeError) as exc:
            raise BedrockInvalidResponse("unexpected Converse response shape") from exc

    def generate(self, system: str, user: str) -> str:
        """Return raw model text. Raises a BedrockError subclass on any failure (never leaks credentials)."""
        if not self.model_id:
            raise BedrockNotConfigured("BEDROCK_MODEL_ID is empty")
        ex = ThreadPoolExecutor(max_workers=1)
        started = time.perf_counter()
        try:
            fut = ex.submit(self._converse, system, user)
            text = fut.result(timeout=self.timeout_s + 1.0)  # hard wall-clock budget on top of socket timeouts
            log.info("bedrock ok model=%s region=%s latency_ms=%.0f", self.model_id, self.region, (time.perf_counter() - started) * 1000)
            return text
        except FutureTimeout as exc:
            log.warning("bedrock wall-clock timeout after %.1fs", self.timeout_s)
            raise BedrockTimeout(f"no response within {self.timeout_s:.0f}s") from exc
        except BedrockError:
            raise
        except Exception as exc:  # map botocore errors without importing it at module import time
            raise self._map_error(exc) from exc
        finally:
            ex.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def _map_error(exc: Exception) -> BedrockError:
        name = type(exc).__name__
        if "Timeout" in name:
            return BedrockTimeout(f"{name}")
        if name == "NoCredentialsError" or name == "PartialCredentialsError":
            return BedrockUnavailable("no AWS credentials available")
        code = ""
        resp = getattr(exc, "response", None)
        if isinstance(resp, dict):
            code = resp.get("Error", {}).get("Code", "")
        if code in {"AccessDeniedException", "ResourceNotFoundException", "ValidationException", "ThrottlingException", "ModelNotReadyException", "ServiceUnavailableException", "ModelTimeoutException"}:
            if code == "ModelTimeoutException":
                return BedrockTimeout(code)
            return BedrockUnavailable(code)
        if name in {"EndpointConnectionError", "ConnectionClosedError", "ConnectTimeoutError"}:
            return BedrockUnavailable(name)
        return BedrockUnavailable(f"{name}{(': ' + code) if code else ''}")

    def check_access(self) -> dict:
        """Live probe: optionally verifies the model is listed in the region, then performs a tiny invoke."""
        out: dict[str, Any] = {"region": self.region, "model_id": self.model_id or None, "model_listed": None, "invoke_ok": False, "error": None}
        if not self.model_id:
            out["error"] = "BEDROCK_MODEL_ID is empty"
            return out
        try:
            import boto3
            ctl = boto3.client("bedrock", region_name=self.region)
            ids = {m["modelId"] for m in ctl.list_foundation_models().get("modelSummaries", [])}
            out["model_listed"] = self.model_id in ids or any(self.model_id.endswith("." + i) for i in ids)
        except Exception as exc:
            out["model_listed"] = None
            out["listing_error"] = type(exc).__name__
        try:
            text = self.generate("Reply with the single word: ok", "ping")
            out["invoke_ok"] = bool(text.strip())
        except BedrockError as exc:
            out["error"] = f"{exc.code}: {exc}"
        return out
