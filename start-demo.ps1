$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$proofrail = Join-Path $root "backend"
$clientAgent = "C:\Users\sriya\OneDrive\Desktop\ClientAgent"
$webforge = "C:\Users\sriya\OneDrive\Desktop\developer\webforge"
$paymentMode = if ($env:PAYMENT_MODE) { $env:PAYMENT_MODE } else { "mock" }
$demoMode = if ($paymentMode -eq "real") { "false" } else { "true" }
$hostAddress = if ($env:DEMO_HOST) { $env:DEMO_HOST } else { "127.0.0.1" }
$proofrailPort = if ($env:PROOFRAIL_PORT) { $env:PROOFRAIL_PORT } else { "9090" }
$webforgePort = if ($env:WEBFORGE_PORT) { $env:WEBFORGE_PORT } else { "8080" }
$clientPort = if ($env:CLIENT_AGENT_PORT) { $env:CLIENT_AGENT_PORT } else { "8000" }
$proofrailUrl = if ($env:PROOFRAIL_URL) { $env:PROOFRAIL_URL } else { "http://localhost:$proofrailPort" }
$webforgeUrl = if ($env:WEBFORGE_URL) { $env:WEBFORGE_URL } else { "http://localhost:$webforgePort" }
$proofrailApiKey = if ($env:PROOFRAIL_API_KEY) { $env:PROOFRAIL_API_KEY } else { "local-proofrail-key" }
$webforgeApiKey = if ($env:WEBFORGE_API_KEY) { $env:WEBFORGE_API_KEY } else { "local-webforge-key" }

Write-Host "[DEMO] Starting ProofRail on $proofrailUrl"
Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  "cd '$proofrail'; `$env:PROOFRAIL_API_KEY='$proofrailApiKey'; `$env:WEBFORGE_URL='$webforgeUrl'; `$env:WEBFORGE_API_KEY='$webforgeApiKey'; `$env:WEBFORGE_WORKSPACE_ROOT='$webforge\workspaces'; `$env:PUBLIC_PROOFRAIL_URL='$proofrailUrl'; `$env:PAYMENT_MODE='$paymentMode'; python -m uvicorn app.main:app --host $hostAddress --port $proofrailPort"
)

Start-Sleep -Seconds 3

Write-Host "[DEMO] Starting WebForge on $webforgeUrl"
Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  "cd '$webforge'; `$env:PORT='$webforgePort'; `$env:PUBLIC_AGENT_URL='$webforgeUrl'; `$env:AGENT_API_KEY='$webforgeApiKey'; `$env:PROOFRAIL_MODE='real'; `$env:PROOFRAIL_URL='$proofrailUrl'; `$env:PROOFRAIL_API_KEY='$proofrailApiKey'; `$env:LLM_PROVIDER='mock'; `$env:PAYMENT_MODE='$paymentMode'; npm start"
)

Start-Sleep -Seconds 5

Write-Host "[DEMO] Starting Client Agent on $clientUrl"
Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  "cd '$clientAgent'; `$env:PROOFRAIL_BASE_URL='$proofrailUrl'; `$env:PROOFRAIL_API_KEY='$proofrailApiKey'; `$env:CLIENT_ID='client-agent-001'; `$env:LLM_PROVIDER='mock'; `$env:DEMO_MODE='$demoMode'; `$env:PAYMENT_MODE='$paymentMode'; `$env:ALLOWED_PAYMENT_NETWORK='algorand:SGO1GKSzyE7IEPItTxCByw9x8FmnrCDexi9/cOUJOiI=,testnet,mainnet,local-demo'; `$env:ALLOWED_PAYMENT_TOKEN='USDC,ALGO,USD,MOCK_USDC'; python main.py --api --host $hostAddress --port $clientPort"
)

Write-Host ""
Write-Host "[DEMO] Services are starting. Submit the demo task with:"
Write-Host 'Invoke-RestMethod -Uri http://localhost:8000/agent/task -Method Post -ContentType "application/json" -Body ''{"instruction":"Build a modern landing page for an AI startup. Requirements: responsive landing page, hero section, clear CTA, features section, modern professional design, mobile responsive, no broken links, HTML/CSS/JS builds successfully, deliverable files are present. Budget: 25 USD."}'''
