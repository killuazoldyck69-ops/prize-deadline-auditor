# Prize & Deadline Auditor

A fast ASI:One specialist for builders deciding whether a hackathon, bounty or
creator campaign is worth entering.

Paste the official prize text and it returns, in seconds:

- a GO / CAUTION / SKIP score;
- the deadline converted to Bangladesh time;
- equal-chance expected value and expected value per work hour;
- any-prize probability when winners and entrants are known;
- hidden gates such as entry fees, deposits, X posts, video, KYC, PayPal,
  credits/tokens, peer feedback or real-user requirements;
- live USD-to-BDT conversion from a keyless exchange-rate API.

The audit itself is deterministic and needs no LLM API key, so it does not
hang waiting for model reasoning. The only network call is a three-second,
keyless FX lookup, and the agent still answers if that lookup fails.

## Example prompt

> Audit this: $1,500 cash pool, 2 winners, 200 entrants, free entry, 6 hours
> work, deadline Dec 19, 2026 11:59 PM PT, bank transfer, peer feedback required.

## Run locally

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Generate and privately store a stable AGENT_SEED in .env.
python3 register_stub.py
python3 agent.py --local-test "Audit $100 USDC pool, 5 winners, 50 entrants, free entry, deadline 2027-01-04 10:00 UTC"
python3 -m unittest -v test_specialist.py
python3 agent.py
```

Keep `.env` private. The same `AGENT_SEED` must be used for Agentverse
registration, mailbox connection and judging so the `agent1q...` address does
not change.

## Merry Shipmas proof checklist

- Agentverse profile: pending live registration
- Direct ASI:One handle: pending live registration
- Example prompt: above
- Local audit + Bangladesh deadline conversion: verified
- Live USD/BDT lookup: verified
- Peer-feedback gate and Merry Shipmas project submission: pending account steps
