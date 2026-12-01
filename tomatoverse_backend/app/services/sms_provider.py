from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict

import httpx

from app.core.config import settings
from app.core.logging_config import logger


class SmsProvider(ABC):
    @abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def send_otp(self, mobile_number: str, otp: str) -> Dict[str, Any]:
        raise NotImplementedError


class DevConsoleSmsProvider(SmsProvider):
    """Explicit DEV MODE fallback when no SMS credentials are configured. Never claims real SMS was sent."""

    def is_configured(self) -> bool:
        return False

    def send_otp(self, mobile_number: str, otp: str) -> Dict[str, Any]:
        is_dev = settings.APP_ENV != "production"
        logger.warning(
            "[DEV MODE - SMS NOT CONFIGURED] Password reset OTP for %s: %s (valid 10 mins)",
            mobile_number,
            otp if is_dev else "******",
        )
        return {
            "delivered": False,
            "mode": "dev_test_mode",
            "provider": "none",
            "banner": "DEV MODE: SMS not configured",
            "dev_otp": otp if is_dev else None,
        }


class Msg91SmsProvider(SmsProvider):
    def is_configured(self) -> bool:
        return bool(settings.MSG91_AUTH_KEY and settings.MSG91_TEMPLATE_ID)

    def send_otp(self, mobile_number: str, otp: str) -> Dict[str, Any]:
        if not self.is_configured():
            return DevConsoleSmsProvider().send_otp(mobile_number, otp)
        url = "https://control.msg91.com/api/v5/otp"
        payload = {
            "template_id": settings.MSG91_TEMPLATE_ID,
            "mobile": f"91{mobile_number}",
            "otp": otp,
        }
        headers = {"authkey": settings.MSG91_AUTH_KEY, "Content-Type": "application/json"}
        resp = httpx.post(url, json=payload, headers=headers, timeout=8.0)
        resp.raise_for_status()
        return {"delivered": True, "mode": "live_sms", "provider": "msg91", "banner": None, "dev_otp": None}


class TwilioSmsProvider(SmsProvider):
    def is_configured(self) -> bool:
        return bool(settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER)

    def send_otp(self, mobile_number: str, otp: str) -> Dict[str, Any]:
        if not self.is_configured():
            return DevConsoleSmsProvider().send_otp(mobile_number, otp)
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
        data = {
            "To": f"+91{mobile_number}",
            "From": settings.TWILIO_FROM_NUMBER,
            "Body": f"Your HARVESTIQ password reset OTP is {otp}. Valid for 10 minutes.",
        }
        resp = httpx.post(url, data=data, auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN), timeout=8.0)
        resp.raise_for_status()
        return {"delivered": True, "mode": "live_sms", "provider": "twilio", "banner": None, "dev_otp": None}


def get_sms_provider() -> SmsProvider:
    if settings.SMS_PROVIDER == "msg91":
        p = Msg91SmsProvider()
        if p.is_configured():
            return p
    elif settings.SMS_PROVIDER == "twilio":
        p = TwilioSmsProvider()
        if p.is_configured():
            return p
    return DevConsoleSmsProvider()
