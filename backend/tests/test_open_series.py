from datetime import date

import pytest
from app.ml.open_training import features
from app.services import open_series


def test_monthly_metadata_and_gap():
    header = "REF_AREA,FREQ,MEASURE,UNIT_MEASURE,BASE_PER,OBS_STATUS,UNIT_MULT,METHODOLOGY,TIME_PERIOD,OBS_VALUE\n"
    text = header + "IND,M,SHARE,IX,2015,A,0,N,2020-01,12\nIND,M,SHARE,IX,2015,A,0,N,2020-02,13"

    def read(s):
        return open_series.parse("india_shares", s.encode(), date(2021, 1, 1))

    assert read(text) == [("2020-01", 12), ("2020-02", 13)]
    for invalid in (text.replace("2020-02", "2020-03"), text.replace("IND", "USA"), text.replace(",13", ",nan")):
        with pytest.raises(ValueError):
            read(invalid)


def test_fed_nontrading_days():
    text = "Rates in Indian rupees per U.S. dollar"
    for day, value in enumerate(["43.1", "ND", "43.3"], 3):
        text += f'<th id="x">{day}-JAN-00</th><td headers="x">{value}</td>'
    series = open_series.parse("usd_inr", text.encode(), date(2021, 1, 1))
    assert series == [("2000-01-03", 43.1), ("2000-01-05", 43.3)]


def test_no_future_input():
    series = [(i, 50 + i) for i in range(100)]
    assert features(series[:70]).rows == features(series).rows[:46]


def test_report_authentication(client, auth_headers, monkeypatch, tmp_path):
    monkeypatch.setattr(open_series, "ROOT", tmp_path)
    path = "/api/intelligence/open-research"
    assert client.get(path).status_code == 401
    headers = auth_headers()
    assert client.get(path, headers=headers).json() == {}
    (tmp_path / "audited.json").write_text('{"usd_inr":{"observations":12}}')
    assert client.get(path, headers=headers).json()["usd_inr"]["observations"] == 12
