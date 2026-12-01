from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SourceBadge(str, Enum):
    LIVE = "LIVE"
    MANUAL = "MANUAL"
    SAMPLE = "SAMPLE"
    ESTIMATE = "ESTIMATE"
    SIMULATED = "SIMULATED"


class UserRole(str, Enum):
    FARMER = "farmer"
    BUYER = "buyer"
    ADMIN = "admin"


class PublicUserRole(str, Enum):
    FARMER = "farmer"
    BUYER = "buyer"


class MoistureSensorType(str, Enum):
    UNCONFIGURED = "unconfigured"
    SOIL_PREHARVEST = "soil_preharvest"
    CRATE_SURFACE_HUMIDITY = "crate_surface_humidity"
    NONE = "none"


class RipenessStage(str, Enum):
    GREEN = "mature_green"
    BREAKER = "breaker"
    TURNING = "turning"
    PINK = "pink"
    RED = "red"


# ---- Auth: Mobile + Password + Forgot Password OTP ----

class MobileRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    mobile_number: str = Field(..., min_length=10, max_length=18)
    password: str = Field(..., min_length=8, max_length=100)
    confirm_password: str = Field(..., min_length=8, max_length=100)
    district: str = Field(..., min_length=2, max_length=80)
    state: str = Field(..., min_length=2, max_length=80)
    role: PublicUserRole
    preferred_language: str = Field(default="en", max_length=8)


class MobileLoginRequest(BaseModel):
    mobile_number: str = Field(..., min_length=10, max_length=18)
    password: str = Field(..., min_length=1, max_length=100)
    role: PublicUserRole


class ForgotPasswordRequest(BaseModel):
    mobile_number: str = Field(..., min_length=10, max_length=18)


class ForgotPasswordVerify(BaseModel):
    mobile_number: str = Field(..., min_length=10, max_length=18)
    otp: str = Field(..., min_length=6, max_length=6)


class ForgotPasswordReset(BaseModel):
    mobile_number: str = Field(..., min_length=10, max_length=18)
    otp: str = Field(..., min_length=6, max_length=6)
    new_password: str = Field(..., min_length=8, max_length=100)
    confirm_password: str = Field(..., min_length=8, max_length=100)


class LegacyMobileSetupRequest(BaseModel):
    mobile_number: str = Field(..., min_length=10, max_length=18)
    password: str = Field(..., min_length=8, max_length=100)
    confirm_password: str = Field(..., min_length=8, max_length=100)


class ProfileUpdate(BaseModel):
    language: Optional[str] = None
    preferred_language: Optional[str] = None
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    village: Optional[str] = Field(default=None, max_length=100)
    district: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=80)
    default_market_id: Optional[str] = None
    moisture_sensor_type: Optional[MoistureSensorType] = None
    moisture_prompt_answered: Optional[bool] = None
    onboarding_complete: Optional[bool] = None
    transport_rate_override_inr_km: Optional[float] = Field(default=None, ge=0.0, le=500.0)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=100)
    new_password: str = Field(..., min_length=8, max_length=100)
    confirm_password: str = Field(..., min_length=8, max_length=100)


class MobileChangeRequestOtp(BaseModel):
    new_mobile_number: str = Field(..., min_length=10, max_length=18)


class MobileChangeVerify(BaseModel):
    new_mobile_number: str = Field(..., min_length=10, max_length=18)
    otp: str = Field(..., min_length=6, max_length=6)


# ---- Module 1: HarvestVision ----

class BatchCreateRequest(BaseModel):
    batch_name: str = Field(..., min_length=2, max_length=120)
    variety: str = Field(default="arka_rakshak", min_length=2, max_length=60)
    harvest_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    quantity_crates: int = Field(..., ge=1, le=500)
    initial_weight_kg: float = Field(..., gt=0.5, le=25000.0)
    location: str = Field(default="Varuna, Mysuru", min_length=2, max_length=120)
    state: Optional[str] = Field(default=None, max_length=80)
    ripeness_stage: RipenessStage = RipenessStage.TURNING
    grade: str = Field(default="B", pattern=r"^[ABC]$")
    defect_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    storage_type: str = Field(default="ventilated_shed", max_length=60)
    notes: Optional[str] = Field(default=None, max_length=500)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


class BatchUpdateRequest(BaseModel):
    batch_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    variety: Optional[str] = Field(default=None, min_length=2, max_length=60)
    harvest_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    quantity_crates: Optional[int] = Field(default=None, ge=1, le=500)
    location: Optional[str] = Field(default=None, max_length=120)
    ripeness_stage: Optional[RipenessStage] = None
    grade: Optional[str] = Field(default=None, pattern=r"^[ABC]$")
    defect_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    storage_type: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=500)
    reason: Optional[str] = Field(default=None, max_length=200)


class ManualGradeRequest(BaseModel):
    grade: str = Field(..., pattern=r"^[ABC]$")
    ripeness_stage: Optional[RipenessStage] = None
    defect_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    notes: Optional[str] = Field(default=None, max_length=300)


class BatchPublishRequest(BaseModel):
    published: bool
    published_quantity_kg: Optional[float] = Field(default=None, gt=0.0, le=25000.0)
    asking_price_per_kg_inr: Optional[float] = Field(default=None, gt=0.0, le=500.0)


# ---- Protected Sensor Ingestion + Module 2: FreshGuard ----

class ReadingIngest(BaseModel):
    device_id: str
    crate_id: Optional[str] = None
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    weight_kg: Optional[float] = None
    moisture_pct: Optional[float] = None
    light_pct: Optional[float] = None
    source: SourceBadge = SourceBadge.LIVE
    recorded_at: Optional[str] = None


class DeviceCreateRequest(BaseModel):
    device_id: str = Field(..., min_length=2, max_length=64)
    sensor_type: str = Field(default="DHT22+HX711", max_length=60)
    temp_offset: float = 0.0
    humidity_offset: float = 0.0
    weight_tare: float = 0.0
    weight_scale: float = 1.0


class DeviceBatchLinkRequest(BaseModel):
    device_id: str = Field(..., min_length=2, max_length=64)
    batch_id: str = Field(..., min_length=3, max_length=64)
    crate_label: Optional[str] = Field(default=None, max_length=80)


class AlertThresholdUpdate(BaseModel):
    temp_high_c: float = Field(default=30.0, ge=15.0, le=50.0)
    temp_critical_c: float = Field(default=34.0, ge=20.0, le=55.0)
    temp_low_c: float = Field(default=10.0, ge=-2.0, le=20.0)
    humidity_high_pct: float = Field(default=95.0, ge=50.0, le=100.0)
    humidity_low_pct: float = Field(default=75.0, ge=20.0, le=90.0)
    sudden_weight_drop_pct: float = Field(default=3.5, ge=0.5, le=50.0)
    offline_minutes: float = Field(default=15.0, ge=1.0, le=1440.0)


class ManualFreshGuardReading(BaseModel):
    batch_id: str
    temperature_c: Optional[float] = Field(default=None, ge=-5.0, le=65.0)
    humidity_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    weight_kg: Optional[float] = Field(default=None, gt=0.1, le=25000.0)
    moisture_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)


# ---- Module 3: MandiConnect ----

class ManualMarketPriceRequest(BaseModel):
    market_id: str
    variety: str = Field(default="all", max_length=60)
    grade: str = Field(..., pattern=r"^[ABC]$")
    price_per_kg_inr: float = Field(..., gt=0.0, le=500.0)
    recorded_at: Optional[str] = None


class BuyerCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    buyer_type: str = Field(..., min_length=2, max_length=60)
    contact: str = Field(..., min_length=6, max_length=30)
    whatsapp: Optional[str] = None
    location: str = Field(..., min_length=2, max_length=120)
    district: str = Field(default="Mysuru", max_length=80)
    distance_km: float = Field(default=12.0, ge=0.0, le=500.0)
    accepted_grades: List[str] = Field(default_factory=lambda: ["A", "B"])
    accepted_quantity_kg: float = Field(..., gt=0.0, le=50000.0)
    min_quantity_kg: float = Field(default=10.0, ge=1.0, le=10000.0)
    notes: Optional[str] = Field(default=None, max_length=300)


class OfferCreateRequest(BaseModel):
    buyer_id: Optional[str] = None
    batch_id: Optional[str] = None
    grade: str = Field(default="B", pattern=r"^[ABC]$")
    variety: str = Field(default="all", max_length=60)
    price_per_kg_inr: float = Field(..., gt=0.0, le=500.0)
    quantity_kg: float = Field(..., gt=0.0, le=50000.0)
    valid_until: str
    pickup_terms: str = Field(default="farm_pickup", pattern=r"^(farm_pickup|mandi_drop|buyer_hub|delivery)$")
    delivery_cost_inr: float = Field(default=0.0, ge=0.0, le=50000.0)
    note: Optional[str] = Field(default=None, max_length=300)


class OfferRespondRequest(BaseModel):
    action: str = Field(..., pattern=r"^(accept|reject|counter)$")
    counter_price_per_kg_inr: Optional[float] = Field(default=None, gt=0.0, le=500.0)
    counter_quantity_kg: Optional[float] = Field(default=None, gt=0.0, le=50000.0)
    counter_note: Optional[str] = Field(default=None, max_length=300)


class NetReturnCalcRequest(BaseModel):
    batch_id: Optional[str] = None
    quantity_kg: float = Field(default=100.0, gt=0.0, le=50000.0)
    grade: str = Field(default="B", pattern=r"^[ABC]$")
    risk_level: str = Field(default="Medium", pattern=r"^(Low|Medium|High)$")
    transport_rate_per_km: Optional[float] = Field(default=None, ge=0.0, le=200.0)
    shared_trips_count: int = Field(default=1, ge=1, le=20)


# ---- Module 5: SmartLogistics ----

class TransportOptionCreateRequest(BaseModel):
    vehicle_type: str = Field(..., min_length=2, max_length=80)
    capacity_kg: float = Field(..., gt=0.0, le=50000.0)
    rate_per_km_inr: float = Field(..., ge=0.0, le=500.0)
    flat_fee_inr: float = Field(default=0.0, ge=0.0, le=20000.0)
    loading_charge_inr: float = Field(default=100.0, ge=0.0, le=10000.0)
    base_location: str = Field(default="Mysuru", max_length=120)
    contact: Optional[str] = Field(default=None, max_length=40)


class TransportRequestCreate(BaseModel):
    batch_id: str
    pickup_location: str = Field(..., min_length=2, max_length=120)
    destination: str = Field(..., min_length=2, max_length=120)
    destination_district: str = Field(default="Mysuru", max_length=80)
    quantity_kg: float = Field(..., gt=0.0, le=50000.0)
    required_datetime: str
    window_hours: float = Field(default=4.0, ge=1.0, le=48.0)
    requirements: Optional[str] = Field(default=None, max_length=300)
    vehicle_id: Optional[str] = None
    estimated_distance_km: float = Field(default=15.0, gt=0.0, le=1000.0)


class TransportStatusUpdate(BaseModel):
    status: str = Field(..., pattern=r"^(Requested|Confirmed|In Transit|Delivered)$")
    notes: Optional[str] = Field(default=None, max_length=300)


class CompletedSaleCreate(BaseModel):
    batch_id: str
    buyer_or_market: str = Field(..., min_length=2, max_length=150)
    target_type: str = Field(default="mandi", pattern=r"^(mandi|buyer_offer|direct)$")
    target_id: Optional[str] = None
    quantity_kg: float = Field(..., gt=0.0, le=50000.0)
    price_per_kg_inr: float = Field(..., ge=0.0, le=500.0)
    transport_cost_inr: float = Field(default=0.0, ge=0.0, le=100000.0)
    commission_inr: float = Field(default=0.0, ge=0.0, le=100000.0)
    quality_discount_inr: float = Field(default=0.0, ge=0.0, le=100000.0)
    delivery_id: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


class AssistantAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    language: str = "en"
    batch_id: Optional[str] = None
