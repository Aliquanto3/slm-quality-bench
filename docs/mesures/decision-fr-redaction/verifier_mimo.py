"""Vérification des questions privées ``decision-fr`` par ``mimo`` (story 4c, point 3).

Script hors paquet, exception du contrat § 1 : il importe ``judge/mimo.py`` (``make_client``) et
les prix de ``judges.yaml``, sans nouveau code d'appel. Pour chaque item et chaque question,
``mimo`` reçoit l'état et la question **sans la réponse** ; on compare à la réponse de l'auteur.

Entrée : ``$QUALITY_BENCH_DATA/private/decision-fr.yaml`` (option ``--file``). Clé d'API par
``MIMO_API_KEY``. Sorties sous ``<données>/review/decision-fr/`` (hors dépôt, privées) :
``mimo_answers.jsonl`` (reprise), ``desaccords.md``, ``echantillon.md`` et ``stats.json``
(comptes seuls, sans texte).

``--judge <id>`` (story 4e) prend un autre juge ``openai_chat`` de ``judges.yaml``. Ses sorties vont
par défaut dans le sous-dossier ``<id>/`` : ``desaccords.md`` et ``echantillon.md`` de ``mimo``,
annotés à la main, ne sont jamais écrasés. Les questions écrites à la main ne partent jamais chez
Google, ni directement, ni par OpenRouter.

Codes de sortie : 0 terminé ; 1 plafond de coût atteint ou panne du service (sorties partielles
écrites, relance possible) ; 2 configuration ou fichier invalide.

Le prompt est versionné ici (``PROMPT_VERSION``) ; comme le juge, aucune température n'est
envoyée (le point d'accès de MiMo fixe la sienne) et ``thinking`` suit ``judges.yaml``.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import openai

from slm_quality_bench.common import paths
from slm_quality_bench.common.config import load_judges
from slm_quality_bench.decision.items import entries_of, load_private_entries
from slm_quality_bench.decision.sources import SOURCES
from slm_quality_bench.judge.mimo import make_client
from slm_quality_bench.judge.pricing import estimate_cost, request_cost

PROMPT_VERSION = "v1"
JUDGE_ID = "mimo"
SOURCE = "decision-fr"
DEFAULT_SEED = 20261216
DEFAULT_MAX_COST = 2.0
PER_TYPE = 20
EXPECTED_OUTPUT_TOKENS = 64  # estimation d'avant requête (sortie courte, sans raisonnement)
UNREADABLE_WARNING = 0.05
MAX_ATTEMPTS = 3

SYSTEM = (
    "Vous aidez à vérifier des questions de bureautique. Vous lisez un message reçu, puis une "
    "question. Répondez uniquement par la réponse demandée, sans explication ni ponctuation."
)
CHOICE_ASK = "Répondez par la seule clé de l'option choisie ({keys})."
NOUL_ASK = "Répondez par un seul mot : oui ou non."
_STRIP = "`'\"*.,;:!()[]{} \t\r\n"
_SAFE_JUDGE_ID = re.compile(r"^[A-Za-z0-9._-]+$")
_GOOGLE_DOMAINS = ("googleapis.com", "google.com")
_OPENROUTER_DOMAIN = "openrouter.ai"
# Hébergeurs Google d'OpenRouter (relevés le 2026-12-30 sur https://openrouter.ai/api/v1/providers).
_OPENROUTER_GOOGLE_PROVIDERS = ("google-ai-studio", "google-vertex")


def _is_safe_judge_id(judge_id: str) -> bool:
    return bool(
        judge_id
        and judge_id not in (".", "..")
        and ".." not in judge_id
        and _SAFE_JUDGE_ID.fullmatch(judge_id)
    )


def _endpoint_host(endpoint: str | None) -> str:
    if not endpoint:
        return ""
    host = urlparse(endpoint).hostname or ""
    return host.rstrip(".").lower()


def _is_google_endpoint(endpoint: str | None) -> bool:
    host = _endpoint_host(endpoint)
    return any(host == domain or host.endswith(f".{domain}") for domain in _GOOGLE_DOMAINS)


def _is_openrouter_endpoint(endpoint: str | None) -> bool:
    host = _endpoint_host(endpoint)
    return host == _OPENROUTER_DOMAIN or host.endswith(f".{_OPENROUTER_DOMAIN}")


def _is_google_judge(judge: Any) -> bool:
    """Juge servi par Google : point d'accès Google, ou modèle ``google/…`` par OpenRouter."""
    if _is_google_endpoint(judge.endpoint):
        return True
    model = str(judge.model).strip().lower().lstrip("~")
    return _is_openrouter_endpoint(judge.endpoint) and model.startswith("google/")


def classify_completion(
    completion: Any, question: Mapping[str, Any]
) -> tuple[str | bool | None, str]:
    """Lit la réponse et son statut (``ok``, ``unreadable``, ``refusal``, ``truncated``)."""
    choices = getattr(completion, "choices", None) or []
    if not choices:
        return None, "unreadable"
    choice = choices[0]
    finish_reason = getattr(choice, "finish_reason", None)
    message = getattr(choice, "message", None)
    refusal = getattr(message, "refusal", None)
    has_refusal = bool(refusal.strip() if isinstance(refusal, str) else refusal)
    if finish_reason == "content_filter" or has_refusal:
        return None, "refusal"
    if finish_reason == "length":
        return None, "truncated"
    answer = parse_answer(getattr(message, "content", None) or "", question)
    return (answer, "ok") if answer is not None else (None, "unreadable")


def build_messages(state: str, question: Mapping[str, Any]) -> list[dict[str, str]]:
    """Messages envoyés pour une question : l'état et la question, jamais la réponse."""
    lines = [f"Message reçu :\n{state}", "", f"Question : {question['instructions']}"]
    if question["type"] == "noul":
        lines += ["", NOUL_ASK]
    else:
        entries = entries_of(question)
        lines.append("")
        for entry in entries:
            text = f"{entry['key']}. {entry['label']}"
            if "description" in entry:
                text += f" : {entry['description']}"
            lines.append(text)
        lines += ["", CHOICE_ASK.format(keys=", ".join(e["key"] for e in entries))]
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n".join(lines)}]


def parse_answer(text: str, question: Mapping[str, Any]) -> str | bool | None:
    """Réponse lue (clé ou booléen) ; ``None`` si illisible."""
    word = (text or "").strip().strip(_STRIP)
    if question["type"] == "noul":
        return {"oui": True, "non": False}.get(word.lower())
    keys = {entry["key"] for entry in entries_of(question)}
    return word.upper() if word.upper() in keys else None


def show(question: Mapping[str, Any], answer: Any) -> str:
    if answer is None:
        return "illisible"
    if question["type"] == "noul":
        return "oui" if answer else "non"
    for entry in entries_of(question):
        if entry["key"] == answer:
            return f"{answer} ({entry['label']})"
    return str(answer)


def read_done(path: Path) -> dict[str, dict[str, Any]]:
    """Réponses déjà écrites (clé ``id|qid``) ; une dernière ligne coupée est ignorée."""
    done: dict[str, dict[str, Any]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                done[row["key"]] = row
            except ValueError, KeyError:
                continue
    return done


def request_once(client: Any, judge: Any, messages: list[dict[str, str]], *, cloud_ok: bool) -> Any:
    kwargs: dict[str, Any] = {
        "model": judge.model,
        "messages": messages,
        "max_completion_tokens": judge.options["max_tokens"],
    }
    extra_body: dict[str, Any] = {}
    thinking = judge.options.get("thinking")
    if thinking is not None:
        extra_body["thinking"] = dict(thinking)
    if _is_openrouter_endpoint(judge.endpoint):
        provider: dict[str, Any] = {"data_collection": "deny"}
        if not cloud_ok:  # OpenRouter peut servir un modèle tiers depuis Google Vertex
            provider["ignore"] = list(_OPENROUTER_GOOGLE_PROVIDERS)
        extra_body["provider"] = provider
    if extra_body:
        kwargs["extra_body"] = extra_body
    return client.chat.completions.create(**kwargs)


def ask(
    client: Any,
    judge: Any,
    messages: list[dict[str, str]],
    sleep: Callable[[float], None],
    *,
    cloud_ok: bool,
) -> Any:
    """Requête avec relance sur panne passagère (connexion, 429, 5xx) ; autre erreur : levée."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return request_once(client, judge, messages, cloud_ok=cloud_ok)
        except openai.APIConnectionError:
            transient = True
        except openai.APIStatusError as exc:
            transient = exc.status_code == 429 or exc.status_code >= 500
            if not transient:
                raise
        if attempt == MAX_ATTEMPTS:
            raise RuntimeError("service injoignable ou saturé après plusieurs essais")
        sleep(float(judge.options["retry_wait_s"]))
    raise AssertionError("inatteignable")


def draw_sample(
    items: Sequence[Mapping[str, Any]], excluded: set[str], seed: int, per_type: int
) -> list[Mapping[str, Any]]:
    """``per_type`` items par type (tous s'il y en a moins), désaccords exclus, tirage fixé."""
    by_type: dict[str, list[Mapping[str, Any]]] = {}
    for item in sorted(items, key=lambda i: i["id"]):
        if item["id"] not in excluded:
            by_type.setdefault(item["decision_type"], []).append(item)
    chosen: list[Mapping[str, Any]] = []
    for kind in sorted(by_type):
        pool = by_type[kind]
        picked = random.Random(f"{seed}|{kind}").sample(pool, min(per_type, len(pool)))
        chosen += sorted(picked, key=lambda i: i["id"])
    return chosen


def render_disagreements(
    items: Sequence[Mapping[str, Any]],
    answers: Mapping[str, Mapping[str, Any]],
    judge_id: str = JUDGE_ID,
) -> str:
    blocks = [f"# Désaccords entre l'auteur et {judge_id} (fichier privé, hors dépôt)\n"]
    for item in items:
        diffs = []
        for qid, question in item["questions"].items():
            row = answers.get(f"{item['id']}|{qid}")
            if (
                row is not None
                and row["answer"] is not None
                and row["answer"] != question["answer"]
            ):
                diffs.append((qid, question, row["answer"]))
        if not diffs:
            continue
        blocks.append(f"## {item['id']} ({item['decision_type']})\n")
        for qid, question, other in diffs:
            blocks.append(f"- {qid} : {question['instructions']}")
            blocks.append(f"  - Réponse de l'auteur : {show(question, question['answer'])}")
            blocks.append(f"  - Réponse de {judge_id} : {show(question, other)}")
        blocks += [
            "",
            "État :",
            "",
            str(item["state"]),
            "",
            "Proposition (Opus) :",
            "Motif :",
            "Décision d'Anaël : [ ] garder  [ ] corriger en …  [ ] retirer",
            "",
        ]
    return "\n".join(blocks) + "\n"


def render_sample(sample: Sequence[Mapping[str, Any]]) -> str:
    blocks = ["# Échantillon de relecture (fichier privé, hors dépôt)\n"]
    for item in sample:
        blocks += [
            f"## {item['id']} ({item['decision_type']})",
            "",
            "État :",
            "",
            item["state"],
            "",
        ]
        for qid, question in item["questions"].items():
            blocks.append(
                f"- {qid} : {question['instructions']} — auteur : "
                f"{show(question, question['answer'])}"
            )
        blocks += ["", "[ ] juste  [ ] réponse fausse  [ ] ambigu", ""]
    return "\n".join(blocks) + "\n"


def build_stats(
    items: Sequence[Mapping[str, Any]],
    answers: Mapping[str, Mapping[str, Any]],
    *,
    cost: float,
    cap: float,
    sample_size: int,
    complete: bool,
) -> dict[str, Any]:
    disagreements_by_type: Counter[str] = Counter()
    disagreements_by_question: Counter[str] = Counter()
    items_by_type: Counter[str] = Counter(i["decision_type"] for i in items)
    items_disagreeing: set[str] = set()
    agreements = unreadable = 0
    for item in items:
        for qid, question in item["questions"].items():
            row = answers.get(f"{item['id']}|{qid}")
            if row is None:
                continue
            if row["answer"] is None:
                unreadable += 1
            elif row["answer"] == question["answer"]:
                agreements += 1
            else:
                disagreements_by_question[qid] += 1
                items_disagreeing.add(item["id"])
    by_id = {i["id"]: i["decision_type"] for i in items}
    for item_id in items_disagreeing:
        disagreements_by_type[by_id[item_id]] += 1
    return {
        "date": date.today().isoformat(),
        "prompt_version": PROMPT_VERSION,
        "complete": complete,
        "items": len(items),
        "items_by_type": dict(sorted(items_by_type.items())),
        "requests_answered": agreements + unreadable + sum(disagreements_by_question.values()),
        "agreements": agreements,
        "unreadable": unreadable,
        "items_in_disagreement": len(items_disagreeing),
        "disagreements_by_type": dict(sorted(disagreements_by_type.items())),
        "disagreements_by_question": dict(sorted(disagreements_by_question.items())),
        "sample_size": sample_size,
        "cost_usd": round(cost, 6),
        "max_cost_usd": cap,
    }


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--file", type=Path, help="YAML privé (défaut : private/decision-fr.yaml)")
    parser.add_argument("--out-dir", type=Path, help="dossier de sortie (défaut : review/…)")
    parser.add_argument("--judge", default=JUDGE_ID, help="identifiant du juge (défaut : mimo)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--max-cost-usd", type=float, default=DEFAULT_MAX_COST)
    parser.add_argument("--dry-run", action="store_true", help="aucun envoi : compte et coût")
    parser.add_argument("--limit", type=int, help="seulement les N premiers items (essai)")
    parser.add_argument("--per-type", type=int, default=PER_TYPE, help="items relus par type")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    client: Any = None,
    sleep: Callable[[float], None] = time.sleep,
    judges: Mapping[str, Any] | None = None,
    judges_path: Path | None = None,
) -> int:
    args = parse_args(argv)
    if not _is_safe_judge_id(args.judge):
        print(
            f"Identifiant de juge invalide pour un nom de fichier : {args.judge!r}",
            file=sys.stderr,
        )
        return 2
    try:
        registry = (
            judges if judges is not None else load_judges(judges_path or paths.judges_config_path())
        )
        if args.judge not in registry:
            print(f"Juge inconnu dans judges.yaml : {args.judge!r}", file=sys.stderr)
            return 2
        judge = registry[args.judge]
        if judge.kind != "openai_chat":
            print(
                f"Juge {args.judge!r} incompatible (kind={judge.kind!r}, attendu 'openai_chat').",
                file=sys.stderr,
            )
            return 2
        if not _endpoint_host(judge.endpoint):  # sans hôte lisible, aucun garde-fou possible
            print(f"Juge {args.judge!r} sans point d'accès (endpoint) valide.", file=sys.stderr)
            return 2
        source = args.file or paths.private_source_path(SOURCE)
        items = load_private_entries(source, SOURCES[SOURCE])
    except (OSError, ValueError, KeyError) as exc:
        print(
            f"Erreur de configuration ou de fichier : {type(exc).__name__}: {exc}", file=sys.stderr
        )
        return 2
    if args.limit is not None:
        items = items[: args.limit]
    if _is_google_judge(judge):
        disallowed = [item["id"] for item in items if item.get("cloud_ok") is not True]
        if disallowed:
            print(
                f"Refus : le juge Google {args.judge!r} ne peut pas recevoir "
                f"{len(disallowed)} question(s) non éligibles (cloud_ok != true).",
                file=sys.stderr,
            )
            return 2
    default_out = paths.data_root() / "review" / SOURCE
    if args.judge != JUDGE_ID:
        default_out /= args.judge
    out = args.out_dir or default_out
    answers_path = out / f"{args.judge}_answers.jsonl"
    done = read_done(answers_path)
    keys = {f"{i['id']}|{q}" for i in items for q in i["questions"]}
    done = {k: v for k, v in done.items() if k in keys}

    def estimate(messages: list[dict[str, str]]) -> float:
        chars = sum(len(m["content"]) for m in messages)
        return estimate_cost(
            judge.prices, chars, EXPECTED_OUTPUT_TOKENS, judge.options["chars_per_token"]
        )

    pending = [
        (item, qid)
        for item in items
        for qid in item["questions"]
        if f"{item['id']}|{qid}" not in done
    ]
    projected = sum(estimate(build_messages(i["state"], i["questions"][q])) for i, q in pending)
    spent = sum(float(row.get("cost_usd", 0.0)) for row in done.values())
    if args.dry_run:
        print(
            f"{len(items)} items, {len(keys)} requêtes dont {len(pending)} à envoyer ; coût estimé "
            f"{projected:.4f} $ (déjà dépensé {spent:.4f} $, plafond {args.max_cost_usd} $). "
            "Aucun envoi."
        )
        return 0

    code = 0
    if pending:
        if client is None:
            name = judge.options["api_key_env"]
            key = os.environ.get(name, "").strip()
            if not key:
                print(f"Variable d'environnement {name} absente ou vide.", file=sys.stderr)
                return 2
            client = make_client(judge, key)
        out.mkdir(parents=True, exist_ok=True)
        with answers_path.open("a", encoding="utf-8") as handle:
            for item, qid in pending:
                question = item["questions"][qid]
                messages = build_messages(item["state"], question)
                if spent + estimate(messages) > args.max_cost_usd:
                    print(
                        f"Plafond de coût : arrêt avant l'envoi suivant (coût cumulé "
                        f"{spent:.4f} $, plafond {args.max_cost_usd} $). Relancer reprend ici.",
                        file=sys.stderr,
                    )
                    code = 1
                    break
                t0 = time.monotonic()
                try:
                    completion = ask(
                        client, judge, messages, sleep, cloud_ok=item.get("cloud_ok") is True
                    )
                except (openai.APIError, RuntimeError) as exc:
                    print(f"Arrêt sur panne du service ({type(exc).__name__}).", file=sys.stderr)
                    code = 1
                    break
                duration_s = round(max(0.0, time.monotonic() - t0), 4)
                usage = getattr(completion, "usage", None)
                tokens_in = int(getattr(usage, "prompt_tokens", 0) or 0)
                tokens_out = int(getattr(usage, "completion_tokens", 0) or 0)
                cost = request_cost(judge.prices, tokens_in, tokens_out)
                spent += cost
                answer, status = classify_completion(completion, question)
                row = {
                    "key": f"{item['id']}|{qid}",
                    "answer": answer,
                    "cost_usd": cost,
                    "duration_s": duration_s,
                    "status": status,
                }
                handle.write(json.dumps(row) + "\n")
                handle.flush()
                done[row["key"]] = row
    out.mkdir(parents=True, exist_ok=True)
    complete = len(done) == len(keys)
    disagreeing = {
        item["id"]
        for item in items
        for qid, q in item["questions"].items()
        if (row := done.get(f"{item['id']}|{qid}")) and row["answer"] not in (None, q["answer"])
    }
    sample = draw_sample(items, disagreeing, args.seed, args.per_type)
    (out / "desaccords.md").write_text(
        render_disagreements(items, done, judge_id=args.judge), encoding="utf-8"
    )
    (out / "echantillon.md").write_text(render_sample(sample), encoding="utf-8")
    stats = build_stats(
        items, done, cost=spent, cap=args.max_cost_usd, sample_size=len(sample), complete=complete
    )
    (out / "stats.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    answered = stats["requests_answered"]
    if answered and stats["unreadable"] / answered > UNREADABLE_WARNING:
        print(
            f"Avertissement : {stats['unreadable']} réponses illisibles sur {answered} "
            f"(plus de {UNREADABLE_WARNING:.0%}).",
            file=sys.stderr,
        )
    if not complete:
        print("Vérification incomplète : l'échantillon n'est pas définitif.", file=sys.stderr)
    print(f"Coût cumulé : {spent:.4f} $ (plafond {args.max_cost_usd} $). Sorties : {out}")
    return code


if __name__ == "__main__":
    sys.exit(main())
