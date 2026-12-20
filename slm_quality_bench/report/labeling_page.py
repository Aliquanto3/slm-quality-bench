"""Page HTML d'étiquetage à remettre à un annotateur (story 11.2) : ``labels-todo-<c>-<nom>-<A>.html``.

Fichier unique, autonome : CSS et JS en ligne, aucune ressource externe ni appel réseau, thèmes
clair et sombre (``prefers-color-scheme``). Elle ne connaît que les numéros d'item (rang dans le
``.jsonl`` de l'annotateur) : ni clé de jugement, ni modèle, ni juge, ni autre annotateur.

Les textes (consigne, critère, réponse) sont échappés par ``html.escape`` ; le JSON de réglage
embarqué n'écrit jamais ``<`` (protégé contre ``</script>``). Sortie déterministe : aucune date
ni aléa à la génération. Les décisions vivent dans le ``localStorage`` du navigateur, sous une
clé propre au fichier ; « Exporter » télécharge ``labels-export-<c>-<nom>-<A>.jsonl``, lu par
``calibrate-import`` : une ligne d'en-tête (``campaign``, ``name``, ``annotator`` et
``keys_sha256``, empreinte de la liste ordonnée des clés du jeu, qui ne révèle aucune clé), puis
une ligne par item étiqueté.
"""

from __future__ import annotations

import html
import re
from collections.abc import Mapping, Sequence
from typing import Any

from ..common import paths
from ..common.canonical import canonical_bytes
from .calibration_markdown import labeling_guide

STORAGE_PREFIX = "qb-labels"

_CSS = """
:root{color-scheme:light dark;--bg:#fafafa;--fg:#1b1b1f;--card:#ffffff;--line:#d0d0d8;
--muted:#5b5b66;--accent:#2457c5;--ok:#1c7c3a;--ko:#b3261e;--un:#8a6100}
@media (prefers-color-scheme:dark){:root{--bg:#16161a;--fg:#ececf1;--card:#202026;
--line:#3a3a44;--muted:#a0a0ad;--accent:#7ea6ff;--ok:#5fd187;--ko:#ff8a80;--un:#f0c050}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,sans-serif}
main{max-width:52rem;margin:0 auto;padding:1rem}
h1{font-size:1.4rem}
.guide,.item{background:var(--card);border:1px solid var(--line);border-radius:8px;
padding:.8rem 1rem;margin:1rem 0}
pre{white-space:pre-wrap;word-break:break-word;background:var(--bg);border:1px solid var(--line);
border-radius:6px;padding:.6rem;margin:.3rem 0 1rem;font:14px/1.45 ui-monospace,monospace}
.bar{position:sticky;top:0;background:var(--bg);padding:.5rem 0;z-index:1}
progress{width:100%;height:.9rem}
.chips{display:flex;flex-wrap:wrap;gap:.25rem;margin:.5rem 0}
.chips button{min-width:2.2rem;padding:.2rem .4rem;border:1px solid var(--line);
background:var(--card);color:var(--fg);border-radius:6px;cursor:pointer}
.chips button.done{border-color:var(--accent);font-weight:700}
.chips button.current{outline:2px solid var(--accent)}
.choices{display:flex;gap:.5rem;flex-wrap:wrap;margin:.6rem 0}
.choices button,.nav button,.export{padding:.5rem 1rem;border:1px solid var(--line);
background:var(--card);color:var(--fg);border-radius:6px;font:inherit;cursor:pointer}
.choices button[aria-pressed=true]{outline:3px solid var(--accent);font-weight:700}
.choices .yes[aria-pressed=true]{background:var(--ok);color:#ffffff}
.choices .no[aria-pressed=true]{background:var(--ko);color:#ffffff}
.choices .und[aria-pressed=true]{background:var(--un);color:#ffffff}
textarea{width:100%;min-height:4rem;background:var(--card);color:var(--fg);
border:1px solid var(--line);border-radius:6px;padding:.4rem;font:inherit}
.nav{display:flex;justify-content:space-between;gap:.5rem;margin:1rem 0}
.muted{color:var(--muted)}
[hidden]{display:none!important}
"""

_JS = """
(function () {
  "use strict";
  var cfg = JSON.parse(document.getElementById("qb-config").textContent);
  var items = Array.prototype.slice.call(document.querySelectorAll("article.item"));
  var chips = document.getElementById("chips");
  var answers = {};
  var current = 0;
  var VALUES = {yes: true, no: false, und: "undecidable"};

  function load() {
    try {
      var raw = window.localStorage.getItem(cfg.storage_key);
      if (raw) { answers = JSON.parse(raw) || {}; }
    } catch (e) { answers = {}; }
  }
  function save() {
    try { window.localStorage.setItem(cfg.storage_key, JSON.stringify(answers)); } catch (e) {}
  }
  function now() { return new Date().toISOString().replace(/\\.\\d{3}Z$/, "Z"); }
  function done() {
    return Object.keys(answers).filter(function (n) { return answers[n].label !== null; }).length;
  }
  function refresh() {
    items.forEach(function (el, i) {
      el.hidden = i !== current;
      var n = String(i + 1);
      var a = answers[n] || {label: null, note: ""};
      el.querySelectorAll(".choices button").forEach(function (b) {
        b.setAttribute("aria-pressed", String(VALUES[b.dataset.v] === a.label && a.label !== null));
      });
      var area = el.querySelector("textarea");
      if (area !== document.activeElement) { area.value = a.note || ""; }
    });
    Array.prototype.forEach.call(chips.children, function (c, i) {
      var a = answers[String(i + 1)];
      c.className = (a && a.label !== null ? "done " : "") + (i === current ? "current" : "");
    });
    document.getElementById("count").textContent = done() + " / " + cfg.count + " étiquetés";
    document.getElementById("bar").value = done();
    document.getElementById("prev").disabled = current === 0;
    document.getElementById("next").disabled = current === items.length - 1;
  }
  function entry(n) {
    if (!answers[n]) { answers[n] = {label: null, labeled_at: null, note: ""}; }
    return answers[n];
  }
  function go(i) { current = Math.max(0, Math.min(items.length - 1, i)); refresh(); }

  items.forEach(function (el, i) {
    var n = String(i + 1);
    el.querySelectorAll(".choices button").forEach(function (b) {
      b.addEventListener("click", function () {
        var a = entry(n);
        a.label = VALUES[b.dataset.v];
        a.labeled_at = now();
        save();
        refresh();
      });
    });
    el.querySelector("textarea").addEventListener("input", function (ev) {
      entry(n).note = ev.target.value;
      save();
    });
    var c = document.createElement("button");
    c.type = "button";
    c.textContent = n;
    c.addEventListener("click", function () { go(i); });
    chips.appendChild(c);
  });
  document.getElementById("prev").addEventListener("click", function () { go(current - 1); });
  document.getElementById("next").addEventListener("click", function () { go(current + 1); });
  document.getElementById("export").addEventListener("click", function () {
    var lines = [];
    items.forEach(function (el, i) {
      var a = answers[String(i + 1)];
      if (!a || a.label === null) { return; }
      var note = (a.note || "").trim();
      lines.push(JSON.stringify({item: i + 1, label: a.label, labeled_at: a.labeled_at,
                                 note: note === "" ? null : note}));
    });
    if (lines.length === 0) { window.alert("Aucun item étiqueté."); return; }
    lines.unshift(JSON.stringify({annotator: cfg.annotator, campaign: cfg.campaign,
                                  keys_sha256: cfg.keys_sha256, name: cfg.name}));
    var blob = new Blob([lines.join("\\n") + "\\n"], {type: "application/x-ndjson"});
    var link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = cfg.export_name;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(link.href);
  });
  load();
  refresh();
})();
"""


def _inline(text: str) -> str:
    """Texte de la consigne : échappé, puis ``**gras**`` en ``<strong>``."""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(text))


def _guide_html() -> str:
    parts = []
    for text, bullets in labeling_guide():
        parts.append(f"<p>{_inline(text)}</p>")
        if bullets:
            parts.append("<ul>" + "".join(f"<li>{_inline(b)}</li>" for b in bullets) + "</ul>")
    parts.append(
        "<p>Vos choix s'enregistrent dans ce navigateur au fur et à mesure. Quand vous avez "
        "terminé, cliquez sur « Exporter » et renvoyez le fichier téléchargé à la personne qui "
        "coordonne l'étiquetage. Cette page contient des réponses de modèles : ne pas la "
        "diffuser.</p>"
    )
    return "".join(parts)


def _item_html(item: Mapping[str, Any]) -> str:
    esc = html.escape
    return (
        f'<article class="item" data-n="{int(item["number"])}" hidden>'
        f'<h2>Item {int(item["number"])}</h2>'
        f'<p><strong>Critère</strong> : {esc(item["criterion_question"])}</p>'
        f"<p><strong>Consigne</strong></p><pre>{esc(item['instruction'])}</pre>"
        f"<p><strong>Réponse</strong></p><pre>{esc(item['answer'])}</pre>"
        '<div class="choices" role="group" aria-label="Décision">'
        '<button type="button" class="yes" data-v="yes" aria-pressed="false">Vrai</button>'
        '<button type="button" class="no" data-v="no" aria-pressed="false">Faux</button>'
        '<button type="button" class="und" data-v="und" aria-pressed="false">Indécidable</button>'
        "</div>"
        "<label>Note facultative<textarea></textarea></label>"
        "</article>"
    )


def render_labeling_page(
    campaign: str,
    name: str,
    annotator: str,
    items: Sequence[Mapping[str, Any]],
    keys_sha256: str,
) -> bytes:
    """Page complète d'un annotateur, en UTF-8. ``items`` : ``number``, ``criterion_question``,
    ``instruction``, ``answer`` (même forme que pour ``render_labels_todo``) ; rien d'autre n'est
    lu, donc aucune clé ni aucun nom de modèle ne peut y passer. ``keys_sha256`` : empreinte de la
    liste ordonnée des clés du jeu (``export_fingerprint``), recopiée dans l'en-tête de l'export."""
    config = {
        "campaign": campaign,
        "name": name,
        "annotator": annotator,
        "count": len(items),
        "keys_sha256": keys_sha256,
        "storage_key": f"{STORAGE_PREFIX}:{campaign}:{name}:{annotator}",
        "export_name": paths.labels_export_name(campaign, name, annotator),
    }
    # « < » jamais écrit tel quel : ni ``</script>`` ni ``<!--`` ne peuvent fermer le bloc.
    config_json = canonical_bytes(config).decode("utf-8").replace("<", "\\u003c")
    title = f"Étiquetage : campagne {campaign}"
    document = (
        '<!DOCTYPE html>\n<html lang="fr">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n<style>{_CSS}</style>\n</head>\n<body>\n<main>\n"
        f"<h1>{html.escape(title)}</h1>\n"
        f'<section class="guide">{_guide_html()}</section>\n'
        '<div class="bar"><progress id="bar" value="0" '
        f'max="{len(items)}"></progress> <span id="count" class="muted"></span>'
        '<div id="chips" class="chips"></div></div>\n'
        + "\n".join(_item_html(item) for item in items)
        + '\n<div class="nav"><button type="button" id="prev">Précédent</button>'
        '<button type="button" class="export" id="export">Exporter</button>'
        '<button type="button" id="next">Suivant</button></div>\n</main>\n'
        f'<script type="application/json" id="qb-config">{config_json}</script>\n'
        f"<script>{_JS}</script>\n</body>\n</html>\n"
    )
    return document.encode("utf-8")
