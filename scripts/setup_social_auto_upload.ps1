#Requires -Version 5.1
# 复用开源多平台自动发布项目 dreammis/social-auto-upload（抖音/小红书/视频号/B站/快手）
$ErrorActionPreference = "Stop"

$root = "D:\AIIP-quzhou\third_party"
$target = Join-Path $root "social-auto-upload"
New-Item -ItemType Directory -Force -Path $root | Out-Null

if (-not (Test-Path $target)) {
    git clone https://github.com/dreammis/social-auto-upload.git $target
} else {
    Write-Host "已存在 $target，跳过 clone。"
}

Set-Location $target
if (-not (Test-Path ".venv")) {
    uv venv --python 3.10 .venv
}
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\playwright.exe install chromium

Write-Host "social-auto-upload 安装完成！"
Write-Host "配合本项目的 output/<campaign_id>/publish_bundle/publish_manifest.json 即可完成多平台定时分发。"
