
import numpy as np

from page.core import ANCFDynamicsCalculator


def test_whirling_ratio_sign_matches_direction():
    calc = ANCFDynamicsCalculator()
    time = np.linspace(0, 2 * np.pi, 200)
    n_steps = len(time)
    velocity = np.zeros((n_steps, 2, 3))
    velocity[:, 0, 1] = -np.sin(time)
    velocity[:, 0, 2] = np.cos(time)
    velocity[:, 1, 1] = np.sin(time)
    velocity[:, 1, 2] = -np.cos(time)
    lateral_disp = np.ones((n_steps, 2)) * 0.05

    ratios = calc._calculate_whirling_ratio(time, velocity, 120, lateral_disp)
    assert ratios[0] > 0
    assert ratios[1] < 0
