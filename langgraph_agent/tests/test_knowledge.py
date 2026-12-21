import pytest
from rdflib import RDF, Literal, URIRef

from mac_graph.brain import build_prompt
from mac_graph.graph import build_graph
from mac_graph.knowledge import NS, InvalidKnowledge, SiteKnowledge
from mac_graph.state import Element, Observation

from test_graph import CLICK_1, HOME, MOVES, PROOF, FakeBrowser, link, script

A = Observation(url="http://t/a?token=secret", title="A", text="a", elements=[link(1, "Next")])
B = Observation(url="http://t/b", title="B", text="b", elements=[link(1, "Next")])
C = Observation(url="http://t/c", title="C", text="c")


def test_recalls_where_a_control_leads_and_what_lies_beyond():
    k = SiteKnowledge()
    k.learn(A, A.elements[0], B)
    k.learn(B, B.elements[0], C)
    assert k.recall(A) == '"Next" opens "B"\nFurther on: http://t/c'


def test_a_dead_control_is_remembered_until_it_works():
    k = SiteKnowledge()
    k.learn(A, A.elements[0], A)
    assert "did nothing" in k.recall(A)
    k.learn(A, A.elements[0], B)
    assert "did nothing" not in k.recall(A)


def test_survives_a_restart_and_keeps_no_query_text(tmp_path):
    path = tmp_path / "site.ttl"
    k = SiteKnowledge(path)
    k.learn(A, A.elements[0], B)
    k.save()
    assert "secret" not in path.read_text()
    assert SiteKnowledge(path).recall(A) == '"Next" opens "B"'


@pytest.mark.parametrize("fact", [
    (URIRef("http://t/a#x"), RDF.type, NS.Link),                 # a control with no label or page
    (URIRef("http://t/a"), NS.title, Literal("Second title")),   # two titles
    (URIRef("http://t/a"), RDF.type, NS.Button),                 # a page can't be a control
])
def test_facts_that_break_the_rules_are_not_saved(tmp_path, fact):
    k = SiteKnowledge(tmp_path / "site.ttl")
    k.learn(A, A.elements[0], B)
    k.check()
    k.facts.add(fact)
    with pytest.raises(InvalidKnowledge):
        k.save()
    assert not k.path.exists()


async def test_the_graph_learns_as_it_goes_and_tells_the_model_next_time():
    k, told = SiteKnowledge(), []

    async def go():
        steps = script(CLICK_1, PROOF)

        async def brain(state):
            told.append(build_prompt(state))
            return await steps(state)

        return await build_graph(FakeBrowser(moves=MOVES), brain, knowledge=k).ainvoke(
            {"goal": "g", "url": HOME.url}, {"configurable": {"thread_id": "t"}})

    assert (await go())["status"] == "done"
    assert (await go())["status"] == "done"
    assert "EARLIER VISITS" not in told[0]
    assert '"Contact" opens "Contact"' in told[2]


def test_an_unlabelled_control_is_skipped():
    k = SiteKnowledge()
    k.learn(A, Element(index=1, tag="a", label="", x=0, y=0), B)
    assert len(k.facts) == 0
