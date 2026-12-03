from app.dataset import default_dataset
from app.embeddings import fixture_vector
from app.graph_extract import Gazetteer, extract_edges


def gazetteer() -> Gazetteer:
    return Gazetteer(default_dataset())


def test_gazetteer_prefers_longest_alias_and_canonical_names():
    mentions = gazetteer().mentions(
        "Pelican Semiconductors supplies Veldt Robotics; Pelican is in Oslo."
    )
    assert [m.entity for m in mentions] == [
        "Pelican Semiconductors",
        "Veldt Robotics",
        "Pelican Semiconductors",
        "Oslo",
    ]


def test_gazetteer_does_not_match_inside_words():
    assert gazetteer().entities_in("Corvinus is not a company here") == set()


def test_residual_blanks_entities_so_only_the_relation_terms_remain():
    residual = gazetteer().residual("Which company acquired the supplier of Veldt Robotics?")
    assert "Veldt" not in residual and "acquired" in residual


def test_relation_extraction_uses_nearest_subject_and_object():
    gaz = gazetteer()
    edges = extract_edges("Corvin Dynamics acquired Pelican Semiconductors in 2024.", gaz)
    assert [(e.subject, e.predicate, e.obj) for e in edges] == [
        ("Corvin Dynamics", "ACQUIRED", "Pelican Semiconductors")
    ]
    edges = extract_edges("Dana Okafor is the chief financial officer of Veldt Robotics.", gaz)
    assert [(e.subject, e.predicate, e.obj) for e in edges] == [
        ("Dana Okafor", "CFO_OF", "Veldt Robotics")
    ]
    edges = extract_edges("Harrow Logistics is a subsidiary of Ondine Energy.", gaz)
    assert [(e.predicate) for e in edges] == ["SUBSIDIARY_OF"]


def test_no_edge_without_entities_on_both_sides():
    assert extract_edges("Ilex Materials supplies more than expected.", gazetteer()) == []
    assert extract_edges("Revenue is not published.", gazetteer()) == []


def test_fixture_embedding_is_deterministic_normalised_and_lexical():
    first = fixture_vector("Veldt Robotics is headquartered in Lyon.", 384)
    second = fixture_vector("Veldt Robotics is headquartered in Lyon.", 384)
    assert first == second
    assert len(first) == 384
    assert abs(sum(v * v for v in first) - 1.0) < 1e-9
    near = fixture_vector("Where is Veldt Robotics headquartered?", 384)
    far = fixture_vector("Financial results are not published.", 384)
    assert sum(a * b for a, b in zip(first, near, strict=True)) > sum(
        a * b for a, b in zip(first, far, strict=True)
    )
