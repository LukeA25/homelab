from app.local_rank import Index


def test_rank_and_revision():
    index = Index([dict(id="a",revision=1,text="Indigo drone",topics=["robotics"]),
                   dict(id="b",revision=2,text="Weekend build",topics=["robotics"])])
    assert index.rank("Indigo",{})[0][1] == "a"
    assert index.rank("weekend",{"b":2})[0][1] == "a"
    assert index.rank("weekend",{"a":1,"b":1})[0][1] == "b"
    assert not index.rank("turn lights on",{})
    assert not index.rank("geometry",{})
