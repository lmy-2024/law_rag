"""ModelScope 模型下载：按仓库文件清单流式落到本地缓存，支持断点续传。

只取 sentence-transformers 推理所需文件，跳过 onnx/、imgs/ 等无关目录
（bge-m3 的 onnx 导出分支单独就有 2.2GB，配图另有几 MB）。
"""
from pathlib import Path

import httpx

_SKIP_PREFIXES = ("onnx/", "imgs/")
_SKIP_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif")
_CHUNK = 1 << 20


def _list_files(client: httpx.Client, api: str, model_id: str,
                root: str = "") -> list[tuple[str, int]]:
    r = client.get(f"{api}/api/v1/models/{model_id}/repo/files",
                   params={"Revision": "master", "Root": root})
    r.raise_for_status()
    files: list[tuple[str, int]] = []
    for item in r.json()["Data"]["Files"]:
        path = f"{root}/{item['Name']}" if root else item["Name"]
        if item["Type"] == "tree":
            files.extend(_list_files(client, api, model_id, path))
        else:
            files.append((path, int(item.get("Size") or 0)))
    return files


def _wanted(path: str) -> bool:
    return not (path.startswith(_SKIP_PREFIXES) or path.lower().endswith(_SKIP_SUFFIXES))


def _fetch(client: httpx.Client, api: str, model_id: str, path: str,
           size: int, dest: Path) -> bool:
    """下载单文件并返回是否发生传输；已完整存在则跳过，断点从 .part 续传。"""
    if dest.exists() and dest.stat().st_size == size:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    done = part.stat().st_size if part.exists() else 0
    if done > size:  # 残留文件不可信，重下
        done = 0
        part.unlink(missing_ok=True)
    headers = {"Range": f"bytes={done}-"} if done else {}
    with client.stream("GET", f"{api}/models/{model_id}/resolve/master/{path}",
                       headers=headers) as r:
        r.raise_for_status()
        append = bool(done) and r.status_code == 206
        if not append:
            done = 0
        with part.open("ab" if append else "wb") as fh:
            for chunk in r.iter_raw(_CHUNK):
                fh.write(chunk)
    part.replace(dest)
    return True


def download_model(model_id: str, cache_dir: Path,
                   endpoint: str = "https://modelscope.cn") -> Path:
    """确保 model_id 完整下载到 cache_dir/<model_id>，返回本地模型目录。"""
    api = endpoint.rstrip("/")
    target = cache_dir / model_id.replace("/", "--")
    with httpx.Client(trust_env=False, follow_redirects=True, timeout=600) as client:
        files = [(p, s) for p, s in _list_files(client, api, model_id) if _wanted(p)]
        todo = [(p, s) for p, s in files
                if not (target / p).exists() or (target / p).stat().st_size != s]
        if todo:
            total = sum(s for _, s in todo) / 1e6
            print(f"[modelscope] {model_id}: 待下载 {len(todo)}/{len(files)} 个文件，"
                  f"共 {total:.0f} MB", flush=True)
        for path, size in todo:
            _fetch(client, api, model_id, path, size, target / path)
            print(f"  [modelscope] {path} ({size / 1e6:.1f} MB)", flush=True)
    return target
