
import numpy as np

from page.torque import (
    PipeSection,
    compute_line_weight_kN_per_m,
    solve_soft_tube_distribution,
    buoyancy_coefficient,
)


def _simple_section(length_m):
    q_air, _ = compute_line_weight_kN_per_m(127.0, 101.6)
    return [PipeSection(0.0, length_m, 0.127, 0.1016, q_air)]


def test_hold_segment_matches_closed_form():
    trajectory = [{'start_depth': 0, 'end_depth': 120, 'inclination': 30}]
    sections = _simple_section(200.0)
    fluids = {'rho_outer': 1200.0, 'rho_inner': 900.0, 'rho_steel': 7850.0}
    params = {
        'measured_depth': 120.0,
        'n_points': 8,
        'friction_coef': 0.2,
        'wob_boundary': 100.0,
        'bit_torque': 5.0,
        'surface_torque': 15.0,
        'hole_diameter': 215.9,
        'enable_dls_correction': False,
    }
    result = solve_soft_tube_distribution(trajectory, sections, fluids, params)
    _, q_eff = buoyancy_coefficient(sections[0].od_m, sections[0].id_m, fluids, 60.0, sections[0].line_weight_air)
    expected = -params['wob_boundary'] + q_eff * 120.0 * np.cos(np.radians(30))
    assert np.isclose(result['axial_force'][-1], expected, atol=1e-3)


def test_build_and_drop_segments_follow_sin_cos_rules():
    trajectory = [
        {'start_depth': 0, 'end_depth': 80, 'inclination': 20},
        {'start_depth': 80, 'end_depth': 160, 'inclination': 0},
    ]
    sections = _simple_section(200.0)
    fluids = {'rho_outer': 1500.0, 'rho_inner': 1500.0, 'rho_steel': 7850.0}
    params = {
        'measured_depth': 160.0,
        'n_points': 6,
        'friction_coef': 0.15,
        'wob_boundary': 90.0,
        'bit_torque': 6.0,
        'surface_torque': 10.0,
        'hole_diameter': 215.9,
        'enable_dls_correction': False,
    }
    result = solve_soft_tube_distribution(trajectory, sections, fluids, params)
    _, q_eff = buoyancy_coefficient(sections[0].od_m, sections[0].id_m, fluids, 40.0, sections[0].line_weight_air)
    length = 80.0
    delta_alpha = np.radians(20)
    radius = length / delta_alpha
    expected_build = -params['wob_boundary'] + q_eff * radius * (np.sin(np.radians(20)) - np.sin(0))
    build_value = result['axial_force'][np.searchsorted(result['depth'], 80.0)]
    assert np.isclose(build_value, expected_build, atol=1e-3)
    _, q_eff_drop = buoyancy_coefficient(sections[0].od_m, sections[0].id_m, fluids, 140.0, sections[0].line_weight_air)
    radius_drop = length / delta_alpha
    expected_drop = expected_build + q_eff_drop * radius_drop * (np.sin(0) - np.sin(np.radians(20)))
    final_value = result['axial_force'][-1]
    assert np.isclose(final_value, expected_drop, atol=1e-3)
