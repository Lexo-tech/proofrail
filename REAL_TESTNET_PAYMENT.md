# Real Algorand Testnet Payment Demo

The existing mock demo remains the default. The primary real demo uses native ALGO; USDC ASA `10458941` remains supported as an alternative. Real mode uses x402 V2 Exact AVM and the hosted GoPlausible facilitator.

## Wallet preparation

1. Create a dedicated Client/Payer Algorand Testnet wallet and keep its 64-byte base64 private key offline.
2. Create a separate Developer/Payee Testnet wallet. Do not use the facilitator wallet.
3. Fund both accounts with Testnet ALGO for account minimums and fees.
4. Opt the payer and payee into Testnet USDC ASA `10458941`.
5. Fund the payer with Testnet USDC from an appropriate Testnet dispenser.
6. Confirm the payer has enough ALGO and USDC before starting.

## Required environment

Client Agent `.env`:

```text
PAYMENT_MODE=real
DEMO_MODE=false
# Preferred: the configured 24-word mnemonic. The base64 key is optional.
CLIENT_AGENT_WALLET_MNEMONIC=<payer mnemonic>
CLIENT_AGENT_AVM_PRIVATE_KEY=
X402_NETWORK=algorand:SGO1GKSzyE7IEPItTxCByw9x8FmnrCDexi9/cOUJOiI=
PAYMENT_TOKEN=ALGO
X402_ASSET=0
X402_FACILITATOR_URL=https://facilitator.goplausible.xyz
MAX_TASK_PAYMENT=25
MAX_SINGLE_PAYMENT=25
ALLOWED_PAYMENT_TOKEN=ALGO,USDC
```

ProofRail `.env`:

```text
PAYMENT_MODE=real
X402_NETWORK=algorand:SGO1GKSzyE7IEPItTxCByw9x8FmnrCDexi9/cOUJOiI=
PAYMENT_TOKEN=ALGO
X402_ASSET=0
X402_FACILITATOR_URL=https://facilitator.goplausible.xyz
PAYMENT_RECIPIENT=<developer payee wallet address>
X402_PAYMENT_AMOUNT=0.01
```

WebForge `.env` only needs the public payee address:

```text
PAYMENT_MODE=real
PAYMENT_TOKEN=ALGO
PAYMENT_NETWORK=algorand:SGO1GKSzyE7IEPItTxCByw9x8FmnrCDexi9/cOUJOiI=
WALLET_ADDRESS=<developer payee wallet address>
```

Never commit `.env` files or private keys. Real mode refuses missing keys, the wrong Testnet network, the wrong ASA, a missing facilitator, or a missing recipient.

## Build and run

```powershell
cd C:\Users\sriya\OneDrive\Desktop\developer\webforge
npm install
npm run build

cd C:\Users\sriya\OneDrive\Desktop\Algo\backend
python -m pip install -r requirements.txt

cd C:\Users\sriya\OneDrive\Desktop\Algo
$env:PAYMENT_MODE='real'
.\start-demo.ps1
```

Trigger the same demo:

```powershell
$body = @{ instruction = 'Build a modern landing page for an AI startup. Requirements: responsive landing page, hero section, features, pricing, CTA, accessible HTML, responsive CSS, working navigation, and no broken links. Budget: 25 USD.' } | ConvertTo-Json
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/agent/task' -Method Post -ContentType 'application/json' -Body $body | ConvertTo-Json -Depth 30
```

The quoted task budget remains `$25`; `X402_PAYMENT_AMOUNT=0.01` is the explicitly configured Testnet settlement amount for the ALGO demo. For USDC, set `PAYMENT_TOKEN=USDC` and `X402_ASSET=10458941` in Client Agent and ProofRail. The final response must contain `PAYMENT_CONFIRMED`, a real transaction ID, and a Lora link. Open that link at `https://lora.algokit.io/testnet/transaction/<TX_ID>` and verify the transaction before calling the demo successful.
