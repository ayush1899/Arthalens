from datetime import date

import pytest
from scripts.private_equity_fit import forward_adjust, load_panels


def bars():
    return [
        dict.fromkeys(["open", "high", "low", "close"], price) | {"bar_date": date(2024, 1, i), "volume": vol}
        for i, (price, vol) in enumerate([(100, 10), (50, 20), (25, 40)], 1)
    ]


def test_split_and_bonus_forward_only():
    original = bars()
    events = [
        {"exchange": "NSE", "symbol": "ABC", "ex_date": "2024-01-02", "type": "bonus", "ratio_num": 1, "ratio_den": 1},
        {
            "exchange": "NSE",
            "symbol": "ABC",
            "ex_date": "2024-01-03",
            "type": "split",
            "face_value_from": 10,
            "face_value_to": 5,
        },
    ]
    adjusted, changes = forward_adjust(original, events, "NSE", "ABC")
    assert len(changes) == 2
    assert [b["close"] for b in adjusted] == [100, 100, 100]
    assert [b["volume"] for b in adjusted] == [10, 10, 10]
    assert original[-1]["close"] == 25
    with pytest.raises(ValueError, match="jump"):
        forward_adjust(original, events, "BSE", "ABC")
    with pytest.raises(ValueError, match="Ambiguous"):
        forward_adjust(original, events + events, "NSE", "ABC")


def test_wrong_scope(tmp_path):
    folder = tmp_path / "raw"
    folder.mkdir()
    (folder / "manifest.json").write_text('{"terms":"other","scope":"commercial"}')
    with pytest.raises(ValueError, match="scope"):
        load_panels(tmp_path)
