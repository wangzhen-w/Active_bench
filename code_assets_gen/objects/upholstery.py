"""Tailored upholstery over the nominal foam cores of the sofa. Dimensions in mm."""

import numpy as np
from manifold3d import Manifold, Mesh


def _perimeter(width, depth, radius):
    """Sample the straight runs and quarter turns separately, with matching knots at every loft."""
    runs = []
    for i, (x, y) in enumerate(((width, depth), (-width, depth), (-width, -depth), (width, -depth))):
        a = (i+np.arange(7)/7.) * np.pi/2
        runs.append((x, y) + radius*np.column_stack((np.cos(a), np.sin(a))))
        if i % 2:
            start, end = (x + np.sign(x)*radius, y), (x + np.sign(x)*radius, -y)
        else:
            start, end = (x, y + np.sign(y)*radius), (-x, y + np.sign(y)*radius)
        runs.append(np.linspace(start, end, max(5, int((depth if i%2 else width)/13)), endpoint=False))
    return np.vstack(runs)


def _loft(rows, closed=False):
    """Loft a set of matching rings, either capped or cyclic for the corded welt."""
    points = np.vstack(rows)
    n = len(rows[0])
    a = np.arange(len(points) if closed else len(points)-n)
    b = np.roll(a.reshape(-1, n), -1, axis=1).ravel()
    c, d = (a+n) % len(points), (b+n) % len(points)
    faces = [np.column_stack((a, b, c)), np.column_stack((c, b, d))]
    if not closed:
        # Centre fans keep the triangles well conditioned along long straight runs.
        a, b = a[:n], b[:n]
        start = len(points) - n
        faces += [np.column_stack((b, a, np.full(n, start+n))),
                  np.column_stack((a+start, b+start, np.full(n, start+n+1)))]
        points = np.vstack((points, rows[0].mean(axis=0), rows[-1].mean(axis=0)))
    return Manifold(Mesh(points.astype('float32'), np.vstack(faces).astype('uint32')))


def slipcover(m, name, pos, size, radius, fabric):
    """Rounded foam returns, crown and local gathering at the upper seam.

    The rear of the sofa faces the working shelf. Keep the rear face straight and the
    drape on the seat side of the back cushions, away from the power cords.
    """
    x, y, z = pos
    a, b, h = np.array(size)*.5
    roll = min(35., radius*.74)
    # Fitted cloth lies over the dry foam and rounds the bevels.
    def section(inset, height, scale=1.):
        xy = _perimeter(a-radius, b-radius, radius+.35-inset)*scale
        u, v = xy.T
        phase = .034*(v+y)+.019*u
        # Small folds die out quickly away from corners.
        gathers = (.65*np.sin(phase*2.3) + .35*np.sin(phase*4.7)) * np.cos(.052*height+.61*phase)
        crown = .48 + .14*gathers
        if name.startswith("Bolster"):
            # A pair of shallow depressions where the cover is fastened to the filling.
            tuft = sum(np.exp(-((v-centre)**2+(height-22)**2)/2340.) for centre in (-177, 177))
            rise = 19.*np.clip(1-(v/b)**4, 0, 1) * np.clip(1-(height/h)**4, 0, 1)
            xy[:, 0] += np.clip((u/a)**3, 0, 1) * (rise*(1-.83*tuft) + 1.9*(1+gathers))
            crown += 8.5*(1-scale**2) + 2.7*(1 + gathers)
        elif name.startswith("Seat"):
            crown += (1-scale**2)*9*np.clip((u+150)/120, 0, 1)
        else:
            crown += (1-scale**2)*3
        height = height+crown if height > 0 else height-.15
        return np.column_stack((xy, np.broadcast_to(height, (len(xy),)))) + pos

    angles = np.linspace(0, np.pi/2, 9)
    layers = [section(roll*(1-np.cos(t)), -h+roll*(1-np.sin(t))) for t in angles[::-1]]
    layers.extend(section(0, height) for height in np.linspace(-h+roll, h-roll, int(h/8)+2)[1:-1])
    layers.extend(section(roll*(1-np.cos(t)), h-roll*(1-np.sin(t))) for t in angles)
    layers.extend(section(roll, h, scale) for scale in np.linspace(.94, .07, 16))
    cloth = _loft(layers)
    m.detail(name+"Upholstery", cloth, fabric, angle=68)

    # Form a continuous 3.6 mm welt at the start of the shoulder. Its centre line
    # follows the deformed cushion around each corner instead of cutting across it.
    line = section(0, h-roll)
    tangent = np.roll(line, -1, 0) - np.roll(line, 1, 0)
    normal = np.cross(tangent, [0, 0, 1])
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    cord = _loft([line + 1.8*np.cos(t)*normal + [0, 0, 1.8*np.sin(t)]
                  for t in np.arange(10)*np.pi/5], closed=True)
    m.detail(name+"Welt", cord, "Piping", angle=58)
