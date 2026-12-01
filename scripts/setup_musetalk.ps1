#Requires -Version 5.1
# 复用腾讯开源项目 TMElyralab/MuseTalk 1.5（免 Docker，适合 RTX 4060 Ti 8GB 直接推理）
$ErrorActionPreference = "Stop"

$root = "D:\AIIP-quzhou\third_party"
$target = Join-Path $root "MuseTalk"
New-Item -ItemType Directory -Force -Path $root | Out-Null

if (-not (Test-Path (Join-Path $target "scripts\inference.py"))) {
    $zip = Join-Path $root "MuseTalk.zip"
    Invoke-WebRequest -Uri "https://github.com/TMElyralab/MuseTalk/archive/refs/heads/main.zip" -OutFile $zip -TimeoutSec 120
    Expand-Archive -Path $zip -DestinationPath $root -Force
    Rename-Item (Join-Path $root "MuseTalk-main") "MuseTalk"
} else {
    Write-Host "已存在 $target，跳过下载。"
}

Set-Location $target
if (-not (Test-Path ".venv")) {
    uv venv --python 3.10 --seed .venv
}
Write-Host "正在安装 PyTorch 2.0.1 (CUDA 11.8) 与 MuseTalk 1.5 推理依赖及预编译 mmcv 2.0.1..."
.venv\Scripts\python.exe -m pip install torch==2.0.1+cu118 torchvision==0.15.2+cu118 torchaudio==2.0.2+cu118 --index-url https://download.pytorch.org/whl/cu118
.venv\Scripts\python.exe -m pip install setuptools==75.8.2 numpy==1.23.5 pillow==10.4.0 diffusers==0.30.2 accelerate==0.28.0 opencv-python==4.9.0.80 soundfile==0.12.1 transformers==4.39.2 huggingface_hub==0.30.2 librosa==0.11.0 einops==0.8.1 omegaconf ffmpeg-python "imageio[ffmpeg]" tqdm "requests>=2.31.0" mmengine==0.10.5 https://download.openmmlab.com/mmcv/dist/cu118/torch2.0.0/mmcv-2.0.1-cp310-cp310-win_amd64.whl terminaltables json_tricks munkres shapely pycocotools xtcocotools
.venv\Scripts\python.exe -m pip install --no-deps mmdet==3.1.0 mmpose==1.1.0

if (Test-Path "download_v15_weights.py") {
    D:\AIIP-quzhou\.venv\Scripts\python.exe download_v15_weights.py
}
Write-Host "MuseTalk 1.5 部署完成！现可使用 --avatar musetalk 生成真人口型同步视频。"
