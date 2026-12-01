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


class RipenessStage(str, Enum):
    MATURE_GREEN = "mature_green"
    BREAKER = "breaker"
    TURNING = "turning"
    PINK = "pink"
    RED = "red"


class MoistureSensorType(str, Enum):
    UNCONFIGURED = "unconfigured"
    SOIL_PREHARVEST = "soil_preharvest"
    CRATE_SURFACE_HUMIDITY = "crate_surface_humidity"
    NONE = "none"


class UserRole(str, Enum):
    FARMER = "farmer"
    ADMIN = "admin"


class SellCategory(str, Enum):
    SELL_FIRST = "SELL_FIRST"
    SELL_SOON = "SELL_SOON"
    HOLD = "HOLD"


class RiskLevel(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


class ConfidenceLevel(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


class UserProfile(BaseModel):
    uid: str
    phone: Optional[str] = None
    email: Optional[str] = None
    name: str = "Farmer"
    village: str = "Varuna"
    district: str = "Mysuru"
    language: str = "en"
    role: UserRole = UserRole.FARMER
    default_market_id: str = "mysuru_apmc"
    moisture_sensor_type: MoistureSensorType = MoistureSensorType.UNCONFIGURED
    moisture_prompt_answered: bool = False
    onboarding_complete: bool = False
    transport_rate_override_inr_km: Optional[float] = None
    simulator_enabled: bool = False


class OnboardingUpdate(BaseModel):
    language: Optional[str] = None
    name: Optional[str] = None
    village: Optional[str] = None
    district: Optional[str] = None
    default_market_id: Optional[str] = None
    moisture_sensor_type: Optional[MoistureSensorType] = None
    moisture_prompt_answered: Optional[bool] = None
    onboarding_complete: Optional[bool] = None
    transport_rate_override_inr_km: Optional[float] = None
    simulator_enabled: Optional[bool] = None


class PhoneOtpRequest(BaseModel):
    phone: str = Field(..., min_length=8, max_length=18)


class PhoneOtpVerify(BaseModel):
    phone: str = Field(..., min_length=8, max_length=18)
    otp: str = Field(..., min_length=4, max_length=8)


class EmailAuthRequest(BaseModel):
    email: str
    password: str = Field(..., min_length=4)
    name: Optional[str] = None
    is_signup: bool = False


class DeviceCreate(BaseModel):
    device_id: str
    crate_id: Optional[str] = None
    sensor_type: str = "DHT22+HX711"
    temp_offset: float = 0.0
    humidity_offset: float = 0.0
    weight_tare: float = 0.0
    weight_scale: float = 1.0


class DeviceCalibrationUpdate(BaseModel):
    temp_offset: Optional[float] = None
    humidity_offset: Optional[float] = None
    weight_tare: Optional[float] = None
    weight_scale: Optional[float] = None
    crate_id: Optional[str] = None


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


class ManualReadingInput(BaseModel):
    crate_id: str
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    weight_kg: Optional[float] = None
    moisture_pct: Optional[float] = None
    light_pct: Optional[float] = None


class CrateCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=80)
    batch_id: Optional[str] = None
    variety: str = "arka_rakshak"
    ripeness_stage: RipenessStage = RipenessStage.TURNING
    harvest_date: str
    initial_weight_kg: float = Field(..., gt=0.1, le=200.0)
    current_weight_kg: Optional[float] = None
    device_id: Optional[str] = None
    farmer_damage_pct: float = Field(0.0, ge=0.0, le=100.0)
    storage_type: str = "ventilated_shed"
    notes: Optional[str] = None


class CrateUpdate(BaseModel):
    label: Optional[str] = None
    variety: Optional[str] = None
    ripeness_stage: Optional[RipenessStage] = None
    current_weight_kg: Optional[float] = None
    device_id: Optional[str] = None
    farmer_damage_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    storage_type: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None


class BatchCreate(BaseModel):
    name: str
    harvest_date: str
    variety: str = "arka_rakshak"
    total_crates: int = Field(1, ge=1)
    initial_kg: float = Field(..., gt=0.0)


class SaleCreate(BaseModel):
    crate_id: str
    batch_id: Optional[str] = None
    market_or_buyer: str
    sold_kg: float = Field(..., gt=0.0)
    price_per_kg_inr: float = Field(..., ge=0.0)
    transport_cost_inr: float = Field(0.0, ge=0.0)
    commission_inr: float = Field(0.0, ge=0.0)
    actual_shelf_life_days: Optional[float] = None
    actual_spoilage_pct: Optional[float] = None


class LossCreate(BaseModel):
    crate_id: str
    batch_id: Optional[str] = None
    spoiled_kg: float = Field(..., gt=0.0)
    estimated_loss_inr: Optional[float] = None
    cause: str
    notes: Optional[str] = None


class NetReturnRequest(BaseModel):
    crate_id: Optional[str] = None
    weight_kg: float = Field(25.0, gt=0.0)
    grade: str = "B"
    risk: RiskLevel = RiskLevel.MEDIUM
    transport_rate_per_km: Optional[float] = None
    flat_transport_override_inr: Optional[float] = None
    shared_crates_in_trip: int = Field(1, ge=1)


class AssistantAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    language: str = "en"
    crate_id: Optional[str] = None


class OutcomeRecordRequest(BaseModel):
    crate_id: str
    rec_id: Optional[str] = None
    farmer_action: str
    actual_shelf_life_days: float = Field(..., ge=0.0, le=60.0)
    actual_spoilage_pct: float = Field(..., ge=0.0, le=100.0)
    actual_price_per_kg: float = Field(..., ge=0.0)
    actual_transport_inr: float = Field(0.0, ge=0.0)
    dominant_cause: Optional[str] = None
