"""Lecteur minimal de littéraux TypeScript, sans Node (story 4d, source ``decisionbench-fr``).

DecisionBench écrit ses cas dans des fichiers ``.ts`` : des constantes de premier niveau (textes,
objets, tableaux) et un grand tableau de paires ``{id, category, ..., fr: {...}, en: {...}}``.
Ce module les lit **sans exécuter de code** : un lexeur (chaînes simples, doubles et gabarits,
commentaires, expressions rationnelles), un analyseur d'expressions (objets, tableaux, ``...``,
accès ``.x`` et ``[x]``, ``+``, gabarits ``${}``, ``as const``) et un évaluateur paresseux des
constantes. Tout ce qui demande d'exécuter du code (appel de fonction, ``.map``, flèche) est un
``TsUnsupportedError`` à l'évaluation, jamais une valeur devinée : l'appelant saute et compte le cas.

Un élément de tableau ou une propriété d'objet qui ne s'analyse pas devient un nœud ``Broken`` :
l'erreur ne touche que ce qui l'utilise.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

KEYWORDS_BEFORE_REGEX = {"return", "typeof", "case", "in", "of", "new", "delete", "void", "throw"}
_STATEMENT_START = {"const", "let", "function", "export", "type", "interface", "import", "class"}
_IDENT = re.compile(r"[^\W\d][\w$]*|\$[\w$]*")
_NUMBER = re.compile(r"(?:\d[\d_]*(?:\.\d[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d+)?")
_PUNCT = re.compile(
    r"\.\.\.|===|!==|=>|==|!=|<=|>=|&&|\|\||\?\?|\?\.(?!\d)|\*\*|\+\+|--|[-+*/%=<>!&|^~?:;,.(){}\[\]@#]"
)
_SIMPLE_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


class TsError(ValueError):
    """Source TypeScript illisible pour ce module."""


class TsUnsupportedError(TsError):
    """Expression qui demande d'exécuter du code (appel, flèche, méthode…)."""


# Erreurs d'analyse qui rendent un élément « cassé » (imbrication trop profonde comprise).
_PARSE_ERRORS = (TsError, RecursionError)


@dataclass(frozen=True)
class Tok:
    kind: str  # id, str, num, tpl, regex, p, eof
    value: Any
    line: int


# --- Lexeur ----------------------------------------------------------------------------------


def _escape(src: str, i: int) -> tuple[str, int]:
    """Séquence d'échappement après ``\\`` à ``src[i]`` ; rend (texte, position suivante)."""
    if i >= len(src):
        raise TsError("échappement en fin de source")
    char = src[i]
    if char in _SIMPLE_ESCAPES and not (char == "0" and src[i + 1 : i + 2].isdigit()):
        return _SIMPLE_ESCAPES[char], i + 1
    if char == "x" and re.fullmatch(r"[0-9a-fA-F]{2}", src[i + 1 : i + 3]):
        return chr(int(src[i + 1 : i + 3], 16)), i + 3
    if char == "u":
        if src[i + 1 : i + 2] == "{":
            end = src.find("}", i)
            digits = src[i + 2 : end] if end > 0 else ""
            if not re.fullmatch(r"[0-9a-fA-F]{1,6}", digits) or int(digits, 16) > 0x10FFFF:
                raise TsError("échappement \\u{…} invalide")
            return chr(int(digits, 16)), end + 1
        if re.fullmatch(r"[0-9a-fA-F]{4}", src[i + 1 : i + 5]):
            return chr(int(src[i + 1 : i + 5], 16)), i + 5
        raise TsError("échappement \\u invalide")
    if char == "\r" and src[i + 1 : i + 2] == "\n":
        return "", i + 2
    if char in "\r\n  ":
        return "", i + 1
    return char, i + 1


def _lex(src: str, i: int, line: int, in_template: bool) -> tuple[list[Tok], int, int]:
    tokens: list[Tok] = []
    depth = 0
    size = len(src)
    while i < size:
        char = src[i]
        if char == "\n":
            line += 1
            i += 1
        elif char in " \t\r﻿":
            i += 1
        elif src.startswith("//", i):
            end = src.find("\n", i)
            i = size if end < 0 else end
        elif src.startswith("/*", i):
            end = src.find("*/", i + 2)
            if end < 0:
                raise TsError("commentaire non fermé")
            line += src.count("\n", i, end)
            i = end + 2
        elif char in "'\"":
            text, i = _lex_string(src, i)
            tokens.append(Tok("str", text, line))
        elif char == "`":
            parts, i, line = _lex_template(src, i + 1, line)
            tokens.append(Tok("tpl", parts, line))
        elif char == "/" and _regex_allowed(tokens):
            end = _lex_regex(src, i)
            tokens.append(Tok("regex", src[i:end], line))
            i = end
        elif char == "}" and in_template and depth == 0:
            return tokens, i + 1, line
        else:
            if char.isdigit() or (char == "." and src[i + 1 : i + 2].isdigit()):
                match = _NUMBER.match(src, i)
                assert match
                raw = match.group().replace("_", "")
                number = float(raw) if re.search(r"[.eE]", raw) else int(raw)
                tokens.append(Tok("num", number, line))
                i = match.end()
                continue
            match = _IDENT.match(src, i)
            if match:
                tokens.append(Tok("id", match.group(), line))
                i = match.end()
                continue
            match = _PUNCT.match(src, i)
            if not match:
                raise TsError(f"caractère inattendu {char!r} à la ligne {line}")
            punct = match.group()
            if in_template:
                depth += punct == "{"
                depth -= punct == "}"
            tokens.append(Tok("p", punct, line))
            i = match.end()
    if in_template:
        raise TsError("gabarit non fermé")
    return tokens, i, line


def _lex_string(src: str, i: int) -> tuple[str, int]:
    quote, i, out = src[i], i + 1, []
    while i < len(src):
        char = src[i]
        if char == quote:
            return "".join(out), i + 1
        if char == "\\":
            text, i = _escape(src, i + 1)
            out.append(text)
        elif char == "\n":
            raise TsError("chaîne non fermée")
        else:
            out.append(char)
            i += 1
    raise TsError("chaîne non fermée")


def _lex_template(src: str, i: int, line: int) -> tuple[list[Any], int, int]:
    """Gabarit : liste de textes et de listes de jetons (expressions ``${}``)."""
    parts: list[Any] = []
    out: list[str] = []
    while i < len(src):
        char = src[i]
        if char == "`":
            parts.append("".join(out))
            return parts, i + 1, line
        if char == "\\":
            text, i = _escape(src, i + 1)
            out.append(text)
        elif char == "$" and src[i + 1 : i + 2] == "{":
            parts.append("".join(out))
            out = []
            tokens, i, line = _lex(src, i + 2, line, True)
            parts.append(tokens)
        else:
            if char == "\n":
                line += 1
            if char == "\r":
                i += 1
                continue
            out.append(char)
            i += 1
    raise TsError("gabarit non fermé")


def _regex_allowed(tokens: list[Tok]) -> bool:
    if not tokens:
        return True
    last = tokens[-1]
    if last.kind in ("num", "str", "tpl", "regex"):
        return False
    if last.kind == "id":
        return last.value in KEYWORDS_BEFORE_REGEX
    return last.value not in (")", "]", "}")


def _lex_regex(src: str, i: int) -> int:
    i += 1
    in_class = False
    while i < len(src) and src[i] != "\n":
        char = src[i]
        if char == "\\":
            i += 2
            continue
        if char == "[":
            in_class = True
        elif char == "]":
            in_class = False
        elif char == "/" and not in_class:
            i += 1
            while i < len(src) and (src[i].isalpha()):
                i += 1
            return i
        i += 1
    raise TsError("expression rationnelle non fermée")


def tokenize(src: str) -> list[Tok]:
    tokens, _, line = _lex(src, 0, 1, False)
    tokens.append(Tok("eof", None, line))
    return tokens


# --- Nœuds -----------------------------------------------------------------------------------
# Tuples : ("str", s) ("num", n) ("lit", v) ("tpl", [str | node]) ("id", nom) ("arr", [node])
# ("obj", [(clé | node, node)]) ("spread", node) ("member", node, nom) ("index", node, node)
# ("bin", op, a, b) ("neg", node) ("call", node, n_args) ("cond", c, a, b) ("broken", raison)
# ("opaque", raison)

Node = tuple


class Parser:
    def __init__(self, tokens: list[Tok]) -> None:
        self.tokens = tokens
        self.pos = 0

    # utilitaires
    @property
    def tok(self) -> Tok:
        return self.tokens[self.pos]

    def at(self, value: str) -> bool:
        tok = self.tok
        return tok.kind in ("p", "id") and tok.value == value

    def take(self, value: str) -> bool:
        if self.at(value):
            self.pos += 1
            return True
        return False

    def need(self, value: str) -> None:
        if not self.take(value):
            raise TsError(
                f"« {value} » attendu à la ligne {self.tok.line}, trouvé {self.tok.value!r}"
            )

    def skip_balanced(self) -> None:
        """Saute un groupe ``( … )``, ``[ … ]`` ou ``{ … }`` dont l'ouvrante est courante."""
        depth = 0
        while True:
            tok = self.tok
            if tok.kind == "eof":
                raise TsError("groupe non fermé")
            if tok.kind == "p" and tok.value in "([{":
                depth += 1
            elif tok.kind == "p" and tok.value in ")]}":
                depth -= 1
            self.pos += 1
            if depth == 0:
                return

    def skip_element(self) -> None:
        """Saute jusqu'à la virgule ou la fermante du conteneur courant (non consommée)."""
        while True:
            tok = self.tok
            if tok.kind == "eof":
                return
            if tok.kind == "p" and tok.value in ")]}":
                return
            if tok.kind == "p" and tok.value == ",":
                return
            if tok.kind == "p" and tok.value in "([{":
                self.skip_balanced()
            else:
                self.pos += 1

    # expressions
    def expression(self) -> Node:
        return self.ternary()

    def ternary(self) -> Node:
        cond = self.binary(0)
        if self.at("?"):
            self.pos += 1
            first = self.expression()
            self.need(":")
            return ("cond", cond, first, self.expression())
        return cond

    _LEVELS = (
        ("??", "||"),
        ("&&",),
        ("===", "!==", "==", "!="),
        ("<", ">", "<=", ">="),
        ("+", "-"),
        ("*", "/", "%"),
    )

    def binary(self, level: int) -> Node:
        if level == len(self._LEVELS):
            return self.unary()
        node = self.binary(level + 1)
        while self.tok.kind == "p" and self.tok.value in self._LEVELS[level]:
            op = self.tok.value
            self.pos += 1
            node = ("bin", op, node, self.binary(level + 1))
        return node

    def unary(self) -> Node:
        if self.tok.kind == "p" and self.tok.value in ("-", "+", "!"):
            op = self.tok.value
            self.pos += 1
            return ("neg", op, self.unary())
        if self.at("typeof") or self.at("await"):
            self.pos += 1
            self.unary()
            return ("opaque", "typeof/await")
        return self.postfix()

    def postfix(self) -> Node:
        node = self.primary()
        while True:
            tok = self.tok
            if tok.kind == "p" and tok.value in (".", "?."):
                self.pos += 1
                if self.tok.kind != "id":
                    raise TsError(f"nom attendu à la ligne {self.tok.line}")
                node = ("member", node, self.tok.value)
                self.pos += 1
            elif tok.kind == "p" and tok.value == "[":
                self.pos += 1
                index = self.expression()
                self.need("]")
                node = ("index", node, index)
            elif tok.kind == "p" and tok.value == "(":
                self.pos += 1
                count = 0
                while not self.at(")"):
                    if self.take("..."):
                        pass
                    self.expression()
                    count += 1
                    if not self.take(","):
                        break
                self.need(")")
                node = ("call", node, count)
            elif tok.kind == "tpl":  # gabarit étiqueté (String.raw`…`) : un appel de fonction
                self.pos += 1
                node = ("call", node, 1)
            elif tok.kind == "id" and tok.value in ("as", "satisfies"):
                self.pos += 1
                self.skip_type()
            elif tok.kind == "p" and tok.value == "!" and self._non_null():
                self.pos += 1
            else:
                return node

    def _non_null(self) -> bool:
        nxt = self.tokens[self.pos + 1]
        return nxt.kind == "p" and nxt.value in (".", ")", "]", ",", ";")

    def skip_type(self) -> None:
        """Saute un type simple après ``as`` : ``const``, ``Nom``, ``Nom[]``, ``'a' | 'b'``."""
        if self.tok.kind not in ("id", "str"):
            raise TsError(f"type attendu à la ligne {self.tok.line}")
        self.pos += 1
        while self.at("[") and self.tokens[self.pos + 1].value == "]":
            self.pos += 2

    def primary(self) -> Node:
        tok = self.tok
        if tok.kind == "str":
            self.pos += 1
            return ("str", tok.value)
        if tok.kind == "num":
            self.pos += 1
            return ("num", tok.value)
        if tok.kind == "tpl":
            self.pos += 1
            return ("tpl", [p if isinstance(p, str) else _sub_expression(p) for p in tok.value])
        if tok.kind == "regex":
            self.pos += 1
            return ("opaque", "expression rationnelle")
        if tok.kind == "id":
            return self.identifier(tok)
        if tok.kind == "p" and tok.value == "[":
            return self.array()
        if tok.kind == "p" and tok.value == "{":
            return self.object()
        if tok.kind == "p" and tok.value == "(":
            return self.parenthesized()
        raise TsError(f"expression attendue à la ligne {tok.line}, trouvé {tok.value!r}")

    def identifier(self, tok: Tok) -> Node:
        name = tok.value
        if name in ("true", "false"):
            self.pos += 1
            return ("lit", name == "true")
        if name in ("null", "undefined"):
            self.pos += 1
            return ("lit", None)
        if name == "function":
            self.pos += 1
            while not self.at("{"):
                if self.tok.kind == "eof":
                    raise TsError("fonction illisible")
                if self.tok.kind == "p" and self.tok.value == "(":
                    self.skip_balanced()
                else:
                    self.pos += 1
            self.skip_balanced()
            return ("opaque", "fonction")
        if name == "new":
            self.pos += 1
            self.postfix()
            return ("opaque", "new")
        self.pos += 1
        if self.at("=>"):
            self.pos += 1
            return self.arrow_body()
        return ("id", name)

    def arrow_body(self) -> Node:
        if self.at("{"):
            self.skip_balanced()
        else:
            self.expression()
        return ("opaque", "fonction flèche")

    def parenthesized(self) -> Node:
        start = self.pos
        self.skip_balanced()
        after = self.tok
        is_arrow = after.kind == "p" and after.value == "=>"
        if not is_arrow and after.kind == "p" and after.value == ":":
            # (a: T): R => …   Cherche « => » avant une fin d'instruction.
            probe = self.pos
            while self.tokens[probe].kind != "eof" and self.tokens[probe].value not in (";", ")"):
                if self.tokens[probe].kind == "p" and self.tokens[probe].value == "=>":
                    is_arrow = True
                    self.pos = probe
                    break
                probe += 1
        if is_arrow:
            self.pos += 1
            return self.arrow_body()
        self.pos = start + 1
        node = self.expression()
        self.need(")")
        return node

    def array(self) -> Node:
        self.need("[")
        items: list[Node] = []
        while not self.at("]"):
            if self.at(","):  # trou
                self.pos += 1
                continue
            items.append(self.element(self.array_item))
            if not self.take(","):
                break
        self.need("]")
        return ("arr", items)

    def array_item(self) -> Node:
        if self.take("..."):
            return ("spread", self.expression())
        return self.expression()

    def element(self, parse: Any) -> Node:
        """Analyse un élément ; une erreur le rend ``Broken`` et saute jusqu'à la virgule."""
        start = self.pos
        try:
            return parse()
        except _PARSE_ERRORS as error:
            self.pos = start
            self.skip_element()
            return ("broken", str(error))

    def object(self) -> Node:
        self.need("{")
        props: list[tuple[Any, Node]] = []
        while not self.at("}"):
            props.append(self.property())
            if not self.take(","):
                break
        self.need("}")
        return ("obj", props)

    def property(self) -> tuple[Any, Node]:
        start = self.pos
        try:
            if self.take("..."):
                return ("...", ("spread", self.expression()))
            tok = self.tok
            if tok.kind == "p" and tok.value == "[":
                self.pos += 1
                key: Any = self.expression()
                self.need("]")
            elif tok.kind in ("id", "str", "num"):
                key = tok.value if tok.kind != "num" else _number_key(tok.value)
                self.pos += 1
            else:
                raise TsError(f"clé attendue à la ligne {tok.line}")
            if self.take(":"):
                return (key, self.expression())
            if isinstance(key, str) and (self.at(",") or self.at("}")):
                return (key, ("id", key))  # raccourci { nom }
            raise TsError(f"méthode ou forme inconnue à la ligne {tok.line}")
        except _PARSE_ERRORS as error:
            self.pos = start
            self.skip_element()
            return (f"?{start}", ("broken", str(error)))


def _number_key(value: int | float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def _sub_expression(tokens: list[Tok]) -> Node:
    parser = Parser([*tokens, Tok("eof", None, tokens[-1].line if tokens else 0)])
    try:
        node = parser.expression()
        if parser.tok.kind != "eof":
            raise TsError("expression de gabarit trop longue")
        return node
    except _PARSE_ERRORS as error:
        return ("broken", str(error))


# --- Fichier et évaluation -------------------------------------------------------------------


class Module:
    """Constantes de premier niveau d'un fichier ``.ts`` et évaluateur paresseux."""

    def __init__(self, source: str) -> None:
        self.consts: dict[str, Node] = {}
        self._cache: dict[str, Any] = {}
        self._active: set[str] = set()
        try:
            parser = Parser(tokenize(source))
            self._read(parser)
        except _INTERNAL_ERRORS as error:
            raise _as_ts_error(error) from error

    def _read(self, parser: Parser) -> None:
        depth = 0
        while parser.tok.kind != "eof":
            tok = parser.tok
            if tok.kind == "p" and tok.value in "([{":
                depth += 1
            elif tok.kind == "p" and tok.value in ")]}":
                depth -= 1
            elif depth == 0 and tok.kind == "id" and tok.value in ("const", "let"):
                self._declaration(parser)
                continue
            parser.pos += 1

    def _declaration(self, parser: Parser) -> None:
        start = parser.pos
        parser.pos += 1
        name_tok = parser.tok
        if name_tok.kind != "id":
            return  # déstructuration : ignorée
        name = name_tok.value
        parser.pos += 1
        try:
            if parser.take(":"):
                depth = 0
                while not (depth == 0 and parser.at("=")):
                    tok = parser.tok
                    if tok.kind == "eof":
                        raise TsError("type de constante illisible")
                    if tok.kind == "p" and tok.value in "([{":
                        depth += 1
                    elif tok.kind == "p" and tok.value in ")]}":
                        depth -= 1
                    parser.pos += 1
            parser.need("=")
            value = parser.expression()
            # Fin d'instruction obligatoire : « 0x10 », « 2 ** 3 » ou « 1 2 » ne sont pas lus à moitié.
            end = parser.tok
            if not (
                parser.at(";") or end.kind == "eof" or end.line > parser.tokens[parser.pos - 1].line
            ):
                raise TsError(
                    f"fin d'instruction attendue à la ligne {end.line}, trouvé {end.value!r}"
                )
            self.consts[name] = value
        except _PARSE_ERRORS as error:
            self.consts[name] = ("broken", str(error))
            parser.pos = start + 1
            self._resync(parser)

    @staticmethod
    def _resync(parser: Parser) -> None:
        """Avance jusqu'au prochain début d'instruction de premier niveau."""
        depth = 0
        while parser.tok.kind != "eof":
            tok, prev = parser.tok, parser.tokens[parser.pos - 1]
            if tok.kind == "p" and tok.value in "([{":
                depth += 1
            elif tok.kind == "p" and tok.value in ")]}":
                depth -= 1
            elif (
                depth == 0
                and tok.kind == "id"
                and tok.value in _STATEMENT_START
                and tok.line > prev.line
            ):
                return
            parser.pos += 1

    def pair_nodes(self, name: str) -> list[Node]:
        """Éléments du tableau ``name`` (nœuds), ou ``TsError`` s'il n'est pas un littéral."""
        node = self.consts.get(name)
        if node is None or node[0] != "arr":
            raise TsError(f"tableau « {name} » introuvable ou illisible")
        return list(node[1])

    def evaluate(self, node: Node) -> Any:
        """Valeur du nœud ; toute erreur interne (imbrication trop profonde…) devient ``TsError``."""
        try:
            return self._evaluate(node)
        except _INTERNAL_ERRORS as error:
            raise _as_ts_error(error) from error

    def _evaluate(self, node: Node) -> Any:
        kind = node[0]
        if kind in ("str", "num", "lit"):
            return node[1]
        if kind == "tpl":
            return "".join(
                part if isinstance(part, str) else _to_text(self._evaluate(part))
                for part in node[1]
            )
        if kind == "id":
            return self._constant(node[1])
        if kind == "arr":
            out: list[Any] = []
            for item in node[1]:
                if item[0] == "spread":
                    spread = self._evaluate(item[1])
                    if not isinstance(spread, list):
                        raise TsUnsupportedError(
                            "décomposition d'une valeur qui n'est pas un tableau"
                        )
                    out.extend(spread)
                else:
                    out.append(self._evaluate(item))
            return out
        if kind == "obj":
            return self._object(node[1])
        if kind == "member":
            return self._member(self._evaluate(node[1]), node[2])
        if kind == "index":
            return self._member(self._evaluate(node[1]), self._evaluate(node[2]))
        if kind == "bin":
            return self._binary(node[1], self._evaluate(node[2]), self._evaluate(node[3]))
        if kind == "neg":
            return self._unary(node[1], self._evaluate(node[2]))
        if kind == "cond":
            return self._evaluate(node[2] if _truthy(self._evaluate(node[1])) else node[3])
        if kind == "call":
            raise TsUnsupportedError("appel de fonction (code à exécuter)")
        if kind == "broken":
            raise TsError(f"élément illisible : {node[1]}")
        raise TsUnsupportedError(f"{kind} : {node[1] if len(node) > 1 else ''}")

    def _constant(self, name: str) -> Any:
        if name in self._cache:
            return self._cache[name]
        if name not in self.consts:
            raise TsUnsupportedError(f"constante « {name} » inconnue")
        if name in self._active:
            raise TsUnsupportedError(f"constante « {name} » circulaire")
        self._active.add(name)
        try:
            value = self._evaluate(self.consts[name])
        finally:
            self._active.discard(name)
        self._cache[name] = value
        return value

    def _object(self, props: list[tuple[Any, Node]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, value in props:
            if key == "...":
                spread = self._evaluate(value[1])
                if not isinstance(spread, dict):
                    raise TsUnsupportedError("décomposition d'une valeur qui n'est pas un objet")
                out.update(spread)
                continue
            name = key if isinstance(key, str) else self._evaluate(key)
            if not isinstance(name, str):
                raise TsUnsupportedError("clé calculée qui n'est pas un texte")
            out[name] = self._evaluate(value)
        return out

    @staticmethod
    def _member(target: Any, key: Any) -> Any:
        if isinstance(target, dict) and isinstance(key, str) and key in target:
            return target[key]
        integer = (
            isinstance(key, (int, float)) and not isinstance(key, bool) and float(key).is_integer()
        )
        if isinstance(target, list) and integer and 0 <= key < len(target):
            return target[int(key)]
        if isinstance(target, list) and key == "length":
            return len(target)
        raise TsUnsupportedError(f"accès {key!r} non résolu")

    @staticmethod
    def _binary(op: str, left: Any, right: Any) -> Any:
        both_text = isinstance(left, str) and isinstance(right, str)
        numbers = all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in (left, right)
        )
        if op == "+" and both_text:
            return left + right
        if numbers and op in ("+", "-", "*"):
            return {"+": left + right, "-": left - right, "*": left * right}[op]
        if op == "??":
            return right if left is None else left
        raise TsUnsupportedError(f"opérateur « {op} » sur ces valeurs")

    @staticmethod
    def _unary(op: str, value: Any) -> Any:
        if op == "-" and isinstance(value, (int, float)) and not isinstance(value, bool):
            return -value
        raise TsUnsupportedError(f"opérateur « {op} » sur cette valeur")


def _truthy(value: Any) -> bool:
    """Vérité de JavaScript : ``[]`` et ``{}`` sont vrais, ``""``, ``0``, ``NaN``, ``null`` faux."""
    if isinstance(value, (list, dict)):
        return True
    if isinstance(value, float) and value != value:
        return False
    return bool(value)


def _as_ts_error(error: Exception) -> TsError:
    if isinstance(error, TsError):
        return error
    return TsError(f"lecture impossible ({type(error).__name__})")


# Erreurs internes possibles sur une source inattendue : converties en ``TsError``.
_INTERNAL_ERRORS = (ValueError, IndexError, KeyError, TypeError, RecursionError)


def _to_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bool) or value is None or not isinstance(value, (int, float)):
        raise TsUnsupportedError("valeur de gabarit qui n'est pas un texte ou un nombre")
    if value != value or abs(value) >= 1e21:
        raise TsUnsupportedError("nombre hors de l'écriture décimale simple")
    text = str(int(value)) if float(value).is_integer() else repr(float(value))
    if "e" in text:
        raise TsUnsupportedError("nombre en écriture exponentielle")
    return text


def prop(node: Node, name: str) -> Node | None:
    """Nœud de la propriété ``name`` d'un littéral d'objet (``None`` si absente)."""
    if node[0] != "obj":
        return None
    for key, value in node[1]:
        if key == name:
            return value
    return None
