#!/bin/bash
# Bộ công cụ K5 cho Claude: cài trên Mac (và Linux). Không cần mật khẩu máy, Homebrew hay tài khoản nào.
# Mọi thứ nằm trong ~/.k5_studio, kỹ năng nằm trong ~/.claude/skills/k5-*. Gỡ: ~/.k5_studio/k5 go-bo
set -euo pipefail
K5="${K5_STUDIO_HOME:-$HOME/.k5_studio}"
NGUON="${K5_NGUON:-https://codeload.github.com/vietndj/k5/tar.gz/refs/heads/main}"
mkdir -p "$K5/bin"
echo "[1/4] Tải bộ công cụ K5..."
rm -rf "$K5/goi_moi"; mkdir -p "$K5/goi_moi"
if [ -d "$NGUON" ]; then cp -R "$NGUON/." "$K5/goi_moi/"
else curl -fsSL --retry 3 "$NGUON" | tar -xz -C "$K5/goi_moi" --strip-components 1; fi
[ -f "$K5/goi_moi/may/cai.py" ] || { echo "LỖI: gói tải về bị thiếu. Chạy lại lệnh này."; exit 1; }
rm -rf "$K5/goi"; mv "$K5/goi_moi" "$K5/goi"
echo "[2/4] Chuẩn bị Python riêng, không đụng Python của máy..."
export UV_CACHE_DIR="$K5/uv_cache" UV_PYTHON_INSTALL_DIR="$K5/python" UV_LINK_MODE=copy
if [ ! -x "$K5/bin/uv" ]; then
  curl -fsSL --retry 3 https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$K5/bin" sh >/dev/null
fi
[ -x "$K5/venv/bin/python" ] || "$K5/bin/uv" venv -q --python 3.12 --python-preference only-managed "$K5/venv"
echo "[3/4] Cài thư viện dựng video (lần đầu khoảng 2-5 phút)..."
"$K5/bin/uv" pip install -q --upgrade --only-binary :all: --python "$K5/venv/bin/python" -r "$K5/goi/requirements.txt"
rm -rf "$K5/uv_cache"
echo "[4/4] Đặt kỹ năng vào Claude và tự kiểm..."
PYTHONUTF8=1 "$K5/venv/bin/python" "$K5/goi/may/cai.py"
