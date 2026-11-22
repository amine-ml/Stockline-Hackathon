# Stockline Hackathon – Plan in 2 minutes

Full version: [PLAN.md](PLAN.md) · Rules for code and AI assistants: [AGENTS.md](../AGENTS.md)

## What we build
One web app for food wholesalers: **WhatsApp voice note (FR/EN) → clean order → one-click approval**, then demand forecast and automatic supplier orders. Four tabs: **Inbox · Forecast · Purchasing · Live call**, sharing one customer memory (who buys what, how often).

## Priorities
| Level | What |
| --- | --- |
| **MUST** (official brief, in this order) | 1. Voice notes → orders · 2. Demand forecast · 3. Automatic purchasing · 4. Live-call agent (minimal) |
| **SHOULD** (our notes) | "Same as last week" / order number, grouped orders, merging several voice notes, FR/EN code-switching |
| **NICE** (only if ahead) | Clarification questions on WhatsApp, anomaly alerts, autopilot, substitutions… |

**Nothing from SHOULD or NICE goes into the demo until all four MUST tasks work end to end.**

## Who does what
| | Owns |
| --- | --- |
| **P1 – Voice** (Claude) | WhatsApp intake, speech-to-text, live-call streaming |
| **P2 – Orders** (Claude) | LLM extraction, catalog matching, history, confidence, eval set |
| **P3 – Platform** (Claude) | Database, API, UI for the four tabs, deployment |
| **P4 – Data & pitch** (Gemini) | Fake dataset (first!), forecast, purchasing, deck, demo script, backup video |

## Timeline (~36 h)
| When | Goal |
| --- | --- |
| H0–H2 | Agree on schema (AGENTS.md), repo, accounts, ask organisers for judging criteria + API credits |
| H2–H6 | Audio file → order shown in Inbox (mocks are fine) · P4 builds dataset |
| H6–H12 | **Checkpoint 1:** real WhatsApp voice note → correct order in Inbox |
| H12–H20 | **Checkpoint 2:** all four MUST tasks work end to end |
| Night | Sleep in 2 shifts of ~4 h |
| H20–H28 | SHOULD items, eval numbers, then NICE if ahead |
| **H28** | **Feature freeze** |
| H28–H36 | Deck, backup video, 3+ timed rehearsals |

## Stack
Next.js + Tailwind (Vercel) · FastAPI · Supabase (DB, audio storage, live updates) · Twilio WhatsApp sandbox · speech-to-text: benchmark Whisper / Voxtral / Deepgram · LLM with tools for extraction.

## How we work
- GitHub: one branch per feature, small pull requests, `main` always demoable; only edit your own folder.
- To-do list: GitHub Issues + Project board.
- Never commit `.env`, keys or audio files.
- Record 30–50 real voice notes as a team: they are the test set and the demo material.

## Demo (3 min)
Problem (15 s) → judge sends a live voice note, order appears → "same as last week" works → forecast → supplier order approved → accuracy numbers. Keep a backup video.
