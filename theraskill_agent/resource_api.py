"""Knowledge/index routes on the existing workbench server."""
import copy
import os
import time
import uuid
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import yaml
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from . import resources, resource_jobs
from .paths import data_root, resource_path

router = APIRouter(prefix='/api/resources')


class Operation(BaseModel):
    operation: str
    parameters: dict = Field(default_factory=dict)


class ProviderCheck(BaseModel):
    kind: str


class ProviderBlockInput(BaseModel):
    """Editable, direct provider settings accepted by the local workbench."""

    model: str = Field(min_length=1, max_length=512)
    base_url: str = Field(min_length=1, max_length=2048)
    endpoint: str | None = Field(default=None, max_length=2048)
    api_key: str | None = Field(default=None, max_length=4096)
    timeout_seconds: int | None = Field(default=None, ge=1, le=3600)
    assistant_timeout_seconds: int | None = Field(default=None, ge=1, le=3600)
    max_output_tokens: int | None = Field(default=None, ge=1, le=1_000_000)
    temperature: float | None = Field(default=None, ge=0, le=2)
    reasoning_effort: str | None = Field(default=None, max_length=64)
    thinking: dict[str, Any] | str | None = None
    ssl_verify: bool | None = None
    workers: int | None = Field(default=None, ge=1, le=32)
    batch_size: int | None = Field(default=None, ge=1, le=512)


class ProviderConfigWrite(BaseModel):
    llm: ProviderBlockInput
    embedding: ProviderBlockInput


class ProviderConfigTest(BaseModel):
    kind: Literal["llm", "embedding", "all"] = "all"
    llm: ProviderBlockInput | None = None
    embedding: ProviderBlockInput | None = None


def _provider_snapshot() -> dict[str, Any]:
    """Return effective provider settings without ever returning credentials."""
    from domains.theraskill.provider_config import load_provider_registry

    registry = load_provider_registry()
    result: dict[str, Any] = {
        "active": dict(registry.get("active") or {}),
        "files": [registry[key] for key in ("_path", "_local_path") if registry.get(key)],
    }
    for kind in ("llm", "embedding"):
        block = copy.deepcopy(dict(registry[kind]))
        configured = bool(block.get("api_key"))
        for key in list(block):
            if key.lower() in {"api_key", "token", "authorization", "password", "secret"} or key.lower().endswith("_key"):
                block.pop(key, None)
        block["api_key_configured"] = configured
        result[kind] = block
    return result


def _provider_local_path() -> Path:
    from domains.theraskill.provider_config import load_provider_registry

    registry = load_provider_registry()
    configured = Path(str(registry.get("_path", resource_path("configs/theraskill/providers.yaml"))))
    return configured.with_name("providers.local.yaml") if configured.name == "providers.yaml" else resource_path("configs/theraskill/providers.local.yaml")


def _candidate_block(kind: str, incoming: ProviderBlockInput | None) -> dict[str, Any]:
    from domains.theraskill.provider_config import load_provider_registry, resolve_embedding_config, resolve_model_config

    registry = load_provider_registry()
    current = copy.deepcopy(dict(registry[kind]))
    if incoming is not None:
        values = incoming.model_dump(exclude_none=True)
        values["model"] = values["model"].strip()
        base = values["base_url"] = values["base_url"].strip().rstrip("/")
        if not values["model"]:
            raise ValueError(f"{kind} model is required")
        old_base = str(current.get("base_url") or "").rstrip("/")
        if kind == "embedding":
            # Clearing an override opts back into the standard endpoint. The
            # merged YAML must not bring an earlier default endpoint back.
            endpoint = (values.get("endpoint") or "").strip()
            if "endpoint" not in incoming.model_fields_set and base == old_base:
                endpoint = current.get("endpoint") or ""
            if not endpoint or (base != old_base and endpoint == old_base + "/embeddings"):
                endpoint = base + "/embeddings"
            values["endpoint"] = endpoint
        else:
            values.pop("endpoint", None)
            if "reasoning_effort" in values:
                values["reasoning_effort"] = values["reasoning_effort"].strip()
        destination = values.get("endpoint") or base
        for address in (base, destination):
            parsed = urlsplit(address)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None:
                raise ValueError(f"{kind} requires an HTTP(S) service URL without login details")
            _ = parsed.port  # reject invalid ports before replacing a working file
        if not values.get("api_key"):
            previous = urlsplit(str(current.get("endpoint") or old_base) if kind == "embedding" else old_base)
            target = urlsplit(destination)
            # Keep a masked key only for the same service.
            if (target.scheme, target.netloc) == (previous.scheme, previous.netloc):
                values.pop("api_key", None)
            else:
                values["api_key"] = ""
        if kind != "llm":
            values.pop("assistant_timeout_seconds", None)
        elif "assistant_timeout_seconds" in incoming.model_fields_set and incoming.assistant_timeout_seconds is None:
            current.pop("assistant_timeout_seconds", None)
        current.update(values)
    candidate = resolve_embedding_config(current) if kind == "embedding" else resolve_model_config(current)
    if kind == "llm" and "assistant_timeout_seconds" not in current:
        candidate.pop("assistant_timeout_seconds", None)
    return candidate


def _write_provider_config(body: ProviderConfigWrite) -> Path:
    from domains.theraskill.provider_config import load_provider_registry

    llm = _candidate_block("llm", body.llm)
    embedding = _candidate_block("embedding", body.embedding)
    registry = load_provider_registry()
    payload = {
        key: copy.deepcopy(value)
        for key, value in registry.items()
        if not key.startswith("_") and key not in {"active", "llm", "embedding"}
    }
    payload.update({
        "active": {"llm": "local_llm", "embedding": "local_embedding"},
        "llm": llm,
        "embedding": embedding,
    })
    path = _provider_local_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with os.fdopen(os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as stream:
            yaml.safe_dump(payload, stream, sort_keys=False, allow_unicode=True)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    # Parse the merged configuration before reporting success. A malformed local
    # file should never be left looking like a successful save to the UI.
    load_provider_registry()
    return path


@router.get('/readiness')
def readiness():
    from .provider_smoke import check_provider
    from .resources import active_index
    from .skill_readiness import check_skill
    from .skills import SkillManager
    from domains.theraskill.runtime import simulation_root
    from .source_adapters import text_policy
    checks={}
    for kind in ['llm','embedding']:
        try:checks[kind]=check_provider(kind)
        except (ValueError,OSError) as exc:checks[kind]={'status':'error','error':str(exc)}
    selected=None
    try:
        selected=active_index()
        checks['index']={'ready':bool(selected),'id':selected[1]['index_id'] if selected else None}
    except (ValueError,OSError) as exc:checks['index']={'ready':False,'error':str(exc)}
    checks['simulation']={'ready':(simulation_root()/'scenarios/scenario_registry.jsonl').is_file()}
    from .indexing.supervision import is_profile
    from .indexing.supervision_context import enabled as strict_context
    from .indexing.supervision.rerank import configured_port
    status = dict(ready=False, release_id='supervision-unconfigured', cards=0, principles=0, tags=0)
    try:
        if selected and is_profile(selected[1]):
            from .indexing.supervision.search import open_corpus
            from .indexing.embedding import require_compatible, resolve
            directory, manifest = selected
            open_corpus(directory, manifest)
            detail = manifest['supervision']
            checks['index']['supervision'] = detail
            status.update(release_id=manifest['index_id'], format=detail['schema'],
                          model=(manifest.get('embedding') or {}).get('name'), cards=detail['skills'],
                          principles=detail['principle_count'], scenarios=detail['situation_count'],
                          tags=detail['tags'], context_check=strict_context(), reranking=bool(configured_port()))
            require_compatible(manifest.get('embedding'), resolve())
            status['ready'] = True
    except (KeyError, TypeError, ValueError, OSError, ImportError):
        status['error'] = 'Check supervision index integrity and BGE-M3 configuration'
        checks['index']['ready'] = False
    checks['support_supervision'] = status
    checks['skills']=[check_skill(s.name) for s in SkillManager().list_skills()]
    checks['text_policy']=text_policy()
    return checks


@router.post('/providers/check')
def provider_check(body:ProviderCheck):
    from .provider_smoke import check_provider
    try:return check_provider(body.kind,live=True)
    except ValueError as exc:raise HTTPException(422,str(exc)) from None


async def _upload_package(request: Request, expected_kind: str | None = None):
    path=data_root()/'imports'/(uuid.uuid4().hex+'.zip')
    path.parent.mkdir(parents=True,exist_ok=True)
    size=0
    try:
        with path.open('xb') as output:
            async for chunk in request.stream():
                size+=len(chunk)
                if size>16*1024**3:raise HTTPException(413,'Resource ZIP upload limit is 16 GiB; use the CLI for larger files')
                output.write(chunk)
        parameters = {'archive': str(path)}
        if expected_kind:
            parameters['expected_kind'] = expected_kind
        return resource_jobs.submit_job('install', parameters)
    except Exception:
        path.unlink(missing_ok=True)
        raise


@router.post('/upload-package', status_code=202)
async def upload_package(request: Request):
    """Compatibility endpoint for older knowledge clients.

    Simulation uploads must use the typed simulation endpoint so a generic
    client cannot accidentally submit the wrong resource kind.
    """
    return await _upload_package(request, 'knowledge')


@router.post('/upload-knowledge-package', status_code=202)
async def upload_knowledge_package(request: Request):
    return await _upload_package(request, 'knowledge')


@router.post('/upload-index-package', status_code=202)
async def upload_index_package(request: Request):
    return await _upload_package(request, 'index')


@router.post('/upload-simulation-package', status_code=202)
async def upload_simulation_package(request: Request):
    return await _upload_package(request, 'simulation')


@router.get('')
def list_resources():
    return {**resources.list_resources(), 'jobs': resource_jobs.list_jobs()}


@router.get('/indexes/{index_id}/facets')
def supervision_facets(index_id: str):
    """Only expose controlled selectors and counts for installed resources."""
    from collections import Counter
    from .indexing.common import read_json, safe_id, safe_path
    from .indexing.supervision import is_profile, AREAS
    from .indexing.supervision.search import open_corpus

    try:
        root = safe_path(data_root() / 'indexes', safe_id(index_id))
        manifest = read_json(root / 'manifest.json')
        if not is_profile(manifest):
            raise HTTPException(404, 'This index does not have bilingual supervision tags')
        corpus = open_corpus(root, manifest)
    except (ValueError, OSError, ImportError) as exc:
        raise HTTPException(400, 'Cannot verify this bilingual index') from exc
    topics = Counter(s['area'] for _, s in corpus.units)
    skills = Counter(card for _, s in corpus.units for card in {link['id'] for link in s['skill_links']})
    steps = Counter((link['id'], link['step'], link['move']) for _, s in corpus.units for link in s['skill_links'])
    aliases = {zh: names for _, s in corpus.units for zh, names in s['synonyms'].items()}
    return {
        'index_id': manifest['index_id'],
        'tags': [{'zh': zh, 'en': en, 'count': len(corpus.lexicon.parents[zh]), 'aliases': aliases[zh]}
                 for zh, en in sorted(corpus.lexicon.names.items(), key=lambda x: x[1])],
        'areas': [{'id': a, 'zh': AREAS[a], 'count': topics[a]} for a in sorted(topics)],
        'skills': [{'id': c['id'], 'zh': c['title'], 'count': skills[c['id']],
                    'steps': [{'step': step, 'move': move, 'count': total}
                              for (key, step, move), total in sorted(steps.items()) if key == c['id']]}
                   for c in corpus.cards if skills[c['id']]],
    }


@router.get('/providers')
def providers():
    try:
        return _provider_snapshot()
    except (ValueError, OSError) as exc:
        raise HTTPException(500, str(exc)) from None


@router.get('/providers/config')
def provider_config():
    """Alias with an explicit name for the editable model settings screen."""
    return providers()


@router.post('/providers/config')
def save_provider_config(body: ProviderConfigWrite):
    try:
        path = _write_provider_config(body)
        return {"status": "saved", "path": str(path), "config": _provider_snapshot()}
    except (ValueError, OSError, yaml.YAMLError) as exc:
        raise HTTPException(400, str(exc)) from None


@router.post('/providers/test')
def test_provider_config(body: ProviderConfigTest):
    from .provider_smoke import check_provider

    kinds = ("llm", "embedding") if body.kind == "all" else (body.kind,)
    results: dict[str, Any] = {}
    try:
        for kind in kinds:
            incoming = body.llm if kind == "llm" else body.embedding
            candidate = _candidate_block(kind, incoming)
            started = time.monotonic()
            results[kind] = check_provider(kind, live=True, config=candidate)
            results[kind]["elapsed_ms"] = round(1000 * (time.monotonic() - started))
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from None
    return {"status": "ok" if all(item.get("status") == "ok" for item in results.values()) else "error", "results": results}


@router.post('/jobs')
def submit(body: Operation):
    try:
        return resource_jobs.submit_job(body.operation, body.parameters)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from None


@router.get('/jobs/{job_id}')
def status(job_id: str):
    try:
        return resource_jobs.get_job(job_id)
    except (ValueError, OSError):
        raise HTTPException(404, 'Job not found') from None


@router.post('/jobs/{job_id}/cancel')
def cancel(job_id: str):
    try:
        return resource_jobs.cancel_job(job_id)
    except (ValueError, OSError):
        raise HTTPException(404, 'Job not found') from None


@router.post('/upload')
async def upload(request: Request):
    # Direct binary upload avoids an additional multipart dependency. Large files
    # can be supplied by local path; the browser upload is bounded at 32 MiB.
    path = data_root() / 'imports' / (uuid.uuid4().hex + '.jsonl')
    path.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    try:
        with path.open('xb') as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > 32 * 1024 * 1024:
                    raise HTTPException(413, 'Upload limit is 32 MiB; use a local path for larger knowledge files')
                out.write(chunk)
        from .indexing import plan_index
        # Do not block the event loop during JSONL validation.
        from starlette.concurrency import run_in_threadpool
        plan = await run_in_threadpool(plan_index, path)
        from .indexing.common import write_json
        write_json(path.with_suffix('.manifest.json'),{'path':str(path),'id':path.stem,
            'manifest':{'knowledge_sha256':plan['knowledge_sha256'],'counts':plan['counts']}})
        return {'knowledge': str(path), 'plan': plan}
    except ValueError as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(400, str(exc)) from None
    except Exception:
        path.unlink(missing_ok=True)
        raise
