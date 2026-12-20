"""Private cross-stock transfer experiment. No app or trading connection."""
from scripts.private_tejhq import SYMBOLS,fetch

TRAIN=(*SYMBOLS,"ICICIBANK","AXISBANK","KOTAKBANK","LT","HINDUNILVR","SUNPHARMA","WIPRO",
       "BHARTIARTL","MARUTI","TATASTEEL","ONGC","NTPC","TITAN","ASIANPAINT","CIPLA")
BLIND=("SBIN","HCLTECH","DRREDDY","M&M","POWERGRID","JSWSTEEL","ULTRACEMCO","NESTLEIND","BPCL","TATAMOTORS")
MANIFEST="expanded.json"


def acquire():
    fetch(TRAIN+BLIND,MANIFEST)


def eligible(panels,exclusions):
    clean={}
    for ex,panel in panels.items():
        reference=[b["bar_date"] for b in panel["INFY"]]
        clean[ex]={}
        for symbol,bars in panel.items():
            if [b["bar_date"] for b in bars]!=reference:
                exclusions[ex+"-"+symbol]="Nonmatching trading calendar"
            else:
                clean[ex][symbol]=bars
        if not set(SYMBOLS)<=set(clean[ex]):
            raise ValueError("Control universe incomplete")
    return clean


def run():
    import hashlib
    from app.ml.stock_transfer import evaluate
    from scripts.private_equity_fit import load_panels,save
    from scripts.private_tejhq import ROOT

    exclusions={}
    panels,coverage=load_panels(ROOT,TRAIN+BLIND,MANIFEST,exclusions)
    panels=eligible(panels,exclusions)
    reports={}
    for ex,panel in panels.items():
        fit={s:panel[s] for s in TRAIN if s in panel}
        blind={s:panel[s] for s in BLIND if s in panel}
        if len(fit)<=len(SYMBOLS) or len(blind)<3:
            raise ValueError("Insufficient eligible stocks")
        reports[ex]=evaluate(fit,blind,SYMBOLS,ex)
    digest=hashlib.sha256((ROOT/"raw"/MANIFEST).read_bytes()).hexdigest()
    output=ROOT/"expanded"/digest
    output.mkdir(exist_ok=True,parents=True)
    save(output/"audit.json",{"manifest":digest,"coverage":coverage,"exclusions":exclusions,
        "scope":"personal research only","reports":reports})
    lines=["# Held-out stock evaluation","",
        "Private research only. Data from TejHQ, based on NSE and BSE daily files.",
        "The same reserved issuers are excluded from both training sets. Model coefficients, scaling",
        "and the training base rate are frozen before the first decision. Market dates overlap prior",
        "experiments on other issuers. These are retrospective results on a survivor sample.",
        "","The direction test predicts whether the following close is higher. The separate 21-session",
        "portfolio model forecasts relative returns from the following open. Half the capital is",
        "equally weighted and the rest goes to the top half of stocks. All portfolios rebalance",
        "on the same dates at 10 bps per side, including final liquidation. Returns are cumulative",
        "price returns without dividends. Intraday liquidity and taxes beyond this cost are omitted."]
    for ex,r in reports.items():
        lines+=["",f"## {ex}","",f"From {r['first_fill']} to {r['last_exit']} over {r['sessions']} sessions.",
            "","Training stocks · "+", ".join(r["models"]["expanded"]["symbols"]),
            "","Held-out stocks · "+", ".join(r["test_symbols"]),"",
            "| Model | Accuracy | Brier | Net return | Worst drawdown |",
            "|---|---:|---:|---:|---:|"]
        for name,v in r["results"].items():
            lines.append(f"| {name} | {v['accuracy']:.2%} | {v['brier']:.5f} | {v['net']['return']:.2%} | {v['net']['drawdown']:.2%} |")
        b=r["results"]["expanded"]
        e=r["equal_weight"]
        lines+= [f"| Training base rate | {b['base_accuracy']:.2%} | {b['base_brier']:.5f} | — | — |",
                 f"| Equal weights | — | — | {e['return']:.2%} | {e['drawdown']:.2%} |","",
                 f"The expanded model used {b['blocks']} holding periods. Its gross return was {b['gross']['return']:.2%} and its net return at double costs was {b['double_cost']['return']:.2%}."]
    lines+=["","## Exclusions",""]+[f"- {s} — {reason}" for s,reason in exclusions.items()]
    (output/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print(output,flush=True)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--personal-only",action="store_true",required=True)
    parser.add_argument("--offline",action="store_true")
    args=parser.parse_args()
    if not args.offline:
        acquire()
    run()
