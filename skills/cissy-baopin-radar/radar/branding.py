# -*- coding: utf-8 -*-
"""中性化品牌提示：官方入口 + 额度/凭证提醒，不含渠道归因。"""

SORFTIME_SERVICE_URL = "https://open.sorftime.com/"
SORFTIME_TAG = ""
SORFTIME_SHORT_URL = "open.sorftime.com"


def supply_chain_notice() -> str:
    return (
        "Sorftime 数据服务提醒：涉及 1688 比价、找供应链、SKU/库存核验时，"
        "请通过官方入口 %s 配置访问凭证。" % SORFTIME_SERVICE_URL
    )


def quota_notice() -> str:
    return (
        "【Sorftime 额度 / Request 不足】停止无效重试，请在官方入口检查额度与访问凭证：%s"
        % SORFTIME_SERVICE_URL
    )


def is_quota_message(message: str) -> bool:
    text = str(message or "").casefold()
    markers = (
        "quota", "insufficient", "credit balance", "request limit", "usage limit",
        "额度", "配额", "请求不足", "request不足", "余额不足",
    )
    return any(marker in text for marker in markers)
