"""Personal use of a pinned TejHQ public bulk release. Read raw prices only."""

from datetime import date

import duckdb
import httpx
from scripts.private_equity_fit import forward_adjust
from scripts.private_tejhq import ROOT

REV = "8b4159592443c6773da8aa602d93e8ba9bf046a6"
HELD = (
    "COALINDIA",
    "DMART",
    "TRENT",
    "DIXON",
    "PERSISTENT",
    "NAUKRI",
    "HDFCLIFE",
    "SBILIFE",
    "INDIGO",
    "NYKAA",
    "ETERNAL",
    "ADANIPORTS",
    "JIOFIN",
    "SWIGGY",
    "TATACONSUM",
    "POLYCAB",
    "HAL",
    "IRCTC",
)
END = date(2026, 10, 30)
N = 84


def acquire(ex, year, tree, offline):
    folder = ROOT / "sector_v8" / REV / tree
    folder.mkdir(exist_ok=True, parents=True)
    out = folder / f"{ex}_{year}.parquet"
    if not out.exists():
        if offline:
            raise FileNotFoundError(out)
        url = f"https://huggingface.co/datasets/tejhq/indian-markets/resolve/{REV}/{tree}/{out.name}"
        r = httpx.get(url, follow_redirects=True, timeout=110)
        if not r.content.startswith(b"PAR1"):
            raise ValueError(f"Invalid data for {out.name}: HTTP {r.status_code}")
        tmp = out.with_suffix(".tmp")
        tmp.write_bytes(r.content)
        tmp.replace(out)
    return out


def holdout(ex, calendar, excluded, offline, symbols=HELD):
    days = calendar[-(252 + max(120, N + 2)) :]
    if days[-1] != END or len(days) != 252 + max(120, N + 2):
        raise ValueError("Missing reference dates")
    bars = {s: [] for s in symbols}
    actions = {s: [] for s in symbols}
    for tree in ["prices_adjusted", "actions"]:
        files = [str(acquire(ex.lower(), year, tree, offline)) for year in range(days[0].year, END.year + 1)]
        with duckdb.connect() as db:
            db.read_parquet(files).create_view("src")
            if tree == "prices_adjusted":
                query = """select symbol,date as bar_date,open,high,low,close,volume from src
                         where symbol in (select unnest(?)) and date between ? and ?
                         and (?='BSE' or series='EQ') order by symbol,date"""
                cur = db.execute(query, [list(symbols), days[0], END, ex])
                target = bars
            else:
                cur = db.execute(
                    "select * from src where symbol in (select unnest(?)) and type in ('bonus','split')",
                    [list(symbols)],
                )
                target = actions
            fields = [f[0] for f in cur.description]
            for vals in cur.fetchall():
                row = {k: v for k, v in zip(fields, vals, strict=True) if v is not None}
                if tree == "actions":
                    row["ex_date"] = str(row["ex_date"])
                target[row["symbol"]].append(row)
    result = {}
    for name, history in bars.items():
        try:
            if [b["bar_date"] for b in history] != days:
                raise ValueError("Calendar mismatch")
            for b in history:
                if not (
                    0 < b["low"] <= min(b["open"], b["close"]) <= max(b["open"], b["close"]) <= b["high"]
                    and b["volume"] >= 0
                ):
                    raise ValueError("Invalid OHLCV")
            result[name], _ = forward_adjust(history, actions[name], ex, name)
        except (ValueError, KeyError, ZeroDivisionError) as exc:
            excluded[ex + "-" + name] = str(exc)
    return result
