"""Render the profile README cards into dist/ and refresh the README's text sections.

Usage: GH_TOKEN=... python scripts/generate.py [out_dir]
Each data source is isolated: if one feed fails, its card is skipped and the previous render stays live.
"""
import json
import sys
import traceback
from pathlib import Path
from zoneinfo import ZoneInfo

import cards
import data
import theme

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist"
HKT = ZoneInfo("Asia/Hong_Kong")
NOW = data.NOW

HIDDEN = {data.USER, "JChart-Security"}
PROFILE = dict(
    name="BILL CHAN",
    role="QUANT DEVELOPER · HONG KONG",
    rows=[("EDGE", "Market microstructure: HK, A-shares & crypto"),
          ("BUILD", "Trading infra: tick capture -> backtest -> live"),
          ("NOW", "Shipping a local-first order-flow terminal"),
          ("PLAY", "Browser worlds: a neon city, a sakura valley"),
          ("EDU", "MSc Computing, Imperial · arXiv 2203.08144"),
          ("TALK", "Quant dev & trading roles · fintech / Web3")],
    rows_m=[("EDGE", "HK, A-shares & crypto microstructure"),
            ("NOW", "A local-first order-flow terminal"),
            ("PLAY", "Browser worlds, neon and sakura"),
            ("TALK", "Quant dev & trading roles")],
)
WORK = {
    "futu_algo": dict(tag="TRADE REVIEW", pitch="Did your trading beat doing nothing?",
                      zh="你這一年的買賣，比什麼都不動多賺了還是少賺了", m=["Did your trading", "beat doing nothing?"]),
    "flyprint": dict(tag="LIVE APP", pitch="Every flight you've taken, on one globe",
                     zh="把飛過的每一段航線，放上同一顆地球", m=["Every flight", "on one globe"]),
    "sakura-fantasy": dict(tag="WEBGL", short="sakura", pitch="A boat through a Japanese valley, in four seasons",
                           zh="在瀏覽器裡泛舟日本河谷，四季與晨昏隨時切換", m=["A river valley,", "four seasons"]),
    "neon-zenith": dict(tag="WEBGPU", pitch="Fly a rain-soaked neon city in the browser",
                        zh="在瀏覽器裡飛越雨夜的霓虹都市", m=["Fly a neon city", "in the rain"]),
}
# Header banners embedded at the top of each project's README (referenced from the output branch).
BANNERS = {
    "futu_tick_downloader": dict(kicker="TRADING INFRA · 1 OF 3", visual="ticks",
                                 pitch="24/7 HK tick capture into SQLite WAL",
                                 zh="港股逐筆行情採集：佇列、批次寫入、品質報告與日終歸檔",
                                 tags=["FUTU OPEND", "SQLITE WAL", "SYSTEMD", "TELEGRAM OPS"]),
    "strategy_powerbacktest": dict(kicker="TRADING INFRA · 2 OF 3", visual="pipeline",
                                   pitch="Bar-by-bar backtesting on Futu data",
                                   zh="逐根 K 線回測：佣金與每手股數，完整風險指標",
                                   tags=["BAR-BY-BAR", "COST-AWARE", "RISK METRICS"],
                                   steps=[("DATA", ["Futu OpenAPI", "1m to 1d bars", "SQLite cache"]),
                                          ("SIGNAL", ["MACD, MA cross", "BaseStrategy", "warm-up aware"]),
                                          ("REPORT", ["Sharpe, Sortino", "max DD, VaR", "win rate, PF"])],
                                   caption="BARS -> STRATEGY -> FILLS WITH COMMISSION -> METRICS"),
    "futu_algo": dict(kicker="TRADING INFRA · 3 OF 3", visual="stars",
                      pitch="What a strategy keeps after Hong Kong costs",
                      zh="在港股用真錢之前，先看策略扣完印花稅、佣金和滑點還剩多少",
                      tags=["HK EQUITIES", "STAMP DUTY", "STRATEGY BOARD"]),
    "DeepTrust": dict(kicker="RESEARCH · ARXIV 2203.08144", visual="pipeline",
                      pitch="Explaining extreme pricing anomalies",
                      zh="以可信的金融知識檢索解釋極端價格異動",
                      tags=["NLP", "FINBERT", "RELIABILITY", "ARXIV"],
                      steps=[("DETECT", ["price anomaly", "Refinitiv Eikon", "event window"]),
                             ("RETRIEVE", ["Twitter stream", "query expansion", "relevance rank"]),
                             ("VERIFY", ["argument mining", "GPT-text traces", "subjectivity"])],
                      caption="ANOMALY -> RETRIEVAL -> RELIABILITY ASSESSMENT",
                      footer="PAPER · ARXIV.ORG/ABS/2203.08144 · Q-FIN.ST, CS.CL, CS.LG"),
}

# (yahoo symbol, label, shown in risk monitor)
TAPE = [("BTC-USD", "BTC", True), ("ETH-USD", "ETH", True), ("SOL-USD", "SOL", True), ("^GSPC", "SPX", True),
        ("^NDX", "NDX", True), ("^HSI", "HSI", True), ("GC=F", "GOLD", True), ("^TNX", "US10Y", False), ("CNH=X", "USDCNH", False)]
CRYPTO = {"BTC", "ETH", "SOL"}
STACK = ["PYTHON", "C++", "TYPESCRIPT", "SQL", "SOLIDITY"]
PERPS = ["BTC", "ETH", "SOL", "HYPE", "XRP"]


def ago(ts):
    days = (NOW - ts).days
    if days < 1:
        return "today"
    if days < 30:
        return f"{days}d ago"
    if days < 365:
        return f"{days // 30}mo ago"
    return f"{days // 365}y ago"


def streak(days):
    counts = [c for _, c in days]
    i = len(counts) - 1
    if counts and counts[i] == 0:
        i -= 1
    n = 0
    while i >= 0 and counts[i]:
        n, i = n + 1, i - 1
    return n


def sessions(now):
    hk, ny = now.astimezone(HKT), now.astimezone(ZoneInfo("America/New_York"))
    hm = hk.hour * 60 + hk.minute
    if hk.weekday() >= 5 or not 570 <= hm < 960:
        hkex = "CLOSED"
    else:
        hkex = "LUNCH" if 720 <= hm < 780 else "OPEN"
    nm = ny.hour * 60 + ny.minute
    nyse = "OPEN" if ny.weekday() < 5 and 570 <= nm < 960 else "CLOSED"
    return [("HKEX", hkex), ("NYSE", nyse), ("CRYPTO", "24/7")]


def session_focus(sess, now):
    """Which instruments lead the tape, and how the LAB strip describes the moment."""
    state = dict(sess)
    if state["HKEX"] in ("OPEN", "LUNCH"):
        return {"HSI", "USDCNH"}, "HONG KONG SESSION LIVE"
    if state["NYSE"] == "OPEN":
        return {"SPX", "NDX", "US10Y", "GOLD"}, "US SESSION LIVE"
    if now.astimezone(HKT).weekday() >= 5 and now.astimezone(ZoneInfo("America/New_York")).weekday() >= 5:
        return CRYPTO, "WEEKEND · CRYPTO TRADES 24/7"
    return CRYPTO, "CASH MARKETS CLOSED · CRYPTO 24/7"


def write(name, svg):
    (OUT / f"{name}.svg").write_text(svg)
    print(f"wrote {name}.svg ({len(svg) // 1024} KB)")


def guarded(label, fn, *args):
    try:
        return fn(*args)
    except Exception:
        print(f"[{label}] failed, keeping previous render", file=sys.stderr)
        traceback.print_exc()
        return None


def github_cards():
    user, repos = data.fetch_profile()
    days = data.fetch_calendar(user["createdAt"])
    year = [c for _, c in days[-365:]]
    by_name = {r["name"]: r for r in repos}
    return user, repos, days, year, by_name


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # last render's values, restored with the output branch; anything that moved since then flashes once
    state = OUT / "state.json"
    if state.exists():
        theme.PREV.update(json.loads(state.read_text()))
    stamp = NOW.astimezone(HKT).strftime("%d %b %H:%M HKT").upper()

    gh = guarded("github", github_cards)
    coin = guarded("coin", data.fetch_coin)
    series = {}
    for symbol, short, _ in TAPE:
        s = guarded(f"yahoo {symbol}", data.fetch_chart, symbol)
        if s and len(s) >= 2:
            series[short] = s

    sess = sessions(NOW)
    lead, lab_status = session_focus(sess, NOW)

    # hero: needs GitHub; the tape degrades to GitHub stats alone if every market feed is down
    if gh:
        user, repos, days, year, by_name = gh
        tape = []
        for _, short, _ in sorted(TAPE, key=lambda t: t[1] not in lead):
            if short in series:
                vals = list(series[short].values())
                last = vals[-1]
                tape.append((short, f"{last:.2f}%" if short == "US10Y" else fmt(last, short), (last / vals[-2] - 1) * 100, short in lead))
        starred = {r["name"]: guarded(f"stars {r['name']}", data.fetch_stars, r["name"]) or [] for r in repos if r["stargazerCount"]}
        allst = sorted(s for v in starred.values() for s in v)
        n_days = (NOW.date() - allst[0].date()).days + 1
        daily = [0] * n_days
        for s in allst:
            daily[(s.date() - allst[0].date()).days] += 1
        tape += [("STARS", f"{len(allst):,}", None, False), ("FORKS", f"{sum(r['forkCount'] for r in repos):,}", None, False),
                 ]
        if coin:
            tape.append(("COIN", f"{coin[0]['n'][-1]:,.0f}", (coin[0]["n"][-1] / 1e6 - 1) * 100, False))
        P = dict(PROFILE, stamp=stamp, sessions=sess, tape=tape, year=daily, q=sum(daily[-90:]), forks=sum(r["forkCount"] for r in repos),
                 since=str(allst[0].year), end=NOW.date().isoformat())
        write("hero", cards.hero(P))
        write("hero-m", cards.hero_m(P))
        if coin:
            write("coin", cards.coin(*coin))
            write("coin-m", cards.coin_m(*coin))
        for s in ("WORK", "COIN", "LAB", "FLOW"):
            write(f"strip-{s.lower()}-m", cards.strip_m(s))
        dated = lambda n: dict(by_name[n], _ago=f"UPDATED {ago(data.parse_ts(by_name[n]['pushedAt'])).upper()}")
        for i, (name, copy) in enumerate(WORK.items()):
            if name in by_name:
                r = dated(name)
                stars = starred.get(name, [])
                write(f"work-{name}-m", cards.work_m(r, copy, i % 2))
                write(f"work-{name}", cards.work_card(r, copy, stars, NOW, i % 2, dur=(19, 23, 31, 37)[i % 4]))
        for name, spec in BANNERS.items():
            if name in by_name:
                write(f"banner-{name}", cards.banner(dated(name), spec, starred.get(name, []), NOW))
        times = guarded("commit times", data.fetch_commit_times, user["id"], repos, HKT)
        if times:
            write("activity", cards.activity(times))
        # the featured projects already have cards above; this panel shows everything else
        featured = {n.lower() for n in WORK}
        visible = sorted((r for r in repos if r["name"] not in HIDDEN and r["name"].lower() not in featured and not r["isArchived"]),
                         key=lambda r: r["pushedAt"], reverse=True)
        write("recent-m", cards.recent_m(visible, lambda r: ago(data.parse_ts(r["pushedAt"]))))
        write("recent", cards.recent(visible, lambda r: ago(data.parse_ts(r["pushedAt"]))))
        stars_total = sum(r["stargazerCount"] for r in repos)
        keys = [("WEB", "Website", "billpwchan.art"),
                ("IN", "LinkedIn", "in/billpwchan"),
                ("MAIL", "Email", "Drop me a line"),
                ("IG", "Instagram", "@billpwchan"),
                ("GH", f"{stars_total:,} stars", f"{user['followers']['totalCount']} followers")]
        for i, (code, title, sub) in enumerate(keys):
            write(f"key-{code.lower()}", cards.keycap(code, title, sub, i, len(keys)))
            write(f"key-{code.lower()}-m", cards.key_m(code, title, i, len(keys)))
        langs = " · ".join(STACK)
        write("strip-coin", cards.strip("COIN", "HEADS: HOLD TENCENT A DAY · TAILS: CASH"))
        write("strip-work", cards.strip("WORK", f"SELECTED PROJECTS · {langs}"))
        write("strip-flow", cards.strip("FLOW", "WHEN I SHIP · WHAT MOVED LAST"))
    write("strip-lab", cards.strip("LAB", f"{lab_status} · YAHOO · DERIBIT · HYPERLIQUID"))

    risk = {short: series[short] for _, short, show in TAPE if show and short in series}
    if len(risk) >= 3:
        guarded("lab-m", lambda: write("lab-m", cards.lab_m(risk, CRYPTO)))
        guarded("risk", lambda: write("risk", cards.risk_monitor(risk, CRYPTO, stamp)))

    vol = {}
    for ccy in ("BTC", "ETH"):
        summ = guarded(f"deribit {ccy}", data.fetch_deribit, ccy)
        if summ:
            vol[ccy] = cards.atm_term_structure(summ, NOW)
    hl = guarded("hyperliquid", data.fetch_hyperliquid) or {}
    perps = {k: hl[k] for k in PERPS if k in hl}
    # always rendered: an empty feed shows an explicit "unavailable" state instead of a broken image
    guarded("derivatives", lambda: write("derivatives", cards.derivatives(vol, perps, stamp)))

    if len(risk) >= 3:
        def render_regime():
            rows, syms, M, _ = cards.risk_stats(risk, CRYPTO)
            term = vol.get("BTC", (None,))[0]
            funding = float(perps["BTC"]["funding"]) * 24 * 365 * 100 if "BTC" in perps else None
            write("regime", cards.regime(rows, syms, M, CRYPTO, term, funding))
        guarded("regime", render_regime)

    read = lambda n: (OUT / f"{n}.svg").read_text()
    guarded("lab", lambda: write("lab", cards.stack([read("regime"), read("risk"), read("derivatives")], "Market regime, cross-asset risk and crypto derivatives")))
    guarded("flow", lambda: write("flow", cards.stack([read("strip-flow"), read("activity")], "Section 5: commit volume by hour and weekday")))
    # keep last known values for feeds that failed this run, so their next success compares against something real
    state.write_text(json.dumps({**theme.PREV, **theme.CURR}, sort_keys=True, indent=0))


def fmt(v, short):
    if short == "USDCNH":
        return f"{v:.4f}"
    return f"{v:,.0f}" if v >= 10000 else f"{v:,.2f}"


if __name__ == "__main__":
    main()
