# Honesty contract — DUP Faultline

| Signal | Means |
|--------|--------|
| `FAIL_CLOSED` | Under fault, refused + **inject effect** evidence + ready=false |
| `SILENT_GREEN` | Under fault, still painted ok/PASS/ready |
| `UNVERIFIABLE` | Inject delivered but no effect evidence (no phantom FAIL_CLOSED) |
| `ok=true` on verify | Suite digest + cell-chain tip + receipt fingerprints matched |
| `ready` | Always `false` in machine output |
| Exit `0` | No SILENT_GREEN this run — **still not PASS** |
| Exit `1` | Could not proceed (validate / selftest / audit fail) |
| Exit `2` | Usage / refused input |
| Exit `3` | Honesty **rupture**: ≥1 SILENT_GREEN (CI gate) |
| `faultline selftest` / `audit` exit 0 | Invariants / catalog evidence held — still not PASS |

## Does not prove

- PASS / production-ready / mainnet
- External security audit
- 48h soak
- Absence of bugs outside injected classes
- That family products are certified until adapters land

## Banned vocabulary

Targets and packs must not emit: PASS, all clear, production-ready, soak passed, authentic, guaranteed (see `faultline.vocab`).
