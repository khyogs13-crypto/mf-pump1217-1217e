"""Velocity-door pump.fun paper bot: fast-reserve door, tight trailing exit, milestone adds.

Design (measured on the kit dev window, 1,222 created coins): a coin that reaches
10 SOL of real reserve within 12 slots of creation, with at least 5 distinct buyers
and sell volume at most 40% of buy volume, is bought at the size cap (1% of real
reserve, at most 0.35 SOL). Slow coins and creator-only pumps are filtered out.
Exits: -12% hard stop, 8% trailing stop once up 5% (widened to 22% after a 2.2x
peak so runners can run), half sold at 1.8x, a 1,200-slot time stop when the
return is under +5%, and a stagnation exit after 900 slots without a trade.
Adds are milestone-spaced (2.0x, then 3.0x of average cost), cap-sized, at most
two, total cost at most 0.5 SOL. If entries run below the 20 round-trip guardrail
pace, the door relaxes (3 SOL / 60 slots / 3 buyers) so the minimum bar is met.
Deterministic: no clock, no randomness, insertion-order iteration only.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# Door (velocity filter)
DOOR_REAL = 10 * SOL
DOOR_AGE = 12
DOOR_BUYERS = 5
DOOR_SELL_RATIO = 0.40
# Relaxed door, only when round-trip pace threatens the 20-coin guardrail
RELAX_REAL = 3 * SOL
RELAX_AGE = 60
RELAX_BUYERS = 3
RELAX_AFTER_SLOTS = 20_000
RELAX_MIN_ENTRIES = 10

STAKE_MAX = 350_000_000          # 0.35 SOL, usually bound by the 1% reserve cap
MIN_BUY = 10_000_000             # 0.01 SOL guardrail round-trip minimum
STOP = 0.88                      # -12% hard stop vs average cost
TRAIL_ARM = 1.05                 # trailing stop arms at +5%
TRAIL = 0.08                     # 8% below peak
TRAIL_WIDE = 0.22                # 22% below peak once the peak passed 2.2x
WIDE_AT = 2.2
TP_AT = 1.8                      # sell half at 1.8x
TP_FRAC = 0.5
ADD_AT = 2.0                     # milestone adds at 2.0x, 3.0x of average cost
ADD_STEP = 1.5
MAX_ADDS = 2
MAX_COST = 500_000_000           # 0.5 SOL total cost per coin
TIME_STOP = 1_200                # slots
TIME_RET = 1.05
STAGNANT = 900                   # slots without a trade on a held coin
BUY_SLIPPAGE_BPS = 2_000
SELL_SLIPPAGE_BPS = 3_000

candidates = {}   # mint -> door stats for coins not yet decided
held = {}         # mint -> our tracking for open positions
decided = set()   # mints already bought or passed for good
first_slot = None
entries_made = 0


def curve_price(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return None
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def pending_mints(state, side):
    return {p.order["mint"] for p in state.pending.values() if p.order["side"] == side}


def on_batch(state, batch):
    global first_slot, entries_made
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    orders = []
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    sell_pending = pending_mints(state, "sell")
    buy_pending = pending_mints(state, "buy")

    # Fold this batch's events into candidate stats and held-coin activity.
    for e in batch["events"]:
        mint = e["mint"]
        kind = e["event"]
        if kind == "CreateEvent":
            if mint not in decided and mint not in held:
                candidates[mint] = {
                    "created": slot, "buyers": set(), "buy_vol": 0, "sell_vol": 0,
                }
            continue
        if kind != "TradeEvent":
            candidates.pop(mint, None)
            continue
        if mint in held:
            held[mint]["last_trade"] = slot
        c = candidates.get(mint)
        if c is not None:
            sol = int(e["sol_amount"])
            if e["is_buy"]:
                c["buyers"].add(e["user"])
                c["buy_vol"] += sol
            else:
                c["sell_vol"] += sol

    # Register positions the account now reports; forget ones that closed.
    for mint in list(held):
        if mint not in state.positions and mint not in buy_pending:
            del held[mint]
    for mint, holding in state.positions.items():
        if mint not in held:
            price = curve_price(state.curves.get(mint))
            held[mint] = {
                "entry_slot": slot, "peak": price or 0.0, "adds": 0,
                "tp_done": False, "last_trade": slot,
            }

    # Exits and milestone adds, checked every batch (at most 5 positions).
    for mint in list(held):
        if len(orders) >= caps["max_orders_per_batch"]:
            break
        holding = state.positions.get(mint)
        curve = state.curves.get(mint)
        price = curve_price(curve)
        if holding is None or price is None or curve.complete:
            continue
        info = held[mint]
        info["peak"] = max(info["peak"], price)
        avg_cost = holding.cost_lamports / holding.token_amount if holding.token_amount else price
        ret = price / avg_cost if avg_cost > 0 else 1.0
        peak_ret = info["peak"] / avg_cost if avg_cost > 0 else 1.0
        age = slot - info["entry_slot"]
        trail = TRAIL_WIDE if peak_ret >= WIDE_AT else TRAIL
        sell_all = (
            ret <= STOP
            or (peak_ret >= TRAIL_ARM and price <= info["peak"] * (1 - trail))
            or (age > TIME_STOP and ret < TIME_RET)
            or (slot - info["last_trade"] > STAGNANT and ret < TP_AT)
        )
        if sell_all and mint not in sell_pending:
            orders.append({
                "side": "sell", "mint": mint,
                "token_amount": holding.token_amount,
                "max_slippage_bps": SELL_SLIPPAGE_BPS,
            })
            sell_pending.add(mint)
            continue
        if (not info["tp_done"] and ret >= TP_AT and mint not in sell_pending
                and holding.token_amount > 2):
            info["tp_done"] = True
            orders.append({
                "side": "sell", "mint": mint,
                "token_amount": int(holding.token_amount * TP_FRAC),
                "max_slippage_bps": SELL_SLIPPAGE_BPS,
            })
            sell_pending.add(mint)
            continue
        milestone = ADD_AT * (ADD_STEP ** info["adds"])
        if (ret >= milestone and info["adds"] < MAX_ADDS
                and holding.cost_lamports < MAX_COST
                and mint not in buy_pending and mint not in sell_pending):
            amount = min(state.max_buy_lamports(mint), STAKE_MAX,
                         MAX_COST - holding.cost_lamports)
            if amount >= MIN_BUY and free >= amount + tx:
                info["adds"] += 1
                orders.append({
                    "side": "buy", "mint": mint, "quote_lamports": amount,
                    "max_slippage_bps": BUY_SLIPPAGE_BPS,
                })
                buy_pending.add(mint)
                free -= amount + tx

    # Entries: the velocity door, relaxed only if guardrail pace demands it.
    elapsed = slot - first_slot
    # Pace guard: a 6-hour window is about 54,000 slots and needs 20 round
    # trips; relax the door when entries fall behind that pace.
    relaxed = elapsed > 8_000 and entries_made < 22 * elapsed / 54_000 - 4
    door_real = RELAX_REAL if relaxed else DOOR_REAL
    door_age = RELAX_AGE if relaxed else DOOR_AGE
    door_buyers = RELAX_BUYERS if relaxed else DOOR_BUYERS
    slots_open = caps["max_open_positions"] - state.committed_position_count()
    for e in batch["events"]:
        if len(orders) >= caps["max_orders_per_batch"] or slots_open <= 0:
            break
        if e["event"] != "TradeEvent":
            continue
        mint = e["mint"]
        c = candidates.get(mint)
        if c is None or mint in decided or mint in held or mint in buy_pending:
            continue
        if slot - c["created"] > door_age:
            del candidates[mint]
            decided.add(mint)
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        if curve.real_quote_reserves < door_real:
            continue
        if len(c["buyers"]) < door_buyers:
            continue
        if c["sell_vol"] > DOOR_SELL_RATIO * max(1, c["buy_vol"]):
            continue
        amount = min(state.max_buy_lamports(mint), STAKE_MAX)
        if amount < MIN_BUY or free < amount + tx:
            continue
        del candidates[mint]
        decided.add(mint)
        entries_made += 1
        held[mint] = {
            "entry_slot": slot, "peak": curve_price(curve) or 0.0, "adds": 0,
            "tp_done": False, "last_trade": slot,
        }
        orders.append({
            "side": "buy", "mint": mint, "quote_lamports": amount,
            "max_slippage_bps": BUY_SLIPPAGE_BPS,
        })
        buy_pending.add(mint)
        free -= amount + tx
        slots_open -= 1

    # Expire stale candidates so the dict stays small over a long window.
    if len(candidates) > 400:
        for mint in [m for m, c in candidates.items() if slot - c["created"] > RELAX_AGE]:
            del candidates[mint]
            decided.add(mint)
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
