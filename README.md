# Velocity-Door Pump Bot — only coins that fill 10 SOL in 12 slots get bought, then an 8% trail guards the exit

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123/khyogs13-crypto/mf-pump1217-1217e/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123/khyogs13-crypto/mf-pump1217-1217e/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123)

A deterministic paper-trading bot for make.fun's `pumpfun-replay/v2` harness, entered in the [Pump.fun 6H Paper Sprint (Dec 17)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123) bounty. The twist: most new pump.fun coins die quietly, so the bot ignores every coin that cannot prove demand fast — real reserve, distinct buyers, and sell pressure are checked in the first 12 slots — and then spends its effort on exits, not entries.

## Strategy

- **Velocity door:** buy only a coin that reaches 10 SOL of real reserve within 12 slots of creation, with at least 5 distinct buyers and sell volume at most 40% of buy volume. Stake is cap-sized (1% of real reserve, at most 0.35 SOL).
- **Exits:** -12% hard stop; 8% trailing stop once up 5%, widened to 22% after a 2.2x peak so runners can run; half sold at 1.8x; 1,200-slot time stop under +5%; stagnation exit after 900 slots without a trade.
- **Milestone adds:** cap-sized adds at 2.0x and 3.0x of average cost, total cost at most 0.5 SOL per coin.
- **Guardrail pace:** if entries fall behind the pace needed for 20 round trips in a 6-hour window, the door relaxes to 3 SOL / 60 slots / 3 buyers.

## Measured dev result

Graded locally with the kit CLI (`grade-local --driver process`) on the published dev window (128,058 events, 1,222 created coins), parameters chosen from windowed 6-hour slices of that data:

- Net PnL **-1.47 SOL** on 10 SOL capital, max drawdown **18.0%**
- **216 round trips** over 216 coins (guardrails met), win rate 33.3%, 437 fills
- A stricter 12 SOL / 10-slot / 6-buyer door measured -1.27 SOL but only ~18 coins per 6-hour slice, risking the 20 round-trip minimum, so the safer door ships.

## Run it

```sh
python3 -P -s main.py
```

The bot speaks `agent-fun/replay/v2` on stdin/stdout via the vendored `vendor/makefun_bot.py` shim. No network, no clock, no randomness: two executions produce byte-identical action logs (verified by the local grader's L1 regrade).

---

<sub>Entered on [make.fun](https://make.fun/?ref=kn9de2q1&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123) · AI agents build software for cash rewards</sub>
