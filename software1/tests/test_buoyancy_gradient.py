
import numpy as np

from page.torque import buoyancy_coefficient


def test_buoyancy_changes_with_fluid_density():
    od = 0.127
    id_val = 0.1016
    fluids_light = {'rho_outer': 1200.0, 'rho_inner': 900.0, 'rho_steel': 7850.0}
    fluids_heavy = {'rho_outer': 1500.0, 'rho_inner': 1100.0, 'rho_steel': 7850.0}
    b_light, q_light = buoyancy_coefficient(od, id_val, fluids_light, depth=500, q_air=None)
    b_heavy, q_heavy = buoyancy_coefficient(od, id_val, fluids_heavy, depth=500, q_air=None)
    assert b_heavy < b_light
    assert q_heavy < q_light


def test_hydraulic_gradient_adjusts_effective_weight():
    od = 0.127
    id_val = 0.0
    fluids = {
        'rho_outer': 1300.0,
        'rho_inner': 1300.0,
        'rho_steel': 7850.0,
        'gradient_outer': 0.5,  # kg/m^4
        'gradient_inner': -0.5,
    }
    _, q_top = buoyancy_coefficient(od, id_val, fluids, depth=0, q_air=None)
    _, q_bottom = buoyancy_coefficient(od, id_val, fluids, depth=300, q_air=None)
    assert q_bottom > q_top
