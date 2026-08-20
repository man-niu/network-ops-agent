def matches_metadata(
    metadata: dict,
    *,
    vendor: str | None = None,
    platform: str | None = None,
) -> bool:
    vendor_value = (metadata.get("vendor") or "").lower()
    platform_value = (metadata.get("platform") or "").lower()
    vendor_ok = not vendor or vendor.lower() == vendor_value or not vendor_value
    platform_ok = not platform or platform.lower() == platform_value or not platform_value
    return vendor_ok and platform_ok
