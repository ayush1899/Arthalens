from datetime import UTC, date, datetime

import pytest
from app.core.config import DataMode, settings
from app.services.intelligence import coverage, ingest, participant_events, snapshot


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_mode", DataMode.DEMO)


def fact(kind, value, day=1, publication=1, **kwargs):
    return {
        "kind": kind,
        "metric": kind,
        "value": value,
        "unit": "INR",
        "source": "test",
        "security_id": "stock",
        "effective": date(2025, 1, day),
        "published": datetime(2025, 1, publication, tzinfo=UTC),
        **kwargs,
    }


def at(day):
    return snapshot("ABC", datetime(2025, 1, day, tzinfo=UTC))


def test_vintages():
    events = [
        fact("security", 1, symbol="ABC"),
        fact("fundamentals", 30, publication=2),
        fact("fundamentals", 25, publication=3),
        fact("membership", 1),
        fact("membership", 0, day=3),
        fact("actions", 2, day=2, metric="split"),
        fact("security", 0, day=4, symbol="ABC"),
    ]
    assert ingest(events) == 7
    assert ingest(events) == 0
    assert at(1)["share_factor"] == 1 and not at(1)["fundamentals"]
    assert at(2)["share_factor"] == 2 and at(2)["membership"]
    assert at(2)["fundamentals"][0]["value"] == 30
    assert at(3)["fundamentals"][0]["value"] == 25 and not at(3)["membership"]
    assert not at(4)["security"] and not at(4)["actions"]


def test_conflict_rolls_back(monkeypatch):
    event = fact("macro", 10, security_id="MARKET")
    ingest([event])
    with pytest.raises(ValueError):
        ingest([fact("ownership", 10), dict(event, value=99)])
    assert coverage()["counts"] == {"macro": 1}
    monkeypatch.setattr(settings, "data_mode", DataMode.LIVE)
    assert not coverage()["counts"]


def test_positioning():
    report = "Client Type,Future Index Long,Future Index Short,Future Stock Long,Future Stock Short\nFII,10,15,20,10"
    events = list(participant_events(report, date(2025, 1, 1), datetime(2025, 1, 2, tzinfo=UTC), "test"))
    contract = {"expiry": date(2025, 1, 4), "spot": 100}
    ingest(
        [
            *events,
            fact("security", 1, symbol="ABC"),
            fact("futures", 102, oi=10, **contract),
            fact("futures", 103, day=2, oi=15, **contract),
        ]
    )
    assert not at(1)["institutional"]
    assert sorted(e["value"] for e in at(2)["institutional"]) == [-5, 10]
    assert at(2)["futures"][0]["positioning_inference"] == "long buildup"
    assert not at(5)["futures"]


def test_constituent_removal():
    from app.services.intelligence import index_events

    header = "ISIN Code,Series,Symbol,Industry\n"
    for day, symbol in enumerate(["ABC", "DEF"], start=1):
        events = list(
            index_events(header + f"IN000000000{day},EQ,{symbol},Sector", datetime(2025, 1, day, tzinfo=UTC), "test")
        )
        ingest(events, complete_index=True)
    assert at(1)["membership"]
    assert not at(2)["membership"]
    assert at(2)["security"]


def test_index_rotation_respects_availability():
    from app.services.intelligence import index_closes

    text = "Index Name,Index Date,Closing Index Value\n"
    for day in range(1, 22):
        for name, price in (("Nifty IT", 99 + day), ("Nifty 50", 100), ("India VIX", 15)):
            text += f"{name},{day:02}-01-2025,{price}\n"
    ingest(list(index_closes(text, datetime(2025, 1, 22, tzinfo=UTC), "example")))
    assert not at(21)["sector_rotation"]
    assert at(22)["sector_rotation"][0]["value"] == 20
    assert len(at(22)["macro"]) == 3
