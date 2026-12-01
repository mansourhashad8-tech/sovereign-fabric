# Sovereign Asset Market

A Next.js RTL storefront for paid research assets. Generation and proof run in
the existing FastAPI control plane; the web app proxies to it. Payment is a
direct ETH transfer to the locked beneficiary on Base. A download is released
only after the backend verifies the transaction receipt and value on chain.

## Run locally

```bash
# terminal 1: control plane
python -m uvicorn sovereign.api:create_app --factory --host 0.0.0.0 --port 12000

# terminal 2: web
cd marketplace
npm ci
SOVEREIGN_API_BASE=http://127.0.0.1:12000 npm run build
SOVEREIGN_API_BASE=http://127.0.0.1:12000 npm start
```

Open `http://127.0.0.1:12001`.

## Docker

```bash
docker compose -f deploy/marketplace/docker-compose.yaml up --build
```

## Honest boundary

- Z3 proves a structural quality gate, not market value or future returns.
- The generated note is research, not financial advice or a guaranteed signal.
- No payment is claimed until `BASE_RPC_URL` returns a successful receipt to
  `0xe3d1c7dcd5e95b6441716b65f9c46b73e91b4d47` with at least the listed value.
- The Solidity registry is source only; it has not been deployed to Base
  mainnet because no deployer key or gas funds are present here.
