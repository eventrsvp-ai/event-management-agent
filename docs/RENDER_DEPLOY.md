# Deploying the web workspace on Render

The web workspace (`app/web`, started by `python -m app.web.launch`) can run
on Render's free plan. Locally nothing changes: it still listens on
`127.0.0.1:8501` and accepts only local hosts and origins.

## What `app/hosting.py` changes on a host

| Setting | Local | On Render |
|---|---|---|
| Listen address | `127.0.0.1:8501` | `0.0.0.0:$PORT` (Render sets `RENDER` and `PORT`) |
| Accepted Host headers | `127.0.0.1`, `localhost` | + `RENDER_EXTERNAL_HOSTNAME` (set by Render) |
| Accepted write Origin | local UI origins | + `https://<public host>` |

Write requests still require the `X-Event-Agent-Request: 1` header and a JSON
body; foreign origins and plain `http://` origins are rejected. For another
host, set `PUBLIC_HOSTNAMES=demo.example.org` (comma-separated, exact names only).

## Steps

1. Render dashboard → **New → Blueprint** → select `eventrsvp-ai/event-management-agent`.
   Render reads `render.yaml` (Python 3.13.16, `pip install -r requirements-web.txt`,
   start `python -m app.web.launch`, health check `/api/v1/health`).
2. When asked, enter **`OPENAI_API_KEY`** (the Gemini key). The other AI settings
   come from `render.yaml`.
3. Deploy. The database is created on start and the 200 invitations are loaded.

## Limits

- **Free plan sleeps** after about 15 minutes without traffic; the first request
  then takes up to a minute.
- **SQLite is temporary**: each restart or redeploy starts from the 200
  invitations again. Processed demo results must be re-run with the button.
- **Gmail and Google Sheets** use local sign-in files and browser authorization
  on the developer's computer. They are not available on Render; online, use
  the demo inbox.
- **No login**: anyone with the link can use the app, including the buttons
  that call Gemini. Only synthetic data should be used.
