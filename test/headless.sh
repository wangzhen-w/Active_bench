#!/usr/bin/env bash
# Opt-in launcher for Linux containers with an empty NVIDIA Vulkan manifest.
set -euo pipefail
cd "$(dirname "$0")/.."
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
driver=$(ldconfig -p | awk '/libGLX_nvidia.so.0 .*x86-64/ { if (!path) path=$NF } END { print path }')
test -f "$driver" || { echo "No NVIDIA GLX driver found" >&2; exit 1; }
printf '{"file_format_version":"1.0.0","ICD":{"library_path":"%s","api_version":"1.3.0"}}\n' "$driver" > "$sandbox/nvidia.json"
export XDG_RUNTIME_DIR="$sandbox" VK_DRIVER_FILES="$sandbox/nvidia.json" VK_ICD_FILENAMES="$sandbox/nvidia.json"
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES="${GPU:-0}" OMP_NUM_THREADS=4 PXR_WORK_THREAD_LIMIT=4
.venv/bin/python -B -u "$@" --renderer-gpu "${GPU:-0}"
