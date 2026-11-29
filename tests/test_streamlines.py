import numpy as np

from paramfabric.solvers import post


def graded_cloud():
    """Cells growing smoothly with distance from the origin, like a graded CFD mesh."""
    distance = [0.0]
    while distance[-1] < 1.0:
        distance.append(distance[-1] + 0.01 + 0.15 * distance[-1])
    distance = np.array(distance)
    xs = np.r_[-distance[:0:-1], distance]
    sizes = 0.01 + 0.15 * np.abs(xs)
    centres = np.array([[x, y * s, z * s] for x, s in zip(xs, sizes) for y in range(-2, 3) for z in range(-2, 3)])
    return centres, np.repeat(sizes, 25)


def test_lines_cross_the_coarse_far_field():
    centres, sizes = graded_cloud()
    velocity = np.tile([1.0, 0.0, 0.0], (len(centres), 1))
    seed = np.array([[-0.95, 0.0, 0.0]])
    lines = post.streamlines(centres, velocity, seed, step=0.02, max_steps=200, max_gap=2.5 * sizes)
    assert lines[0][-4] > 0.5  # x at the end of the line, well past the fine region
    # one figure taken from the median cell, which is what used to happen, stops it at the seed
    assert not post.streamlines(centres, velocity, seed, step=0.02, max_steps=200, max_gap=2.5 * 0.01)


def test_lines_still_stop_at_a_solid():
    # a slab of missing cells, as a body would leave, in an otherwise fine mesh
    centres = np.mgrid[-0.2:0.2:0.01, -0.05:0.05:0.01, -0.05:0.05:0.01].reshape(3, -1).T
    centres = centres[np.abs(centres[:, 0]) > 0.05]
    velocity = np.tile([1.0, 0.0, 0.0], (len(centres), 1))
    lines = post.streamlines(centres, velocity, np.array([[-0.19, 0.0, 0.0]]), step=0.005, max_steps=200, max_gap=np.full(len(centres), 0.025))
    assert lines[0][-4] < 0.0
