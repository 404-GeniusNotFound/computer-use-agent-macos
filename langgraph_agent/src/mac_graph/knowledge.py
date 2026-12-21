"""A knowledge graph of the sites the agent has used.

It stores only facts the verify node confirmed: which control opened which page,
and which controls did nothing. Facts are RDF, described by an OWL ontology,
checked with SHACL before saving, and read back with SPARQL.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote, urldefrag

from pyshacl import validate
from rdflib import RDF, Graph, Literal, Namespace, URIRef

from .state import Element, Observation

ONTOLOGY = Path(__file__).with_name("ontology.ttl")
NS = Namespace("https://github.com/404-GeniusNotFound/computer-use-agent-macos/langgraph_agent/ontology#")
KINDS = {"a": NS.Link, "button": NS.Button, "input": NS.Field, "textarea": NS.Field, "select": NS.Field}

ROUTES = """
SELECT ?label ?title ?next WHERE {
  ?page :hasControl ?control . ?control :label ?label ; :leadsTo ?next .
  OPTIONAL { ?next :title ?title }
} ORDER BY ?label ?next"""

# Pages that can be reached in more than one click.
FURTHER = """
SELECT DISTINCT ?far WHERE {
  ?page (:hasControl/:leadsTo)+ ?far .
  FILTER NOT EXISTS { ?page :hasControl/:leadsTo ?far }
  FILTER (?far != ?page)
} ORDER BY ?far"""

DEAD = "SELECT ?label WHERE { ?page :hasControl ?c . ?c :hadNoEffect true ; :label ?label } ORDER BY ?label"


class InvalidKnowledge(ValueError):
    pass


def page_iri(url: str) -> URIRef:
    """The address without its query or fragment, which can hold search words or private tokens."""
    return URIRef(quote(urldefrag(url)[0].split("?")[0], safe=":/%"))


class SiteKnowledge:
    def __init__(self, path: Path | None = None):
        self.path = path
        self.ontology = Graph().parse(ONTOLOGY)
        self.facts = Graph()
        self.facts.bind("", NS)
        if path and path.exists():
            self.facts.parse(path, format="turtle")

    def _page(self, seen: Observation) -> URIRef:
        page = page_iri(seen.url)
        self.facts.add((page, RDF.type, NS.Page))
        self.facts.set((page, NS.title, Literal(seen.title)))
        return page

    def learn(self, before: Observation, used: Element, after: Observation) -> None:
        """Record what clicking `used` did. Typed text is never stored."""
        if not used.label:
            return
        page = self._page(before)
        control = URIRef(f"{page}#{used.tag}-{quote(used.label, safe='')}")
        self.facts.add((control, RDF.type, KINDS.get(used.tag, NS.Control)))
        self.facts.set((control, NS.label, Literal(used.label)))
        self.facts.add((page, NS.hasControl, control))
        if page_iri(after.url) != page:
            self.facts.add((control, NS.leadsTo, self._page(after)))
        no_effect = (after.url, after.text, after.elements) == (before.url, before.text, before.elements)
        self.facts.remove((control, NS.hadNoEffect, None))
        if no_effect:
            self.facts.add((control, NS.hadNoEffect, Literal(True)))

    def recall(self, seen: Observation) -> str:
        """What is known from this page, as short lines for the model."""
        bind, ns = {"page": page_iri(seen.url)}, {"": NS}
        lines = [f'"{r.label}" opens "{r.title or r.next}"' for r in self.facts.query(ROUTES, initNs=ns, initBindings=bind)]
        lines += [f"Further on: {r.far}" for r in self.facts.query(FURTHER, initNs=ns, initBindings=bind)]
        lines += [f'"{r.label}" did nothing last time' for r in self.facts.query(DEAD, initNs=ns, initBindings=bind)]
        return "\n".join(lines[:15])

    def check(self) -> None:
        ok, _, report = validate(self.facts, shacl_graph=self.ontology, ont_graph=self.ontology, inference="rdfs")
        clash = next((s for s in self.facts.subjects(RDF.type, NS.Page)
                      if any((s, RDF.type, kind) in self.facts for kind in {*KINDS.values(), NS.Control})), None)
        if not ok or clash:
            raise InvalidKnowledge(report if not ok else f"{clash} is both a page and a control")

    def save(self) -> None:
        if self.path is None:
            return
        self.check()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        draft = self.path.with_suffix(".tmp")
        self.facts.serialize(draft, format="turtle")
        draft.replace(self.path)
