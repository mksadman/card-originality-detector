# Runs the service and prints an https://....trycloudflare.com link to open on a phone. Ctrl+C stops both.
$server = Start-Process "$PSScriptRoot\.venv\Scripts\python.exe" -PassThru -NoNewWindow -ArgumentList `
    "-m uvicorn --factory nid_originality.api:create_app --port 8000"
try { cloudflared tunnel --url http://127.0.0.1:8000 }
finally { Stop-Process -Id $server.Id -ErrorAction SilentlyContinue }
