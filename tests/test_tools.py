from app.tools.command_security import check_command_security
from app.tools.device_capability import lookup_device_capability


def test_destructive_command_is_high_risk():
    result = check_command_security("erase startup-config")
    assert result["risk_level"] == "high"
    assert result["matches"]


def test_known_huawei_command_is_supported():
    result = lookup_device_capability("huawei", "vrp", "display vlan")
    assert result["status"] == "supported"
