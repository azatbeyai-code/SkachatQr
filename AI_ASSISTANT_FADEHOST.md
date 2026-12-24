# SkachatQr AI assistant — FadeHost foundation

This change adds an isolated, opt-in AI service layer. It does not register Telegram
handlers, change menus, or start another process. Existing bot behavior remains
unchanged until a later, separately reviewed integration step.

## Components and their actual roles

- **FreeLLMAPI**: OpenAI-compatible model gateway. The Python client in
  `ai_assistant/client.py` connects to its `/v1/chat/completions` endpoint.
  FreeLLMAPI is a gateway, not an inference model; upstream provider credentials
  and a selected model are still required.
- **Claude-Mem**: developer/project context for coding agents. It is not a
  drop-in runtime memory database for Telegram users. The bot-side conversation
  memory here is a separate SQLite database in FadeHost's persistent `/data`.
- **Agent-Reach**: research/retrieval service. It needs its own runtime and
  source credentials. It is deliberately not represented as active until its
  FadeHost deployment and supported interface have been verified.
- **Strix**: security audit tool. Run it as an isolated audit against the
  authorized repository or staging target; it is not an always-on user-facing
  Telegram feature.

## FadeHost environment variables

Add these only after the gateway is deployed and a provider/model is configured:

| Variable | Purpose |
|---|---|
| `AI_ASSISTANT_ENABLED` | Set to `true` only after setup and smoke tests |
| `FREE_LLM_API_BASE_URL` | Trusted gateway URL, default `http://127.0.0.1:3001/v1` |
| `FREE_LLM_API_KEY` | Unified gateway key; keep only in FadeHost secrets |
| `FREE_LLM_MODEL` | Exact model identifier exposed by the gateway |
| `AI_MEMORY_DB_PATH` | Persistent SQLite path, default `/data/ai_memory.sqlite3` |
| `AI_REQUEST_TIMEOUT` | Request timeout in seconds, default `45` |
| `AI_MAX_HISTORY` | Maximum retained messages per user, default `12` |

Do not commit API keys, provider keys, Telegram tokens, or session strings.

## Deployment sequence

1. Confirm the FadeHost app has writable persistent storage mounted at `/data`.
2. Deploy and validate the FreeLLMAPI gateway in a private service/container.
   Do not expose its single-user key over an unauthenticated public port.
3. Configure an upstream provider key and select a model in the gateway.
4. Set the variables above in FadeHost and test the gateway from the bot container.
5. Deploy Agent-Reach only after confirming its runtime requirements and source
   authentication can be satisfied on FadeHost.
6. Run Strix as a separate, authorized security audit.
7. Keep Claude-Mem in the developer workflow; use the SQLite module for bot-user
   conversation history.
8. Only then add a minimal Telegram command/router in a separate change.

## Current status

The Python client and persistent conversation-memory module are scaffolding only.
No AI request is sent from the running bot yet. This is intentional: the gateway,
provider credentials, Agent-Reach runtime, and Strix audit have not been configured
or verified on FadeHost.
