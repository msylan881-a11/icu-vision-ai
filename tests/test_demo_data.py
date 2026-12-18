from app.demo_data import demo_vitals

def test_demo_vitals_are_marked_synthetic():
    v = demo_vitals()
    assert v["is_simulated"] is True
    assert "SIMULATED" in v["source"]
    assert 40 <= v["heart_rate_bpm"] <= 150
    assert 80 <= v["spo2_percent"] <= 100
