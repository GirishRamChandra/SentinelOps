# Free deployment preparation

## Recommended release profile

Use Streamlit Community Cloud for a recorded-only dashboard. Select Python 3.12 and the entry point `deploy/streamlit_public.py` in the staged bundle after publication is separately authorized. Community Cloud can install pinned packages from `requirements.txt`, connects to a GitHub repository, and imposes CPU and memory limits. Its documentation lists approximate historical memory bounds of 690 MB to 2.7 GB and cautions that limits can change. Keep the hosted app small and measure cold-start and concurrent session memory before inviting users. [Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud) · [Dependencies](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies) · [Resource limits](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)

```bash
uv run --locked python scripts/stage_public_bundle.py results/public-demo
```

Community Cloud selects `deploy/requirements.txt` beside the entry point before checking the repository root. This file includes the root `requirements.txt`, which pins the dashboard extra and its dependencies. Without the entry point requirements file, Community Cloud selects the root `uv.lock` first. A default lockfile sync omits the dashboard extra, including Plotly.

The minimum staged bundle contains the read-only entry point, package source, pinned runtime dependencies, configuration and licenses, and 13 hashed assets. Those assets are three development runtime fixtures, captured synthetic investigation and safety traces, the dashboard check summary, frozen model/configuration metadata and aggregate metrics, paired comparisons and failures for both splits. The staging step omits evaluator labels, raw per-run predictions, unpublished review packets, SQLite databases, model weights and operator configuration. Use a new destination directory. The staging configuration leaves network binding to the hosting platform. For local testing, set `--server.address 127.0.0.1`.

The public entry point sets recorded-only mode in its own process. Backend guards refuse live inference, operator configuration and recovery decisions in this profile. It creates no shared mutable recovery state and needs no secrets. Read-only public operation avoids sending synthetic prompts and evidence to an inference vendor.

## Groq Free compatibility

Treat Groq as an optional separate future experiment. The Free tier has organization-wide request and token ceilings. Confirm the actual account's limits, available models and data terms before enabling any adapter. Keep the account on Free and avoid Developer-tier billing. No credentials, API calls or live Groq behavior were validated in Task 09. [Groq billing FAQ](https://console.groq.com/docs/billing-faqs) · [Rate limits](https://console.groq.com/docs/rate-limits)

The existing `ModelProvider` can host a future adapter, but Groq models and schemas are not interchangeable with the frozen Ollama model. The local agent selects a tool through a typed response and executes it inside the application gateway. Groq Structured Outputs permits strict schemas only on supported models, imposes required-field and closed-object rules, and currently excludes native tool use and streaming in that mode. Test optional and discriminated schemas, preflight tool arguments locally, and keep all diagnostic capabilities scoped to the synthetic case. A cloud service removes model VRAM needs from the app host and introduces network latency, quota contention and provider availability risk. Add bounded 429 handling, request/token admission budgets, queue limits and per-user isolation before enabling public live inference. [Structured outputs](https://console.groq.com/docs/structured-outputs) · [Application-side tool calling](https://console.groq.com/docs/tool-use/local-tool-calling)

Continue using recorded-only mode unless a later release implements strong operator authentication, isolated state storage, abuse controls, encrypted transport and an explicit public execution policy. Do not copy the local operator credential to a public deployment. Any future cloud run needs separate artifact paths, model metadata and reporting. Keep frozen local benchmark files and comparisons unchanged.
