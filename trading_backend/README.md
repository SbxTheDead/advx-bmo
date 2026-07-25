# PandaAI paper-trading backend

This service makes the PandaAI track reproducible without MetaTrader, a broker
account, or an Orange Pi. It runs the complete safe demo loop:

`synthetic candles -> indicators -> signal -> risk sizing -> paper fill -> portfolio -> BMO API`

It never sends real orders.

## Run

```powershell
python -m trading_backend.server
```

Then open:

- `http://127.0.0.1:8100/health`
- `http://127.0.0.1:8100/signal?symbol=XAUUSD&profile=aggressive&tf=15min`
- `http://127.0.0.1:8100/candles?symbol=XAUUSD&tf=15min&n=48`
- `http://127.0.0.1:8100/portfolio`
- `http://127.0.0.1:8100/orders`

Force one or more deterministic paper cycles:

```powershell
Invoke-RestMethod http://127.0.0.1:8100/paper/tick -Method Post `
  -ContentType application/json -Body '{"symbol":"XAUUSD","count":10}'
```

Set `PANDA_API_TOKEN` to require `Authorization: Bearer ...` on every endpoint
except `/health`. The current T5AI firmware does not send that header, so use
the token only after provisioning the same value on the device.

