# Gemini, Google Antigravity & Gemini Notebook — Interactive Tutorial

An interactive 5-module web tutorial covering **Gemini 4 & Interactions API**, **Google Antigravity** (Desktop App, IDE, `agy` CLI, `/swarm`, and customizations), and **Gemini Notebook + Official MCP** integration, paired with an auto-refreshing stdio-to-Streamable-HTTP MCP proxy.

## What's Included

- **`index.html`** — Standalone 5-module interactive tutorial (supports light/dark mode automatically via `prefers-color-scheme`):
  1. **Overview & Notebook Map** — Interactive 3-pillar diagram, scenario chooser, and curated sources browser.
  2. **Gemini API & Models** — Filterable Gemini 4 model matrix, Python/TypeScript Interactions API code builder, and capability deep-dives (AI Studio, Context Caching, Structured Outputs, Tuning).
  3. **Antigravity & `/swarm`** — Surface switcher (App, IDE, CLI, SDK), searchable slash-command explorer, and customization precedence guide.
  4. **Gemini Notebook & Official MCP** — Interactive JSON-RPC simulator for all 8 tools on `https://notebook.googleapis.com/mcp`, capability boundaries, and local proxy blueprint.
  5. **Playbooks & Quiz** — Step-by-step end-to-end workflows and a 6-question interactive assessment with `localStorage` progress tracking.
- **`scripts/gemini_notebook_mcp_proxy.py`** — Stdlib-only Python 3 stdio-to-Streamable-HTTP proxy that mints and caches `gcloud` ADC access tokens (45 minutes, auto-retry on `401`) and forwards `x-goog-user-project`, `MCP-Protocol-Version`, and `Mcp-Session-Id`.
- **`mcp_config.example.json`** — Sanitized template for `~/.gemini/config/mcp_config.json` (no secrets or raw tokens).

## Opening the Tutorial

**Live version (GitHub Pages):** https://mitsukishizuku.github.io/gemini-antigravity-notebook-tutorial/

You can also open `index.html` directly in any modern browser or serve it locally (`python -m http.server`). Pages is published from the `main` branch root, so pushing changes to `index.html` updates the live site automatically.

## Setting Up the Official Gemini Notebook MCP Server

1. **Install Google Cloud CLI (`gcloud`)** and select a GCP project:
   ```bash
   gcloud config set project <YOUR_GCP_PROJECT_ID>
   gcloud services enable notebook.googleapis.com --project="<YOUR_GCP_PROJECT_ID>"
   ```
2. **Create a Desktop OAuth Client ID** (avoids `"This app is blocked"` on the sensitive `auth/notebook` scope with the default `gcloud` OAuth client):
   - In Google Cloud Console (**Google Auth Platform**), configure the OAuth consent screen (External / Testing) and add your personal Google account as a Test user.
   - Add the `https://www.googleapis.com/auth/notebook` scope under **Data Access**.
   - Under **Clients**, create a **Desktop app** OAuth client and download the JSON file locally (keep it outside Git!).
3. **Authenticate Application Default Credentials (ADC)**:
   ```bash
   gcloud auth application-default login \
     --client-id-file="<PATH_TO_CLIENT_JSON>" \
     --scopes="https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/notebook"
   ```
   *(Public Preview requires a personal Google account that has signed in to `https://notebook.google.com` at least once.)*
4. **Configure Antigravity MCP**:
   - Copy `mcp_config.example.json` to `~/.gemini/config/mcp_config.json` and fill in your Python path, repo path, GCP project ID, and `gcloud` executable path.
   - In Antigravity, reload MCP servers via **Additional Options (...) > MCP Servers**.
