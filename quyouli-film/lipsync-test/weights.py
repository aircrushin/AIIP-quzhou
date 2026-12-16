"""Fetch or verify pinned public ONNX files. No local media is accessed here."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import sys
import time
from urllib.request import Request, urlopen
import zlib

HERE = Path(__file__).resolve().parent
MODELS = {
    'wav2lip_gan_96': ('3.0.0', 145175489, '8e804de2ae264fdfad607339846dabcc728d84191e2fc3433b156c40c83f906c', 'eef07a97'),
    'edtalk_256': ('3.3.0', 270681365, 'c4dd933458814f280b9b4b94a6d6bd73a103ce8db9a531542831327c0a14d43e', '6f02c3fc'),
}


def model_path(name):
    return HERE / 'assets' / ('ranges-' + name) / (name + '.onnx')


def verify(name, path):
    _, size, sha, crc = MODELS[name]
    if not path.is_file() or path.is_symlink() or path.stat().st_size != size:
        raise ValueError(f'{name}: missing, linked or incomplete')
    hasher, c = hashlib.sha256(), 0
    with path.open('rb') as fp:
        for block in iter(lambda: fp.read(1024 ** 2), b''):
            hasher.update(block)
            c = zlib.crc32(block, c)
    if hasher.hexdigest() != sha or f'{c:08x}' != crc:
        raise ValueError(f'{name}: checksum mismatch')
    print(name, size, hasher.hexdigest(), f'{c:08x}', 'verified', flush=True)
    return path


def download(name):
    version, size, *_ = MODELS[name]
    dest = model_path(name)
    if dest.exists():
        return verify(name, dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.parent.is_symlink():
        raise ValueError('Unexpected download directory')
    urls = [f'https://github.com/facefusion/facefusion-assets/releases/download/models-{version}/{name}.onnx',
            f'https://huggingface.co/facefusion/models-{version}/resolve/main/{name}.onnx']
    step = 4 * 1024 ** 2
    started = time.monotonic()

    def get_part(i):
        first, last = i * step, min((i + 1) * step, size) - 1
        path = dest.parent / f'{i:04d}.part'
        if path.is_symlink():
            raise ValueError('Unexpected symlink')
        for retry in range(5):
            n = path.stat().st_size if path.exists() else 0
            if n == last - first + 1:
                return path
            start = first + n
            if start > last:
                raise ValueError('Bad part size')
            req = Request(urls[(retry+i) % 2], headers={'Range': f'bytes={start}-{last}',
                'Accept-Encoding': 'identity', 'User-Agent': 'ModelDownload/1.0'})
            try:
                with urlopen(req, timeout=25) as r:
                    if not r.url.startswith('https://') or r.status != 206 or r.getheader('Content-Range') != f'bytes {start}-{last}/{size}':
                        raise ValueError('Range mismatch')
                    with path.open('ab') as w:
                        while start <= last:
                            data = r.read(min(128 * 1024, last + 1 - start))
                            if not data:
                                break
                            w.write(data)
                            start += len(data)
                            if time.monotonic() - started > 515:
                                raise RuntimeError('Time budget exhausted; rerun to resume')
                if start == last + 1:
                    return path
            except (OSError, ValueError) as e:
                print(name, i, 'retry', retry+1, type(e).__name__, getattr(e, 'code', ''), flush=True)
        raise RuntimeError(f'{name} part {i} incomplete')

    with ThreadPoolExecutor(max_workers=4) as workers:
        parts = list(workers.map(get_part, range((size+step-1)//step)))
    assembled = dest.with_suffix('.assembling')
    with assembled.open('xb') as out:
        for part in parts:
            out.write(part.read_bytes())
    verify(name, assembled)
    assembled.rename(dest)
    for part in parts:
        part.unlink()
    print(name, 'elapsed seconds:', round(time.monotonic()-started, 2), flush=True)
    return dest


if __name__ == '__main__':
    for name in sys.argv[1:]:
        download(name)
