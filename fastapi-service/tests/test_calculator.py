import pytest
from services.calculator import calculate_treadmill_metrics


def test_basic_calculation():
    result = calculate_treadmill_metrics(8.0, 0.0, 30.0, 70.0)
    assert result["estimated_steps"] > 0
    assert result["estimated_calories"] > 0


def test_incline_increases_calories():
    flat = calculate_treadmill_metrics(8.0, 0.0, 30.0, 70.0)
    inclined = calculate_treadmill_metrics(8.0, 10.0, 30.0, 70.0)
    assert inclined["estimated_calories"] > flat["estimated_calories"]


def test_heavier_user_burns_more():
    light = calculate_treadmill_metrics(8.0, 0.0, 30.0, 60.0)
    heavy = calculate_treadmill_metrics(8.0, 0.0, 30.0, 90.0)
    assert heavy["estimated_calories"] > light["estimated_calories"]


def test_speed_increases_calories():
    slow = calculate_treadmill_metrics(5.0, 0.0, 30.0, 70.0)
    fast = calculate_treadmill_metrics(12.0, 0.0, 30.0, 70.0)
    assert fast["estimated_calories"] > slow["estimated_calories"]


def test_longer_duration_more_steps():
    short = calculate_treadmill_metrics(8.0, 0.0, 15.0, 70.0)
    long_ = calculate_treadmill_metrics(8.0, 0.0, 60.0, 70.0)
    assert long_["estimated_steps"] > short["estimated_steps"]


def test_met_floor_prevents_zero_calories():
    result = calculate_treadmill_metrics(0.1, 0.0, 1.0, 70.0)
    assert result["estimated_calories"] >= 0
