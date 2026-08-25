COMMANDS = {
    "cisco": {"show vlan", "show vlan brief", "show ip route", "show interfaces"},
    "huawei": {"display vlan", "display interface brief", "display ip routing-table"},
    "h3c": {"display vlan", "display interface brief", "display ip routing-table"},
    "juniper": {"show vlans", "show interfaces terse", "show route"},
    "ruijie": {"show vlan", "show interfaces status"},
}


def lookup_device_capability(vendor: str | None, platform: str | None, command: str) -> dict:
    normalized_vendor = (vendor or "").lower()
    normalized_command = (command or "").strip().lower()
    if not normalized_vendor:
        return {"status": "unknown", "reason": "未识别设备厂商，无法确认命令适用范围。"}
    supported = COMMANDS.get(normalized_vendor, set())
    if normalized_command in supported:
        return {"status": "supported", "reason": f"{normalized_vendor}/{platform or 'unknown'} 支持该命令。"}
    if any(normalized_command.startswith(item) for item in supported):
        return {"status": "supported", "reason": f"{normalized_vendor}/{platform or 'unknown'} 可能支持该命令族。"}
    return {"status": "unknown", "reason": "知识库中没有足够信息确认该命令的平台兼容性。"}
