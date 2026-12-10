"""Contrat du second moteur (AD-19, story 3.1) : empreintes des campagnes Ollama inchangées,
configuration llama.cpp, manifeste, schéma ``qb.generation/1`` élargi, erreurs ``Backend*`` et
fabrique ``make_backend``."""

from __future__ import annotations

import copy
import textwrap
from pathlib import Path

import pytest

from slm_quality_bench.common import backend as contract
from slm_quality_bench.common.canonical import sha256_hex
from slm_quality_bench.common.config import (
    ConfigError,
    llamacpp_version,
    load_campaign,
    resolve_generation,
)
from slm_quality_bench.common.manifest import (
    HARNESS_DIRS,
    ManifestMismatchError,
    build_manifest,
    ensure_manifest,
)
from slm_quality_bench.common.schemas import SchemaValidationError, validate
from slm_quality_bench.generation.backend import make_backend
from slm_quality_bench.llamacpp.client import LlamaServerBackend
from slm_quality_bench.ollama import client as ollama

from .factories import generation_record, manifest

CAMPAIGNS = Path(__file__).resolve().parents[1] / "slm_quality_bench" / "campaigns"
INFORMATIVE = {
    "python": "3.14.0",
    "packages": {},
    "code_commit": None,
    "nvidia_driver": None,
    "ollama_env": {},
    "checklist": {},
    "prices": None,
}
SET_V3 = {
    "id": "set-v3",
    "hash": "8081ad7474a1428882631fe98234c85ef8f1a100718efc033960a0d4b8e22e1d",
    "n": {"think_off": 800, "think_on": 800},
}
_TRACKS = ["think_off", "think_on"]
_CAPS = ["completion", "thinking", "tools"]

# Relevés le 2026-12-09, avant toute modification du code d'AD-19, dans les manifestes
# existants de data/quality_bench/campaigns/<c>/manifest.json (blocking hors harness_hash).
PINNED = {
    "minicpm5-20261205": {
        "generation_hash": "3e909455c152379f46d016ab0cac020422a1b1fc3d8db925519e25cde1902591",
        "blocking_without_harness": (
            "819de8a6201c21792bc52db42cb86633679786dec09a77b5ea75e9fc6aaba545"
        ),
        "ollama_version": "0.40.21",
        "models_resolved": [
            {
                "capabilities": _CAPS,
                "context_length": 524288,
                "digest": "fb621428938ee74420d0e0e873c528cad1ee4d70e1fa69a50474a009d5bc1ee3",
                "family": "minicpm",
                "num_ctx_max": 32768,
                "tag": "hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M",
                "think_off": False,
                "think_on": True,
                "tracks": _TRACKS,
            }
        ],
    },
    "qwen4-ud-20261208": {
        "generation_hash": "5e8c082a7152d19692c253406b8bbd25c8b2c2be836a4783010c29207d9a4bc8",
        "blocking_without_harness": (
            "dec14312e8a8e7ba6f7ea8d57865c084ee41434018c8c054cc433f26f16546ba"
        ),
        "ollama_version": "0.40.21",
        "models_resolved": [
            {
                "capabilities": _CAPS,
                "context_length": 1048576,
                "digest": "140f9f83fdd1f6787f73e293b2d9e68ab43550f75f2884c47cb68b3c3b4dc1cc",
                "family": "qwen",
                "num_ctx_max": 32768,
                "tag": "qwen4-ud:35b-a3b-iq2_xxs",
                "think_off": False,
                "think_on": True,
                "tracks": _TRACKS,
            },
            {
                "capabilities": _CAPS,
                "context_length": 1048576,
                "digest": "3ab96f1b3ec1dbbe28332b525731f3b456516aa13823a1bbabbe3b4cf48bf1c9",
                "family": "qwen",
                "num_ctx_max": 32768,
                "tag": "qwen4-ud:35b-a3b-iq1_s",
                "think_off": False,
                "think_on": True,
                "tracks": _TRACKS,
            },
        ],
    },
}
BLOCKING_KEYS = {
    "set",
    "generation",
    "models_resolved",
    "ollama_version",
    "machine",
    "harness_hash",
    "judge",
    "generation_manifest",
}


# --- Empreintes des campagnes Ollama existantes ---------------------------------------------


@pytest.mark.parametrize("campaign", sorted(PINNED))
def test_existing_ollama_campaign_keeps_generation_hash_and_blocking(campaign):
    pinned = PINNED[campaign]
    config = load_campaign(CAMPAIGNS / f"{campaign}.yaml")
    assert config.generation_hash == pinned["generation_hash"]
    assert "backend" not in config.generation and "llamacpp" not in config.generation
    assert all("gguf" not in model for model in config.generation["models"])
    built = build_manifest(
        phase="generation",
        campaign=campaign,
        set_info=SET_V3,
        generation={"hash": config.generation_hash, "resolved": config.generation},
        models_resolved=pinned["models_resolved"],
        ollama_version=pinned["ollama_version"],
        machine="tour-rtx3050",
        informative=INFORMATIVE,
    )
    blocking = dict(built["blocking"])
    assert set(blocking) == BLOCKING_KEYS  # aucune clé ajoutée sous Ollama
    del blocking["harness_hash"]
    assert sha256_hex(blocking) == pinned["blocking_without_harness"]


def test_harness_covers_llamacpp():
    assert HARNESS_DIRS == ("common", "ollama", "llamacpp", "generation", "envs")


# --- Configuration llama.cpp -----------------------------------------------------------------

GGUF = "C:/data/quality_bench/gguf/olala-q4_k_m.gguf"
SHA = "ab" * 32
LLAMACPP = {
    "binary": "C:/tools/llama-b13097/llama-server.exe",
    "fork": "ovh",
    "build": "b13097",
    "ngl": 99,
    "sampling": {
        "top_k": 40,
        "top_p": 0.9,
        "min_p": 0,
        "repeat_penalty": 1,
        "repeat_last_n": 64,
    },
}


def _model(**overrides):
    model = {
        "tag": "llamacpp/olala:q4_k_m",
        "family": "olala",
        "tracks": ["think_off", "think_on"],
        "think_off": False,
        "think_on": True,
        "num_ctx_max": 16384,
        "gguf": GGUF,
        "gguf_sha256": SHA,
    }
    model.update(overrides)
    return {key: value for key, value in model.items() if value is not _DROP}


_DROP = object()


def _llamacpp_generation(model=None, **llamacpp):
    block = copy.deepcopy(LLAMACPP)
    block.update(llamacpp)
    block = {key: value for key, value in block.items() if value is not _DROP}
    return {"backend": "llamacpp", "llamacpp": block, "models": [model or _model()]}


def test_llamacpp_generation_resolves_with_explicit_keys():
    generation = resolve_generation(_llamacpp_generation())
    assert generation["backend"] == "llamacpp"
    assert generation["llamacpp"] == {
        "binary": "C:/tools/llama-b13097/llama-server.exe",
        "fork": "ovh",
        "build": "b13097",
        "ngl": 99,
        "extra_args": [],
        "wait_s": 600,
        "sampling": {
            "top_k": 40,
            "top_p": 0.9,
            "min_p": 0.0,
            "repeat_penalty": 1.0,
            "repeat_last_n": 64,
        },
    }
    assert isinstance(generation["llamacpp"]["sampling"]["repeat_penalty"], float)
    assert generation["models"][0]["gguf"] == GGUF
    assert generation["models"][0]["gguf_sha256"] == SHA
    assert llamacpp_version(generation) == "ovh-b13097"


def test_llamacpp_version_is_none_under_ollama():
    generation = resolve_generation({"models": [_ollama_model()]})
    assert llamacpp_version(generation) is None


def _ollama_model(**extra):
    return {
        "tag": "qwen3.5:4b",
        "family": "qwen",
        "tracks": ["think_off"],
        "think_off": False,
        "num_ctx_max": 8192,
        **extra,
    }


@pytest.mark.parametrize(
    "raw, field",
    [
        ({"backend": "llamacpp", "models": [_model()]}, "generation.llamacpp : obligatoire"),
        (_llamacpp_generation(sampling=_DROP), "generation.llamacpp.sampling : obligatoire"),
        (_llamacpp_generation(fork=_DROP), "generation.llamacpp.fork : obligatoire"),
        (
            _llamacpp_generation(_model(gguf=_DROP)),
            "generation.models[0].gguf : obligatoire",
        ),
        (
            _llamacpp_generation(_model(gguf_sha256=_DROP)),
            "generation.models[0].gguf_sha256 : obligatoire",
        ),
        (
            _llamacpp_generation(_model(gguf_sha256="AB" * 32)),
            "generation.models[0].gguf_sha256",
        ),
        (_llamacpp_generation(_model(gguf="olala.gguf")), "generation.models[0].gguf"),
        (
            _llamacpp_generation(_model(think_on="high")),
            "generation.models[0].think_on : booléen ou null attendu sous llama.cpp",
        ),
        (_llamacpp_generation(_model(tag="olala:q4_k_m")), "generation.models[0].tag"),
        (
            {"models": [_ollama_model(gguf=GGUF)]},
            "generation.models[0].gguf : permis seulement avec generation.backend: llamacpp",
        ),
        (
            {"models": [_ollama_model(gguf_sha256=SHA)]},
            "generation.models[0].gguf_sha256 : permis seulement",
        ),
        (
            {"llamacpp": LLAMACPP, "models": [_ollama_model()]},
            "generation.llamacpp : permis seulement avec generation.backend: llamacpp",
        ),
        ({"backend": "vllm", "models": [_ollama_model()]}, "generation.backend"),
    ],
)
def test_invalid_backend_configuration_names_the_field(raw, field):
    with pytest.raises(ConfigError) as caught:
        resolve_generation(raw)
    assert field in str(caught.value)


def test_missing_sampling_key_is_named():
    sampling = {k: v for k, v in LLAMACPP["sampling"].items() if k != "min_p"}
    with pytest.raises(ConfigError, match=r"generation\.llamacpp\.sampling\.min_p : obligatoire"):
        resolve_generation(_llamacpp_generation(sampling=sampling))


def test_ollama_string_think_is_still_allowed():
    generation = resolve_generation({"models": [_ollama_model(think_off="low")]})
    assert generation["models"][0]["think_off"] == "low"


def test_llamacpp_campaign_file_loads(tmp_path):
    path = tmp_path / "olala-20261210.yaml"
    path.write_text(
        textwrap.dedent(f"""\
            set: set-v3
            generation:
              backend: llamacpp
              llamacpp:
                binary: {LLAMACPP["binary"]}
                fork: ovh
                build: b13097
                ngl: 99
                sampling: {{top_k: 40, top_p: 0.9, min_p: 0.0, repeat_penalty: 1.0,
                            repeat_last_n: 64}}
              models:
                - {{tag: "llamacpp/olala:q4_k_m", family: olala, tracks: [think_off],
                    think_off: false, num_ctx_max: 16384, gguf: "{GGUF}", gguf_sha256: {SHA}}}
            """),
        encoding="utf-8",
    )
    config = load_campaign(path)
    assert config.generation["backend"] == "llamacpp"
    assert config.generation_hash == sha256_hex(config.generation)


# --- Manifeste ---------------------------------------------------------------------------------


def _llamacpp_manifest(version="ovh-b13097"):
    return build_manifest(
        phase="generation",
        campaign="olala-20261210",
        set_info=SET_V3,
        generation={"hash": "c" * 64, "resolved": {}},
        models_resolved=[],
        ollama_version=None,
        machine="tour-rtx3050",
        informative=INFORMATIVE,
        backend="llamacpp",
        backend_version=version,
    )


def test_llamacpp_manifest_carries_backend_keys():
    blocking = _llamacpp_manifest()["blocking"]
    assert blocking["backend"] == "llamacpp"
    assert blocking["backend_version"] == "ovh-b13097"
    assert blocking["ollama_version"] is None


def test_resume_with_other_backend_version_is_refused_on_that_path(tmp_path):
    path = tmp_path / "manifest.json"
    ensure_manifest(path, _llamacpp_manifest())
    with pytest.raises(ManifestMismatchError) as caught:
        ensure_manifest(path, _llamacpp_manifest("ovh-b13098"))
    assert caught.value.path == "blocking.backend_version"
    assert "blocking.backend_version" in str(caught.value)


def test_manifest_schema_ties_backend_keys():
    base = manifest()
    with_backend = copy.deepcopy(base)
    with_backend["blocking"].update(backend="llamacpp", backend_version="ovh-b13097")
    with pytest.raises(SchemaValidationError):  # ollama_version doit être nul sous llama.cpp
        validate(with_backend)
    with_backend["blocking"]["ollama_version"] = None
    validate(with_backend)
    alone = copy.deepcopy(with_backend)
    del alone["blocking"]["backend_version"]
    with pytest.raises(SchemaValidationError):
        validate(alone)
    ollama_named = copy.deepcopy(with_backend)
    ollama_named["blocking"]["backend"] = "ollama"
    with pytest.raises(SchemaValidationError):  # clé absente sous Ollama, jamais à sa valeur
        validate(ollama_named)


# --- Ligne qb.generation/1 ---------------------------------------------------------------------


def test_generation_line_null_ollama_version_only_under_llamacpp():
    validate(generation_record(backend="llamacpp", ollama_version=None))
    with pytest.raises(SchemaValidationError):
        validate(generation_record(backend="ollama", ollama_version=None))
    with pytest.raises(SchemaValidationError):
        validate(generation_record(backend="llamacpp", ollama_version="0.40.2"))
    with pytest.raises(SchemaValidationError):
        validate(generation_record(backend="vllm"))
    validate(generation_record())


# --- Erreurs, ChatResult et fabrique -------------------------------------------------------------


def test_ollama_errors_inherit_backend_errors_and_keep_their_names():
    assert ollama.ChatResult is contract.ChatResult
    pairs = [
        (ollama.OllamaError, contract.BackendError),
        (ollama.OllamaUnavailableError, contract.BackendUnavailableError),
        (ollama.OllamaRequestError, contract.BackendRequestError),
        (ollama.OllamaContextExceededError, contract.BackendContextExceededError),
        (ollama.OllamaGoneError, contract.BackendGoneError),
        (ollama.OllamaVersionChangedError, contract.BackendVersionChangedError),
    ]
    for specific, neutral in pairs:
        assert issubclass(specific, neutral) and issubclass(specific, ollama.OllamaError)
    error = ollama.OllamaContextExceededError("refus", 400, 18857, 16384)
    assert (error.status_code, error.prompt_tokens, error.context_size) == (400, 18857, 16384)
    assert str(error) == "refus"
    assert isinstance(error, contract.BackendRequestError)
    assert ollama.OllamaRequestError("x").status_code is None


def test_make_backend_builds_ollama_client_for_an_ollama_campaign():
    config = load_campaign(CAMPAIGNS / "minicpm5-20261205.yaml")
    client = make_backend(config, base_url="http://127.0.0.1:9")
    try:
        assert isinstance(client, ollama.OllamaClient)
        assert (client.name, client.recover_limit) == ("ollama", None)
        assert client.wait_s == config.generation["ollama_wait_s"]
        assert client.base_url == "http://127.0.0.1:9"
    finally:
        client.close()


def test_make_backend_builds_llama_server_backend_for_a_llamacpp_campaign(tmp_path):
    test_llamacpp_campaign_file_loads(tmp_path)
    config = load_campaign(tmp_path / "olala-20261210.yaml")
    launched = []
    client = make_backend(
        config,
        llamacpp_options={"process_factory": lambda argv, log: launched.append(argv)},
    )
    try:
        assert isinstance(client, LlamaServerBackend)
        assert (client.name, client.recover_limit) == ("llamacpp", 1)
        assert client.expected_version == "ovh-b13097"
        assert client.campaign_dir.name == "olala-20261210"
        assert client.loaded_models() == []  # rien lancé à la construction
        assert launched == []
    finally:
        client.close()


@pytest.mark.parametrize(
    "arg",
    [
        "--host",
        "--host=0.0.0.0",
        "--port",
        "-m",
        "--model=x.gguf",
        "-hf",
        "-c",
        "-ngl",
        "--jinja",
        "--cache-ram",
        "-cram",
        "--cache-ram=0",
    ],
)
def test_extra_args_cannot_override_what_the_client_sets(arg):
    with pytest.raises(ConfigError) as caught:
        resolve_generation(_llamacpp_generation(extra_args=[arg, "0.0.0.0"]))
    assert "generation.llamacpp.extra_args : option " in str(caught.value)
    assert arg.split("=")[0] in str(caught.value)


def test_extra_args_keeps_free_options():
    generation = resolve_generation(_llamacpp_generation(extra_args=["--flash-attn", "on"]))
    assert generation["llamacpp"]["extra_args"] == ["--flash-attn", "on"]
