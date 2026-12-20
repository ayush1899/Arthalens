# Upstox read-only setup

Run these commands in backend. The master sync downloads only the public NSE JSON file, validates the EQ and index mappings and atomically publishes data/upstox/nse.json. Set BMA_BROKER_INSTRUMENT_KEY to override that path with a custom instrument-key map. Rerun sync before the trading session and restart the application after updates.

~~~powershell
python -m pip install -r requirements-upstox.txt
python -m app.providers.upstox_auth sync
~~~

Register the exact callback http://127.0.0.1:18744/callback in your Upstox app. BMA_UPSTOX_REDIRECT_URI may specify another explicit 127.0.0.1 port and path. Configure BMA_BROKER_NAME=upstox, BMA_DATA_MODE=LIVE and private BMA_BROKER_API_KEY and BMA_BROKER_API_SECRET values. Enable OS keyring retrieval in the same shell as the server. Use a secure desktop keyring backend. Avoid plaintext keyring plugins. Leave BMA_BROKER_ACCESS_TOKEN empty because that setting takes precedence.

~~~powershell
$env:BMA_UPSTOX_KEYRING="1"
python -m app.providers.upstox_auth login
python -m app.providers.upstox_auth status
~~~

Complete sign-in on the official Upstox site. Only the local callback receives the one-use code. The local callback validates the state and expires after three minutes. The status command checks local expiry only. Reauthenticate after rejection or the next 03:30 IST boundary and restart the server. To remove the local credential, stop the application and run python -m app.providers.upstox_auth forget. That operation does not revoke the credential at the broker. The application uses read-only endpoints, even if your account has other permissions.

The V3 socket obtains a short-lived authorised endpoint and uses binary LTPC subscriptions with the official SDK's protobuf schema. Only recent trade timestamps qualify for the live quote cache. Health checking a connected provider may start a feed. Current checks are offline and exclude interactive login, account permissions and live ticks.

References include [Upstox access tokens](https://upstox.com/developer/api-documentation/get-token/), the [official V3 feed](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/) and the [NSE instrument master](https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz).
