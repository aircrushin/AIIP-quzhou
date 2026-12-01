param(
    [int]$Port = 8765,
    [ValidateSet("cloudflare", "tailscale")]
    [string]$Mode = "cloudflare",
    [string]$Token = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

if ($Token) {
    $env:QUZHOU_STUDIO_TOKEN = $Token
    Write-Host "[安全] 已启用生成接口口令保护 (QUZHOU_STUDIO_TOKEN)" -ForegroundColor Yellow
}

$listening = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
$studioProc = $null
if (-not $listening) {
    Write-Host "[1/2] 正在启动本地「衢有礼」AI 内容工坊 (http://127.0.0.1:$Port)..." -ForegroundColor Cyan
    $studioProc = Start-Process -FilePath "$RepoRoot\.venv\Scripts\quzhou-ip.exe" `
        -ArgumentList "studio", "--host", "127.0.0.1", "--port", "$Port" `
        -WorkingDirectory $RepoRoot -PassThru -NoNewWindow

    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/api/health" -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) { $ready = $true; break }
        } catch {}
    }
    if (-not $ready) {
        throw "本地 Studio 启动超时，请检查端口 $Port"
    }
    Write-Host "[1/2] 本地 Studio 已就绪 (PID=$($studioProc.Id))" -ForegroundColor Green
} else {
    Write-Host "[1/2] 检测到端口 $Port 已有 Studio 运行，直接复用。" -ForegroundColor Green
}

try {
    if ($Mode -eq "tailscale") {
        Write-Host "[2/2] 正在通过 Tailscale Funnel 暴露固定公网 HTTPS 域名..." -ForegroundColor Cyan
        tailscale funnel $Port
    } else {
        $cf = Join-Path $RepoRoot "tools\cloudflared.exe"
        if (-not (Test-Path $cf)) {
            $cmd = Get-Command cloudflared -ErrorAction SilentlyContinue
            if ($cmd) {
                $cf = $cmd.Source
            } else {
                New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot "tools") | Out-Null
                Write-Host "[2/2] 正在下载 cloudflared.exe..." -ForegroundColor Cyan
                Invoke-WebRequest -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile $cf
            }
        }
        Write-Host "[2/2] 正在建立 Cloudflare 公网 HTTPS 隧道 (按 Ctrl+C 停止)..." -ForegroundColor Cyan
        & $cf tunnel --url "http://127.0.0.1:$Port" --no-autoupdate
    }
} finally {
    if ($studioProc -and -not $studioProc.HasExited) {
        Stop-Process -Id $studioProc.Id -Force -ErrorAction SilentlyContinue
    }
}
