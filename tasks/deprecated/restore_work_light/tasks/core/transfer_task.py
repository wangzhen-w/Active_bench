import numpy as np


def in_rack(rack, slots, spares, fits):
    """Match each spare to a distinct seat on the current rack, in any order."""
    used = set()
    for name, world in spares.items():
        local = np.linalg.solve(rack, world)
        i = int(np.argmin(np.linalg.norm(slots[:, :3, 3] - local[:3, 3], axis=1)))
        if i in used or not fits(name, np.linalg.solve(slots[i], local)):
            return False
        used.add(i)
    return True
