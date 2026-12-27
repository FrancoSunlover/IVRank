import json
import os
from datetime import datetime, timezone
import yfinance as yf

TICKERS = ["MU", "NVDA", "SPY", "AAPL", "TSLA", "META", "PLTR"]
DATA_FILE = "data.json"

def get_30d_iv(symbol):
    tk = yf.Ticker(symbol)
    exps = tk.options
    if not exps:
        return None

    # Find expiration closest to 30 days out
    today = datetime.now(timezone.utc).date()
    target_exp = min(
        exps,
        key=lambda d: abs((datetime.strptime(d, "%Y-%m-%d").date() - today).days - 30)
    )

    hist = tk.history(period="1d")
    if hist.empty:
        return None
    spot = float(hist["Close"].iloc[-1])

    chain = tk.option_chain(target_exp)
    calls = chain.calls
    puts = chain.puts

    if calls.empty or puts.empty:
        return None

    # Grab nearest ATM call and put
    atm_call = calls.iloc[(calls["strike"] - spot).abs().argsort()[:1]]
    atm_put = puts.iloc[(puts["strike"] - spot).abs().argsort()[:1]]

    c_iv = float(atm_call["impliedVolatility"].iloc[0]) * 100
    p_iv = float(atm_put["impliedVolatility"].iloc[0]) * 100

    # Filter out bad zero prints
    valid = [v for v in (c_iv, p_iv) if 1.0 < v < 400.0]
    if not valid:
        return None
    return round(sum(valid) / len(valid), 2)

def main():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            data = json.load(f)
    else:
        data = {}

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for sym in TICKERS:
        iv = get_30d_iv(sym)
        if iv is None:
            print(f"Skipping {sym}: no valid IV returned")
            continue

        entry = data.get(sym, {"history": [], "seed_high": None, "seed_low": None})
        # Update or append today's value
        history = [h for h in entry["history"] if h["date"] != today_str]
        history.append({"date": today_str, "iv": iv})
        # Keep last 252 trading days
        history = history[-252:]

        ivs = [h["iv"] for h in history]
        high_52w = max(ivs + ([entry["seed_high"]] if entry.get("seed_high") else []))
        low_52w = min(ivs + ([entry["seed_low"]] if entry.get("seed_low") else []))

        iv_rank = 0.0 if high_52w == low_52w else round((iv - low_52w) / (high_52w - low_52w) * 100, 1)
        iv_pct = round(sum(1 for x in ivs if x < iv) / len(ivs) * 100, 1)

        data[sym] = {
            "current_iv": iv,
            "high_52w": round(high_52w, 2),
            "low_52w": round(low_52w, 2),
            "iv_rank": iv_rank,
            "iv_percentile": iv_pct,
            "updated": today_str,
            "seed_high": entry.get("seed_high"),
            "seed_low": entry.get("seed_low"),
            "history": history,
        }
        print(f"{sym}: IV={iv}% | Rank={iv_rank}% | High={high_52w}% | Low={low_52w}%")

    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)

if __name__ == "__main__":
    main()
