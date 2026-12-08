# Local pointing-detail experiment
In PowerShell, from the repository root:
```powershell
$env:LIVE_POINTING_DETAIL = "on"
uv run --extra recognition uvicorn server.app:app --host 0.0.0.0 --port 8000
```
Use the existing .env and API key. Point for 1.5 seconds, lower your hand,
then point at another detail. Four pilot targets: candy vendor, lower-right
spectator's hand, dark rock and bright mist. Test each at least three times,
plus ambiguous/unsupported points and unknown paintings. Verify that repeated
points on the same artwork yield different grounded Korean explanations.
Record latency and misses separately from artwork recognition accuracy.
To disable, stop the server and run `Remove-Item Env:LIVE_POINTING_DETAIL`.
Offline tests: `uv run --extra recognition python -m unittest discover -s tests -p "test_pointing*.py"`.
