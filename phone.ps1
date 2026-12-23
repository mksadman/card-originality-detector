# Runs the service and prints an https://....trycloudflare.com link to open on a phone. Ctrl+C stops everything.
# The review port, 8001, stays on this computer: never point the tunnel at it.
$server = Start-Process "$PSScriptRoot\.venv\Scripts\python.exe" -PassThru -NoNewWindow -ArgumentList `
    "-m uvicorn --factory nid_originality.api:create_app --port 8000"
if ($server.WaitForExit(3000)) { exit 1 }  # it has printed why
try {
    $review = Start-Process "$PSScriptRoot\.venv\Scripts\python.exe" -PassThru -NoNewWindow -ArgumentList `
        "-m uvicorn --factory nid_originality.api:create_review_app --port 8001"
    if ($review.WaitForExit(3000)) { exit 1 }
    cloudflared tunnel --url http://127.0.0.1:8000
}
finally { $server, $review | Where-Object { $_ } | Stop-Process -ErrorAction SilentlyContinue }
