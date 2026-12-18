import random
from datetime import datetime, timezone

def demo_vitals():
    # Entirely synthetic values for UI testing; never clinical measurements.
    return {
        "source": "SIMULATED — NOT A MEDICAL DEVICE",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "heart_rate_bpm": random.randint(68, 92),
        "spo2_percent": random.randint(95, 99),
        "systolic_mmhg": random.randint(110, 128),
        "diastolic_mmhg": random.randint(68, 82),
        "temperature_c": round(random.uniform(36.4, 37.2), 1),
        "is_simulated": True
    }
