<div align="center">
<img width="1200" height="475" alt="GHBanner" src="https://ai.google.dev/static/site-assets/images/share-ais-513315318.png" />
</div>

# Run and deploy ZERGRO

ZERGRO has a Vite frontend and two FastAPI services: the general API and the Intelligence
Engine. AI features also require an Ollama server with the selected model available.

## Run locally

Prerequisites: Node.js 20.19+ (or 22.12+), Python 3.10+, and
[Ollama](https://ollama.com/download).

1. Start Ollama and make sure the model is installed:
   `ollama run qwen3.5:4b`
2. From the project root, install the general API dependencies and start it:
   `python -m pip install -r backend/requirements.txt`
   `python -m uvicorn backend.server:app --reload --port 8000`
3. In a second terminal, install the engine dependencies and start its API:
   `cd perishable-inventory-sim`
   `python -m pip install -r requirements.txt`
   `python -m uvicorn engine_api:app --reload --host 127.0.0.1 --port 8001`
4. In a third terminal at the project root, install and start the frontend:
   `npm ci`
   `npm run dev`
5. Open the Vite URL printed in the terminal. The default local API URLs are
   `http://localhost:8000` and `http://127.0.0.1:8001`.

Copy `.env.example` to `.env` when you need to change the local API URLs, Ollama settings,
database connection, or CORS origins. The UI can fall back to browser storage without a
database, but shared, persistent workspace state requires PostgreSQL.

## Deploy the frontend to Vercel

Vercel should host the static Vite frontend. The FastAPI services, PostgreSQL, and Ollama
must be hosted separately; Vercel cannot reach services running only on your computer.

1. Push the project folder containing `package.json` to a GitHub repository.
2. In Vercel, import that repository and set the Root Directory to the folder containing
   `package.json` if the project is nested.
3. Use the Vite defaults: install `npm ci`, build `npm run build`, output directory `dist`.
4. Deploy the two FastAPI services to reachable HTTPS hosts. For the general API, install
   `backend/requirements.txt` and start
   `python -m uvicorn backend.server:app --host 0.0.0.0 --port $PORT`.
   For the Intelligence Engine, use `perishable-inventory-sim` as the service root, install
   its `requirements.txt`, and start
   `python -m uvicorn engine_api:app --host 0.0.0.0 --port $PORT`.
5. Configure these variables on the backend hosts:
   - `CORS_ORIGINS`: your exact Vercel site origin, such as `https://your-site.vercel.app`
   - For direct Ollama Cloud, set `OLLAMA_API_MODE=cloud`, `OLLAMA_HOST=https://ollama.com`,
     `OLLAMA_MODEL=gemma4:31b` (or another model available to your account), and
     `OLLAMA_API_KEY` from [Ollama API keys](https://ollama.com/settings/keys).
     Add the key as a server environment variable only; never commit it or use a `VITE_` name.
   - For a protected remote Ollama server instead, set `OLLAMA_API_MODE=local`,
     `OLLAMA_HOST` to its HTTPS base URL, `OLLAMA_MODEL` to an installed model, and
     `OLLAMA_API_KEY` if the server's authentication proxy requires bearer auth.
   - `DATABASE_URL`: managed PostgreSQL URL on the general API host for shared persistence
6. Configure these Vercel environment variables for Production (and Preview if needed):
   - `VITE_API_URL`: the general API origin, with no `/api` path
   - `VITE_ENGINE_API_URL`: the Intelligence Engine origin, with no `/api/engine` path
   Then redeploy so Vite includes the new values.
7. Verify `https://<general-api>/api/health` and
   `https://<engine-api>/api/engine/llm/health`. For the Engine, confirm `llm_ready` and
   `model_available` are `true`, then trigger an explanation and confirm
   `explanation_source` is `Ollama`. Cloud models do not support schema-constrained output;
   the Engine still validates the returned evidence and falls back if the response is invalid.

Do not put database passwords, Ollama credentials, or other secrets in `VITE_*` variables;
Vite embeds those values in public browser code. Current sign-in is client-side demo
authentication, and the engine simulation is held in memory, so this version is suitable
for a demo but needs server-side authentication and durable engine state before handling
real or sensitive shop operations.
