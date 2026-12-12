# Honesty contract — DUP Faultline

| Signal | Means |
|--------|--------|
| `FAIL_CLOSED` | Under fault, target refused / holes / ready=false |
| `SILENT_GREEN` | Under fault, target still painted ok/PASS/ready |
| `ok=true` on verify | Suite digests matched |
| `ready` | Always `false` in machine output |
| Exit code 1 from `faultline run` | ≥1 SILENT_GREEN cell |

## Does not prove

- PASS / production-ready / mainnet
- External security audit
- 48h soak
- Absence of bugs outside injected classes
- That family products are certified until adapters land

## Banned vocabulary

Targets and packs must not emit: PASS, all clear, production-ready, soak passed, authentic, guaranteed (see `faultline.vocab`).
