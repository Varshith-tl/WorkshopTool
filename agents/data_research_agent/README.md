# Data Research Agent

**Agent 1 of the Enterprise AI Workshop pipeline.** Takes organiser-provided material about a
target organization (company / college / institution), does breadth + depth web research, and
emits a single fixed-format research brief for the next agent (Workshop Creation Agent).

Built on **Google ADK** and deployed to **Vertex AI Agent Engine**.

## Layout

```
data_research_agent/
├── agent.py            # root_agent + web_search sub-agent (the deploy entry point)
├── prompt.py           # master research instruction + search-agent instruction
├── tools/files.py      # read_source_file — PDF / XLSX / CSV / JSON / text / gs:// ingestion
├── tests/              # offline structural + file-parsing tests (no LLM calls)
├── requirements.txt    # runtime deps for the deployed agent
└── .env                # Vertex config (git-ignored) — see .env.example
```

## Capabilities

- **File ingestion** (`read_source_file`): local paths and `gs://bucket/object` URIs; PDF,
  XLSX/XLS, CSV, JSON, and plain-text/transcript formats. Parse failures return an `error`
  status (never raise) so the agent records them under **Data Gaps**. Images and scanned PDFs
  should be attached to the conversation directly and read natively by Gemini.
- **Grounded web search** (`web_search` sub-agent): Google Search grounding via `AgentTool`.

## Configuration

`.env` (git-ignored) holds the Vertex config:

```
GOOGLE_GENAI_USE_VERTEXAI=1
GOOGLE_CLOUD_PROJECT=supadha-dev
GOOGLE_CLOUD_LOCATION=us-central1
```

Model defaults to `gemini-2.5-pro`; override with `DATA_RESEARCH_MODEL`.

## Run locally

From the `agents/` directory (the parent of this folder):

```bash
# one-time: create env + install deps
python -m venv .venv && source .venv/bin/activate
pip install -r data_research_agent/requirements.txt

# needs Google Cloud auth (uses your ADC):
gcloud auth application-default login   # if not already done

# interactive terminal chat
adk run data_research_agent

# or the local web UI
adk web
```

## Test (offline, no cost)

```bash
cd agents && python -m pytest data_research_agent/tests -v
```

## Deploy to Agent Engine

```bash
export GOOGLE_CLOUD_PROJECT=supadha-dev
adk deploy agent_engine \
  --project=supadha-dev --region=us-central1 \
  --staging_bucket=gs://<your-staging-bucket> \
  --display_name="Data Research Agent" \
  data_research_agent
```

Registering the deployed agent into a **Gemini Enterprise app** and sharing it with users is
console-only and must be done in the `supadha-dev` project.
