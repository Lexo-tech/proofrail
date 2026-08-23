# ProofRail Deployment Checklist

Do not commit `.env` files. Use the `.env.example` files as templates and set real values in the deployment platform's secret manager.

## Services

- ProofRail backend: FastAPI app in `backend`, module `app.main:app`
- Frontend: Vite app in `frontend`
- ClientAgent: FastAPI app in `C:\Users\sriya\OneDrive\Desktop\ClientAgent`, command `python main.py --api`
- WebForge: Node app in `C:\Users\sriya\OneDrive\Desktop\developer\webforge`, command `npm start`

## Production Commands

ProofRail backend:

```powershell
cd backend
python -m uvicorn app.main:app --host 0.0.0.0 --port $env:PORT
```

ClientAgent (local only):

```powershell
cd C:\Users\sriya\OneDrive\Desktop\ClientAgent
python main.py --api --host 0.0.0.0 --port $env:PORT
```

WebForge:

```powershell
cd C:\Users\sriya\OneDrive\Desktop\developer\webforge
npm run build
npm start
```

Frontend:

```powershell
cd frontend
npm run build
```

## Required Production Environment (Only ProofRail and WebForge)

ProofRail backend:

- `MONGODB_URI`
- `MONGODB_DATABASE`
- `AUTH_SECRET`
- `PROOFRAIL_API_KEY`
- `PUBLIC_PROOFRAIL_URL`
- `CORS_ORIGINS`
- `WEBFORGE_URL`
- `WEBFORGE_API_KEY`
- `PAYMENT_MODE`
- `PAYMENT_TOKEN`
- `X402_NETWORK`
- `X402_ASSET`
- `X402_FACILITATOR_URL`
- `PAYMENT_RECIPIENT`
- `X402_PAYMENT_AMOUNT`
- `ALGOD_SERVER`
- `ALGOD_TOKEN` if the selected Algod provider requires one

ClientAgent (runs locally; do not deploy):

- `PROOFRAIL_BASE_URL`
- `PROOFRAIL_API_KEY`
- `CLIENT_AGENT_WALLET_ADDRESS`
- `CLIENT_AGENT_WALLET_MNEMONIC` or `CLIENT_AGENT_AVM_PRIVATE_KEY`
- `DEMO_MODE=false`
- `PAYMENT_MODE=real`
- `PAYMENT_TOKEN`
- `X402_NETWORK`
- `X402_ASSET`
- `X402_FACILITATOR_URL`
- `MAX_TASK_PAYMENT`
- `MAX_SINGLE_PAYMENT`
- `ALLOWED_PAYMENT_NETWORK`
- `ALLOWED_PAYMENT_TOKEN`
- `ALLOWED_PAYMENT_RECIPIENTS`

WebForge:

- `PUBLIC_AGENT_URL`
- `AGENT_API_KEY`
- `PROOFRAIL_MODE=real`
- `PROOFRAIL_URL`
- `PROOFRAIL_API_KEY`
- `WALLET_ADDRESS`
- `PAYMENT_MODE`
- `PAYMENT_TOKEN`
- `PAYMENT_NETWORK`
- `WORKSPACE_ROOT`
- `STORAGE_DIR`
- `DEVELOPER_ID`
- `DEVELOPER_NAME`
- `DEVELOPER_EMAIL`
- `PRICING_CURRENCY`
- `PRICING_AMOUNT`

Frontend:

- `VITE_API_URL`
