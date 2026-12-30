"""Hardened YAML access.

We *compose* YAML into a node graph (never construct Python objects), so no
tags can instantiate anything. That keeps line numbers for every key and
value. The composer is limited on:

* alias count (blocks "billion laughs" expansion),
* nesting depth (blocks stack exhaustion),
* total node count (blocks memory exhaustion).
"""
from __future__ import annotations

from typing import Iterator

import yaml
from yaml.composer import Composer
from yaml.events import AliasEvent
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from ..limits import DEFAULT_LIMITS, ScanLimits


class YamlLimitError(Exception):
    pass


def _make_loader(limits: ScanLimits):
    class LimitedLoader(yaml.SafeLoader):
        def __init__(self, stream):
            super().__init__(stream)
            self._kw_aliases = 0
            self._kw_depth = 0
            self._kw_nodes = 0

        def compose_node(self, parent, index):  # type: ignore[override]
            if self.check_event(AliasEvent):
                self._kw_aliases += 1
                if self._kw_aliases > limits.yaml_max_aliases:
                    raise YamlLimitError(f"YAML uses more than {limits.yaml_max_aliases} aliases.")
            self._kw_depth += 1
            self._kw_nodes += 1
            if self._kw_depth > limits.yaml_max_depth:
                raise YamlLimitError(f"YAML nesting deeper than {limits.yaml_max_depth} levels.")
            if self._kw_nodes > limits.yaml_max_nodes:
                raise YamlLimitError("YAML document has too many nodes.")
            try:
                return Composer.compose_node(self, parent, index)
            finally:
                self._kw_depth -= 1

    return LimitedLoader


def compose_documents(text: str, limits: ScanLimits = DEFAULT_LIMITS) -> list[Node]:
    loader = _make_loader(limits)(text)
    docs: list[Node] = []
    try:
        while loader.check_node():
            node = loader.get_node()
            if node is not None:
                docs.append(node)
            if len(docs) > 32:
                raise YamlLimitError("Too many YAML documents in one file.")
    finally:
        loader.dispose()
    return docs


def line_of(node: Node) -> int:
    return node.start_mark.line + 1


def scalar(node: Node | None) -> str | None:
    if isinstance(node, ScalarNode):
        return str(node.value)
    return None


def items(node: Node | None, _depth: int = 0) -> Iterator[tuple[str, Node, Node]]:
    """Mapping items with YAML merge keys (``<<``) expanded."""
    if not isinstance(node, MappingNode) or _depth > 8:
        return
    for k, v in node.value:
        key = scalar(k)
        if key == "<<":
            targets = v.value if isinstance(v, SequenceNode) else [v]
            for t in targets:
                yield from items(t, _depth + 1)
            continue
        if key is not None:
            yield key, k, v


def own_keys(node: Node | None) -> set[int]:
    """ids of the key nodes written directly in this mapping, not merged in with ``<<``."""
    return {id(k) for k, _v in node.value} if isinstance(node, MappingNode) else set()


def get(node: Node | None, key: str) -> Node | None:
    found = None
    for k, _kn, v in items(node):
        if k == key:
            found = v  # last wins, like YAML semantics with overrides
    return found


def seq(node: Node | None) -> list[Node]:
    return list(node.value) if isinstance(node, SequenceNode) else []


def is_map(node: Node | None) -> bool:
    return isinstance(node, MappingNode)


def walk_scalars(node: Node | None, _depth: int = 0, _seen: set[int] | None = None) -> Iterator[ScalarNode]:
    """Every scalar under ``node``. Aliased (shared) nodes are visited once, so
    a document that reuses anchors cannot fan out into exponential work."""
    if _seen is None:
        _seen = set()
    if node is None or _depth > 64:
        return
    if isinstance(node, ScalarNode):
        yield node
        return
    if id(node) in _seen:
        return
    _seen.add(id(node))
    if isinstance(node, SequenceNode):
        for c in node.value:
            yield from walk_scalars(c, _depth + 1, _seen)
    elif isinstance(node, MappingNode):
        for k, v in node.value:
            yield from walk_scalars(k, _depth + 1, _seen)
            yield from walk_scalars(v, _depth + 1, _seen)


def scalar_lines(node: ScalarNode) -> list[tuple[int, str]]:
    """Split a (possibly block) scalar into (line_number, text) pairs.

    For block scalars (``|`` / ``>``) the content starts on the line after the
    indicator; for plain/quoted scalars it starts at the mark.
    """
    start = node.start_mark.line + 1
    style = node.style
    if style in ("|", ">"):
        start += 1
    parts = str(node.value).split("\n")
    return [(start + i, p) for i, p in enumerate(parts)]


def safe_error_message(exc: Exception) -> tuple[str, int]:
    """Readable parse error without echoing file content."""
    if isinstance(exc, YamlLimitError):
        return str(exc), 0
    mark = getattr(exc, "problem_mark", None)
    line = mark.line + 1 if mark is not None else 0
    problem = getattr(exc, "problem", None) or "invalid YAML"
    return f"YAML syntax error: {problem}.", line
