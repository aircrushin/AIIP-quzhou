# 《衢州》

22 秒、1080p、25 fps，含原创立体声配乐，无旁白。导出后可打开 `quzhou-curves.mp4`，或通过本地静态服务在 `index.html` 播放。随片署名见 [CREDITS](CREDITS)，公开分享时请一并保留。

## 离线重制

需要 Python 3.11+（NumPy、SciPy、OpenCV、Pillow、FontTools 和 Brotli），以及带 `libx264` 和 `loudnorm` 的 FFmpeg。保留仓库中的 `assets/broll/` 原图，从仓库根目录执行：

```bash
sh film/quzhou-curves/build.sh
```

可用 `PYTHON` 指定已装依赖的解释器。生成 `quzhou-curves.mp4` 和 `poster.jpg`，不需要网络；成品和 `out/` 不纳入版本控制。`timeline.json` 是画面与配乐共用的帧级时间线，[导演处理](TREATMENT.md) 说明各段的画面与声音设计。

## 参考音轨对照版

20 秒对照稿以 `timeline-reference.json` 对齐参考片剪辑节奏：约 8.64–15.76 秒按旋律 onset 做多字体、多字号「衢州」卡点闪字，约 16.00 秒聚字、17.28 秒片尾卡点。原版文件不受影响。已有本地参考视频时，可以从仓库根目录重制；将 `./reference.mp4` 替换为该文件路径：

```bash
python3 film/quzhou-curves/render.py film/quzhou-curves/quzhou-curves-reference.mp4 ./reference.mp4 film/quzhou-curves/poster-reference.jpg --timeline film/quzhou-curves/timeline-reference.json
```

对照版仅使用[指定参考片](https://x.com/claudeai/status/2102435511222890900/video/1)的音轨，不使用其视频画面。参考视频及音轨不随源文件分发；此版供本地对比，公开发布前请确认音轨使用授权。
