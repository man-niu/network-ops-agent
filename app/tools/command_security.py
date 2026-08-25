import re


HIGH_RISK_PATTERNS = (
    "erase startup-config",
    "write erase",
    "delete vlan",
    "reload",
    "reboot",
    "shutdown",
    "format",
)

MEDIUM_RISK_PATTERNS = (
    "no interface",
    "no ip route",
    "undo interface",
    "undo vlan",
)


def check_command_security(text: str) -> dict:
    normalized = (text or "").lower()
    high = [pattern for pattern in HIGH_RISK_PATTERNS if pattern in normalized]
    medium = [pattern for pattern in MEDIUM_RISK_PATTERNS if pattern in normalized]
    if high:
        return {
            "risk_level": "high",
            "matches": high,
            "message": "检测到可能造成配置丢失、设备重启或业务中断的命令，请人工确认。",
        }
    if medium:
        return {
            "risk_level": "medium",
            "matches": medium,
            "message": "检测到可能修改或删除现有配置的命令，请先备份并确认影响范围。",
        }
    return {"risk_level": "low", "matches": [], "message": "未命中内置高风险命令规则。"}
