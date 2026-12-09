# Polymer Property Prediction Webapp

Web application for predicting polymer properties from PSMILES strings or
structures drawn in the browser. Currently supports glass-transition temperature (Tg) prediction.

Available at: **URL-PLACEHOLDER**

The API is in `server/` and the web interface in `app/`. Model configuration (`configs/`) and model files (`models/`) must be provided separately.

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

Start the application:

```bash
uvicorn server.api:app --host 127.0.0.1 --port 17844
```

In another terminal:

```bash
cloudflared tunnel --no-autoupdate --protocol http2 \
  --metrics 127.0.0.1:20247 \
  --url http://127.0.0.1:17844
```

Cloudflare prints the temporary public URL. Keep both processes running.
