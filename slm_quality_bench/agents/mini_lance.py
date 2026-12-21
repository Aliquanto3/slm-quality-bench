"""Lanceur de mini-swe-agent sans interface (son CLI exige une console Windows), porté de l'essai
du 2026-12-20. Exécuté par l'interpréteur du venv de mini-swe-agent, non par celui du banc :
``mini_lance.py <api_base> <modèle> <consigne> <num_ctx> <tours>``. Configuration ``default.yaml``
livrée avec le paquet (chemin absolu : un fichier du même nom dans le dossier de travail ne la
masque pas), modèle textuel LiteLLM branché sur le relais."""

import os
import sys

from minisweagent import package_dir
from minisweagent.agents.default import DefaultAgent
from minisweagent.config import get_config_from_spec
from minisweagent.environments.local import LocalEnvironment
from minisweagent.models.litellm_textbased_model import LitellmTextbasedModel


def main(argv: list[str]) -> int:
    api_base, model, task, num_ctx, turns = argv
    cfg = get_config_from_spec(package_dir / "config" / "default.yaml")
    agent_cfg = dict(cfg["agent"])
    agent_cfg["step_limit"] = int(turns)
    agent_cfg["cost_limit"] = 0.0
    model_cfg = dict(cfg.get("model") or {})
    model_cfg["model_kwargs"] = {
        **(model_cfg.get("model_kwargs") or {}),
        "api_base": api_base,
        "api_key": "ollama",
    }
    model_cfg["cost_tracking"] = "ignore_errors"
    model_cfg["context_window"] = int(num_ctx)
    env_cfg = dict(cfg.get("environment") or {})
    env_cfg["cwd"] = os.getcwd()
    agent = DefaultAgent(
        LitellmTextbasedModel(model_name=f"openai/{model}", **model_cfg),
        LocalEnvironment(**env_cfg),
        **agent_cfg,
    )
    print(agent.run(task))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
