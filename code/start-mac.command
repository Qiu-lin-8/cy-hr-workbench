#!/bin/bash
# The offline bundle carries both architectures. A source checkout uses its own venv.
set -eu
umask 077
cd -P "$(dirname "$0")"
support="$HOME/Library/Application Support/CY-HR-Fusion068"
mkdir -p "$support"
if [ -f app/code/standalone.py ]; then
    case "$(/usr/bin/uname -m)" in
        arm64) cpu=aarch64 ;;
        x86_64) cpu=x86_64 ;;
        *) echo "不支持当前处理器类型。"; exit 1 ;;
    esac
    if [ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null || true)" = 1 ]; then
        cpu=aarch64
    fi
    if [ "$cpu" = aarch64 ]; then
        digest=2318799eaf104f8a29bc09a93b0851b05dbbcb4ce9a5f045ddea169c0c7ff3a5
    else
        digest=4925e5aaa9bc77c85302d350b36c1d9def2002996a6bcfa55c88ba6eb318de29
    fi
    archive="app/runtime/$cpu.tar.gz"
    runtime="$support/runtime-$cpu-$digest"
    python="$runtime/python/bin/python3.11"
    if [ ! -x "$python" ]; then
        echo "正在准备本机独立演示环境，请稍候…"
        echo "$digest  $archive" | /usr/bin/shasum -a 256 -c -
        staging="$(/usr/bin/mktemp -d "$support/.unpack.XXXXXX")"
        /usr/bin/tar -xzf "$archive" -C "$staging"
        "$staging/python/bin/python3.11" -I -B -c 'import sqlite3, zlib, decimal'
        if [ ! -d "$runtime" ]; then /bin/mv "$staging" "$runtime"; fi
    fi
    exec "$python" -I -B -X utf8 app/code/standalone.py "$@"
fi
if [ ! -f standalone.py ]; then echo "缺少程序文件，请先完整解压。"; exit 1; fi
envdir="$support/source-venv"
if [ ! -x "$envdir/bin/python3" ]; then
    if ! command -v python3 >/dev/null || ! python3 -c 'import sys;sys.exit(sys.version_info<(3,11))'; then
        echo "源码方式需要 Python 3.11 或更高版本。离线包已自带运行环境。"
        exit 1
    fi
    python3 -m venv "$envdir"
fi
python="$envdir/bin/python3"
if ! "$python" -I -B -c "import openpyxl, defusedxml, et_xmlfile, pypdf" 2>/dev/null; then
    "$python" -m pip install --disable-pip-version-check -r requirements.txt
fi
exec "$python" -I -B -X utf8 standalone.py "$@"
