from services.kb.src.search import rrf


def test_rrf_rewards_agreement():
    assert rrf(["a", "b", "c"], ["c", "a", "d"])[:2] == ["a", "c"]


def test_rrf_handles_empty():
    assert rrf([], ["x"]) == ["x"]
