"""Group detailed visual cues by how the robot obtains the missing evidence."""

from typing import Literal

CueKind = Literal["hidden", "viewpoint", "glare", "probe", "tool"]

CATEGORY_BY_CUE = {
    "hidden": "viewpoint",
    "viewpoint": "viewpoint",
    "glare": "viewpoint",
    "probe": "probe",
    "tool": "tool",
}
CATEGORY_LABELS = {"viewpoint": "主动视角", "probe": "主动试探", "tool": "借物感知"}
