# Polymer Property Prediction Webapp

Web application for predicting polymer properties from PSMILES strings or structures drawn in the browser. Currently supports glass-transition temperature (Tg) prediction.

Available at: **URL-PLACEHOLDER**

The API is in `server/` and the web interface in `app/`. Model configuration (`configs/`) and files (`models/`) must be provided separately.

## Setup

Requires Conda, Node.js and `cloudflared`. From the repository root:

```bash
conda env create -f environment.yml
conda activate p3-webapp
pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cu124
pip install -e .
npm --prefix app ci
npm --prefix app run build
```

## Run

Run from the repository root, with the `p3-webapp` environment active.

Restarting the tunnel creates a new temporary URL.

```bash
nohup python -m uvicorn server.api:app --host 127.0.0.1 --port 17844 \
  > data/api.log 2>&1 < /dev/null &
```

Check that the application is ready:

```bash
curl --fail http://127.0.0.1:17844/health
```

Once it responds with `{"status":"ok"}`, start the tunnel:

```bash
nohup cloudflared tunnel --no-autoupdate --protocol http2 \
  --metrics 127.0.0.1:20247 \
  --url http://127.0.0.1:17844 \
  > data/tunnel.log 2>&1 < /dev/null &
```

Read the logs to find the public URL and check for startup errors.

Both processes should keep running after the terminal closes.
