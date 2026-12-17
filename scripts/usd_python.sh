#!/usr/bin/env bash
# Use the Python bindings shipped with the pinned simulator, without starting Kit.
set -euo pipefail
cd "$(dirname "$0")/.."
python="$PWD/.venv/bin/python"
cache="$PWD/.venv/lib/python3.11/site-packages/isaacsim/extscache"
bindings=("$cache"/omni.usd.libs-*)
physx=("$cache"/omni.usd.schema.physx-*)
if [[ ${#bindings[@]} != 1 || ! -d "${bindings[0]}/pxr" ]]; then
    echo "Expected one Isaac Sim USD bindings directory in .venv" >&2
    exit 1
fi
# Robot joint state APIs need their schema registered before the first USD stage
# is opened. Loading the schema does not start the simulator or create a GPU context.
if [[ ${#physx[@]} != 1 || ! -f "$physx/plugins/PhysxSchema/resources/plugInfo.json" ]]; then
    echo "Expected one Isaac Sim PhysxSchema bindings directory in .venv" >&2
    exit 1
fi
export LD_LIBRARY_PATH="$(dirname "$(readlink -f "$python")")/../lib:$bindings/bin:$bindings/lib:$physx/bin${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PYTHONPATH="$PWD:$bindings:$physx${PYTHONPATH:+:$PYTHONPATH}"
export PXR_PLUGINPATH_NAME="$physx/plugins/PhysxSchema/resources${PXR_PLUGINPATH_NAME:+:$PXR_PLUGINPATH_NAME}"
exec "$python" -B "$@"
