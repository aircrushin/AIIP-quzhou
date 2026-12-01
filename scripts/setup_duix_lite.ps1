#Requires -Version 5.1
$ErrorActionPreference = "Stop"

Write-Host "[1/3] 准备 Duix-Avatar 共享数据目录 D:\heygem_data\face2face\temp ..."
New-Item -ItemType Directory -Force -Path "D:\heygem_data\face2face\temp" | Out-Null

Write-Host "[2/3] 检查 Docker 服务状态..."
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Error "Docker Desktop 尚未启动。请先打开 Docker Desktop 并等待左下角变绿后重新运行本脚本。"
    exit 1
}

Write-Host "[3/3] 启动成熟开源数字人视频引擎 Duix-Avatar Lite (8383端口)..."
Set-Location "D:\AIIP-quzhou"
docker compose -f docker-compose.duix-lite.yml up -d

Write-Host "完成！请等待首次拉取/加载模型完成后运行："
Write-Host "  .venv\Scripts\python.exe -m quzhou_ip.cli doctor"
Write-Host "然后放好数字人母版视频 assets\avatar\quyouli_base.mp4，即可用 --avatar duix_avatar 生成真人级口播视频。"
