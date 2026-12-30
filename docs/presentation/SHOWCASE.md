<p align="center"><img src="images/banner-en.png" alt="Hermes Carabiner"></p>

# Hermes Carabiner: showcase

**English** · [Tiếng Việt](SHOWCASE.vi.md) · [Back to README](../../README.md)

Helps specialist Hermes agents remember how to work with each other.

Download: [PowerPoint](hermes-plugin-carabiner-en.pptx) · [PDF](hermes-plugin-carabiner-en.pdf)

## What gets better with each handoff

| Before | With this project |
| --- | --- |
| Every handoff to QA starts from zero | The sender first reads what QA asked for in earlier tasks |
| Review comments are forgotten after the task closes | Feedback is stored with repository, task type and evidence |
| Task movements are only visible on the board | Kanban events become short collaboration episodes |

## What the plugin adds to Hermes

<img src="images/features-en.png" alt="Record feedback; Handoff context; Kanban capture; Audit; Status and telemetry; Fails softly">

## From one review to the next handoff

<img src="images/flow-en.png" alt="Review → Store → Ask → Hand off">

## The seven tools

| Part | What it does |
| --- | --- |
| carabiner_record_feedback | Critique of observable work, with evidence |
| carabiner_record_episode | One compact collaboration episode |
| carabiner_handoff_context | Context before handing work over |
| carabiner_context | What one agent knows about another |
| carabiner_audit | Raw records, for debugging |
| carabiner_poll_kanban_events | Import Kanban task_events |
| carabiner_status | Configuration, Honcho reachability, recent events |

## Set it up

1. Run a Honcho v3 server and create a scoped token
2. Install the plugin in every profile that takes part
3. Set the variables in .env, restart, then call carabiner_status

```bash
hermes plugins install \
  hitechcloudvn/hermes-plugin-carabiner --enable

# .env of each Hermes profile
CARABINER_BASE_URL=https://honcho.example.com
CARABINER_WORKSPACE=my-workspace
CARABINER_API_KEY=<scoped Honcho JWT>
CARABINER_AGENT_ID=agent:frontend
```

## Before you use it

- **Needs your own Honcho server.** The plugin only calls the public HTTP API of Honcho v3
- **Polling is your job.** Schedule carabiner_poll_kanban_events with cron or a small loop
- **Not user memory.** Facts about people and projects belong in your main memory provider

## Deck preview

[<img src="images/deck-en.png" alt="Deck preview">](hermes-plugin-carabiner-en.pdf)
