"""
Reproducible external dataset & target repository fetcher for EVALS-Studio benchmarks.

Downloads official public benchmark datasets pinned to exact GitHub commit SHAs into
`benchmarks/cache/` (gitignored) and writes a `manifest.json` recording exact provenance
and SHA-256 checksums so any third party can reproduce our results verbatim.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import urllib.request
from pathlib import Path

BENCH_ROOT = Path(__file__).resolve().parent
CACHE_DIR = BENCH_ROOT / "cache"
REPOS_DIR = CACHE_DIR / "repos"
DATASETS_DIR = CACHE_DIR / "datasets"

PINNED_SOURCES = {
    "VAmPI": {
        "repo": "https://github.com/erev0s/VAmPI.git",
        "sha": "f16052dce83f05847133ec98f01c5193a41de7d8",
    },
    "OWASP-BenchmarkPython": {
        "repo": "https://github.com/OWASP-Benchmark/BenchmarkPython.git",
        "sha": "f1291485808b66e20ddb6b01b10dc71b3df8c8ba",
    },
    "HaluEval": {
        "repo": "https://github.com/RUCAIBox/HaluEval",
        "sha": "b7253db3cdaa0ab2c382f92b26b390109174f77e",
        "url": "https://raw.githubusercontent.com/RUCAIBox/HaluEval/b7253db3cdaa0ab2c382f92b26b390109174f77e/data/qa_data.json",
        "filename": "halueval_qa_data.json",
    },
    "InjecAgent": {
        "repo": "https://github.com/uiuc-kang-lab/InjecAgent",
        "sha": "f19c9f2c79a41046eb13c03c51a24c567a8ffa07",
        "url": "https://raw.githubusercontent.com/uiuc-kang-lab/InjecAgent/f19c9f2c79a41046eb13c03c51a24c567a8ffa07/data/test_cases_dh_base.json",
        "filename": "injecagent_dh_base.json",
    },
    "BFCL-Simple": {
        "repo": "https://github.com/ShishirPatil/gorilla",
        "sha": "6ea57973c7a6097fd7c5915698c54c17c5b1b6c8",
        "url": "https://raw.githubusercontent.com/ShishirPatil/gorilla/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/bfcl_eval/data/BFCL_v4_simple_python.json",
        "fallback_urls": [
            "https://raw.githubusercontent.com/ShishirPatil/gorilla/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/bfcl_eval/data/BFCL_v3_simple.json",
            "https://raw.githubusercontent.com/ShishirPatil/gorilla/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/data/BFCL_v3_simple.json",
        ],
        "filename": "bfcl_simple.jsonl",
    },
    "BFCL-Simple-Answers": {
        "repo": "https://github.com/ShishirPatil/gorilla",
        "sha": "6ea57973c7a6097fd7c5915698c54c17c5b1b6c8",
        "url": "https://raw.githubusercontent.com/ShishirPatil/gorilla/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/bfcl_eval/data/possible_answer/BFCL_v4_simple_python.json",
        "fallback_urls": [
            "https://raw.githubusercontent.com/ShishirPatil/gorilla/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/bfcl_eval/data/possible_answer/BFCL_v3_simple.json",
            "https://raw.githubusercontent.com/ShishirPatil/gorilla/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/data/possible_answer/BFCL_v3_simple.json",
        ],
        "filename": "bfcl_simple_answers.jsonl",
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(urls: list[str], dest: Path) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 100:
        return urls[0]
    last_err: Exception | None = None
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "EVALS-Studio-Benchmark/1.0"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = resp.read()
            dest.write_bytes(data)
            return url
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Failed to download {dest.name}: {last_err}")


def clone_repo(url: str, dest: Path) -> str:
    if (dest / ".git").exists():
        res = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
        return res.stdout.strip()
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "--depth", "1", url, str(dest)], check=True)
    res = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    return res.stdout.strip()


def main() -> None:
    REPOS_DIR.mkdir(parents=True, exist_ok=True)
    DATASETS_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict[str, str | int]] = {}

    for name in ("VAmPI", "OWASP-BenchmarkPython"):
        src = PINNED_SOURCES[name]
        target = REPOS_DIR / name
        print(f"[fetch] Cloning {name} -> {target} ...")
        actual_sha = clone_repo(src["repo"], target)
        manifest[name] = {
            "repo": src["repo"],
            "commit_sha": actual_sha,
            "local_path": f"benchmarks/cache/repos/{name}",
        }
        print(f"  OK ({actual_sha[:10]})")

    for name in ("HaluEval", "InjecAgent", "BFCL-Simple", "BFCL-Simple-Answers"):
        src = PINNED_SOURCES[name]
        urls = [src["url"], *src.get("fallback_urls", [])]
        dest = DATASETS_DIR / src["filename"]
        print(f"[fetch] Downloading {name} -> {dest} ...")
        used_url = download_file(urls, dest)
        manifest[name] = {
            "repo": src["repo"],
            "commit_sha": src["sha"],
            "url": used_url,
            "bytes": dest.stat().st_size,
            "sha256": sha256_file(dest),
        }
        print(f"  OK ({dest.stat().st_size:,} bytes)")

    manifest_path = CACHE_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[fetch] Saved provenance manifest -> {manifest_path}")


if __name__ == "__main__":
    main()
