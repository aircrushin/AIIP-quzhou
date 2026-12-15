# 《衢州的弧线》

22 秒、1080p、25 fps，含原创立体声配乐，无旁白。导出后可打开 `quzhou-curves.mp4`，或通过本地静态服务在 `index.html` 播放。随片署名见 [CREDITS](CREDITS)，公开分享时请一并保留。

## 离线重制

需要 Python 3.11+（NumPy、SciPy、OpenCV、Pillow、FontTools 和 Brotli），以及带 `libx264` 和 `loudnorm` 的 FFmpeg。保留仓库中的 `assets/broll/` 原图，从仓库根目录执行：

```bash
sh quzhou-curves/build.sh
```

可用 `PYTHON` 指定已装依赖的解释器。生成 `quzhou-curves.mp4` 和 `poster.jpg`，不需要网络；成品和 `out/` 不纳入版本控制。`timeline.json` 是画面与配乐共用的帧级时间线，[导演处理](TREATMENT.md) 说明各段的画面与声音设计。
