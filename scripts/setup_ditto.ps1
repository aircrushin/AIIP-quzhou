#Requires -Version 5.1
# 复用蚂蚁集团开源项目 antgroup/ditto-talkinghead（PyTorch 版，适配 RTX 4060 Ti 8GB 端到端全脸音频驱动）
$ErrorActionPreference = "Stop"

$root = "D:\AIIP-quzhou\third_party"
$target = Join-Path $root "ditto-talkinghead"
New-Item -ItemType Directory -Force -Path $root | Out-Null

if (-not (Test-Path (Join-Path $target "stream_pipeline_offline.py"))) {
    git clone --depth 1 https://github.com/antgroup/ditto-talkinghead.git $target
} else {
    Write-Host "已存在 $target，跳过克隆。"
}

$venvDir = Join-Path $target ".venv"
if (-not (Test-Path $venvDir)) {
    uv venv --python 3.10 --seed $venvDir
}
$py = Join-Path $venvDir "Scripts\python.exe"

Write-Host "正在安装 PyTorch CUDA 12.1 与 Ditto TalkingHead PyTorch 推理依赖..."
uv pip install --python $py torch==2.4.1 torchvision==0.19.1 --index-url https://download.pytorch.org/whl/cu121
uv pip install --python $py "numpy<2" librosa tqdm filetype imageio imageio-ffmpeg opencv-python-headless scikit-image scipy einops onnxruntime mediapipe huggingface_hub

Write-Host "正在从 HuggingFace 下载 Ditto PyTorch 权重（约 2.3 GB）..."
& $py -c "from huggingface_hub import snapshot_download; snapshot_download(repo_id='digital-avatar/ditto-talkinghead', local_dir=r'$target\checkpoints', allow_patterns=['ditto_cfg/v0.4_hubert_cfg_pytorch.pkl', 'ditto_pytorch/**'])"

Write-Host "Ditto TalkingHead 部署完成！现可使用 --avatar ditto 生成全脸自然表情数字人视频。"
