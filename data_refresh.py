import logging
import os
import threading
import time
from typing import Dict, Any, Optional, List

from investment_statements import list_account_types, portfolio_snapshot

PORTFOLIO_INTERVAL = int(os.getenv("KENZO_PORTFOLIO_REFRESH_SEC", 300))
CARS_INTERVAL = int(os.getenv("KENZO_CARS_REFRESH_SEC", 3600))

_threads_started = False
_lock = threading.Lock()

_portfolio_cache: Dict[str, Any] = {"data": None, "updated_at": None, "error": None, "error_at": None}
_cars_cache: Dict[str, Any] = {"data": None, "updated_at": None, "error": None, "error_at": None}

logger = logging.getLogger(__name__)


def _aggregate_overall(accounts_payload: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    if not accounts_payload:
        return {"portfolio_value": 0, "cost_basis": 0, "unrealized_gain": 0, "unrealized_gain_pct": None, "holdings": 0}
    total_value = 0.0
    total_cost = 0.0
    holdings = 0
    for payload in accounts_payload.values():
        summary = payload.get("summary", {})
        total_value += summary.get("portfolio_value") or 0
        total_cost += summary.get("cost_basis") or 0
        holdings += summary.get("holdings") or 0
    gain = total_value - total_cost
    gain_pct = (gain / total_cost * 100) if total_cost else None
    return {
        "portfolio_value": round(total_value, 2),
        "cost_basis": round(total_cost, 2),
        "unrealized_gain": round(gain, 2),
        "unrealized_gain_pct": round(gain_pct, 2) if gain_pct is not None else None,
        "holdings": holdings,
    }


def _build_portfolio_payload() -> Dict[str, Any]:
    accounts_payload: Dict[str, Dict[str, Any]] = {}
    alerts: Dict[str, List[str]] = {"risk": [], "opportunity": []}
    for acct in list_account_types():
        snap = portfolio_snapshot(acct)
        if not snap:
            continue
        positions = [
            {
                "symbol": p["symbol"],
                "quantity": p.get("quantity"),
                "avg_cost": p.get("avg_cost"),
                "market_value": p.get("market_value"),
                "currency": p.get("currency", "USD"),
                "cost_basis": p.get("cost_basis"),
                "unrealized_gain": p.get("unrealized_gain"),
                "unrealized_gain_pct": p.get("unrealized_gain_pct"),
                "last_price": p.get("last_price"),
            }
            for p in snap["positions"]
        ]
        accounts_payload[acct] = {"summary": snap["summary"], "positions": positions}
        for pos in positions:
            gain_pct = pos.get("unrealized_gain_pct")
            symbol = pos.get("symbol")
            if gain_pct is None or symbol is None:
                continue
            if gain_pct <= -5:
                alerts["risk"].append(f"{symbol}: down {gain_pct:.1f}%")
            if gain_pct >= 5:
                alerts["opportunity"].append(f"{symbol}: up {gain_pct:.1f}%")
    overall = _aggregate_overall(accounts_payload)
    digest = {
        "summary": [
            f"Total value ${overall['portfolio_value']:,.0f}",
            f"Unrealized gain {overall['unrealized_gain_pct'] or 0:.2f}%",
            f"Holdings {overall['holdings']}",
        ],
        "risk": alerts["risk"][:5],
        "opportunity": alerts["opportunity"][:5],
    }
    return {"overall": overall, "accounts": accounts_payload, "alerts": digest}


def _refresh_portfolio(raise_errors: bool = False) -> bool:
    global _portfolio_cache
    try:
        payload = _build_portfolio_payload()
        with _lock:
            _portfolio_cache = {"data": payload, "updated_at": int(time.time()), "error": None, "error_at": None}
        return True
    except Exception as exc:
        logger.exception("Portfolio refresh failed: %s", exc)
        with _lock:
            _portfolio_cache["error"] = str(exc)
            _portfolio_cache["error_at"] = int(time.time())
        if raise_errors:
            raise
        return False


def _refresh_cars(raise_errors: bool = False) -> bool:
    global _cars_cache
    try:
        ts = int(time.time())
        digest = {
            "overview": f"Digest refreshed at {time.strftime('%Y-%m-%d %H:%M', time.localtime(ts))}",
            "items": [
                {"title": "EV incentives roundup", "bullets": "Policy updates, state rebates, luxury EV credits", "link": "https://example.com/ev"},
                {"title": "Sports coupe comparison", "bullets": "911 Carrera vs AMG GT vs MC20", "link": "https://example.com/coupes"},
            ],
            "ts": ts,
        }
        with _lock:
            _cars_cache = {"data": digest, "updated_at": ts, "error": None, "error_at": None}
        return True
    except Exception as exc:
        logger.exception("Cars digest refresh failed: %s", exc)
        with _lock:
            _cars_cache["error"] = str(exc)
            _cars_cache["error_at"] = int(time.time())
        if raise_errors:
            raise
        return False


def start_refreshers():
    global _threads_started
    if _threads_started:
        return
    _threads_started = True

    def portfolio_loop():
        interval = PORTFOLIO_INTERVAL
        while True:
            success = _refresh_portfolio()
            interval = PORTFOLIO_INTERVAL if success else min(interval * 2, PORTFOLIO_INTERVAL * 6, 3600)
            time.sleep(max(60, interval))

    def cars_loop():
        interval = CARS_INTERVAL
        while True:
            success = _refresh_cars()
            interval = CARS_INTERVAL if success else min(interval * 2, CARS_INTERVAL * 4, 7200)
            time.sleep(max(300, interval))

    threading.Thread(target=portfolio_loop, daemon=True).start()
    threading.Thread(target=cars_loop, daemon=True).start()


def get_portfolio_summary_cached() -> Dict[str, Any]:
    global _portfolio_cache
    for _ in range(2):
        with _lock:
            data = _portfolio_cache.get("data")
            updated_at = _portfolio_cache.get("updated_at")
            error = _portfolio_cache.get("error")
            error_at = _portfolio_cache.get("error_at")
        if data:
            payload = data.copy()
            payload["updated_at"] = updated_at
            payload["error"] = error
            payload["error_at"] = error_at
            return payload
        _refresh_portfolio()
    raise RuntimeError("Portfolio cache unavailable")


def trigger_portfolio_refresh_now():
    _refresh_portfolio(raise_errors=True)
    return get_portfolio_summary_cached()


def get_car_digest():
    with _lock:
        digest = _cars_cache.get("data")
        if digest:
            return digest
    _refresh_cars()
    with _lock:
        return _cars_cache.get("data") or {"overview": "No data yet.", "items": [], "ts": None}


def refresh_cars_now():
    _refresh_cars(raise_errors=True)
    return get_car_digest()


def get_cache_status() -> Dict[str, Dict[str, Optional[int]]]:
    with _lock:
        portfolio = {
            "updated_at": _portfolio_cache.get("updated_at"),
            "error": _portfolio_cache.get("error"),
            "error_at": _portfolio_cache.get("error_at"),
            "interval": PORTFOLIO_INTERVAL,
        }
        cars = {
            "updated_at": _cars_cache.get("updated_at"),
            "error": _cars_cache.get("error"),
            "error_at": _cars_cache.get("error_at"),
            "interval": CARS_INTERVAL,
        }
    return {"portfolio": portfolio, "cars": cars}
