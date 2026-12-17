"""Sensori Zepp Health."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass)
from homeassistant.const import PERCENTAGE, UnitOfLength, UnitOfTime, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ZeppCoordinator

BPM = "bpm"
M = SensorStateClass.MEASUREMENT


@dataclass(frozen=True, kw_only=True)
class ZeppSensorDescription(SensorEntityDescription):
    attrs: tuple[str, ...] = ()


SENSORS: tuple[ZeppSensorDescription, ...] = (
    # Attività
    ZeppSensorDescription(key="steps", name="Passi", icon="mdi:shoe-print",
                          native_unit_of_measurement="passi", state_class=SensorStateClass.TOTAL_INCREASING,
                          attrs=("steps_goal", "date")),
    ZeppSensorDescription(key="distance", name="Distanza", device_class=SensorDeviceClass.DISTANCE,
                          native_unit_of_measurement=UnitOfLength.METERS, state_class=SensorStateClass.TOTAL_INCREASING),
    ZeppSensorDescription(key="calories", name="Calorie", icon="mdi:fire",
                          native_unit_of_measurement="kcal", state_class=SensorStateClass.TOTAL_INCREASING),
    # Cuore
    ZeppSensorDescription(key="heart_rate", name="Frequenza cardiaca", icon="mdi:heart-pulse",
                          native_unit_of_measurement=BPM, state_class=M, attrs=("heart_rate_time",)),
    ZeppSensorDescription(key="resting_hr", name="Frequenza a riposo", icon="mdi:heart",
                          native_unit_of_measurement=BPM, state_class=M),
    ZeppSensorDescription(key="max_hr", name="Frequenza massima", icon="mdi:heart-flash",
                          native_unit_of_measurement=BPM, state_class=M),
    ZeppSensorDescription(key="pai_total", name="PAI", icon="mdi:run-fast", state_class=M,
                          attrs=("pai_daily",)),
    # Sonno
    ZeppSensorDescription(key="sleep_total", name="Sonno totale", icon="mdi:sleep",
                          device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.MINUTES,
                          state_class=M, attrs=("sleep_score",)),
    ZeppSensorDescription(key="sleep_deep", name="Sonno profondo", icon="mdi:power-sleep",
                          device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.MINUTES, state_class=M),
    ZeppSensorDescription(key="sleep_light", name="Sonno leggero", icon="mdi:weather-night",
                          device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.MINUTES, state_class=M),
    ZeppSensorDescription(key="sleep_rem", name="Sonno REM", icon="mdi:eye-outline",
                          device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.MINUTES, state_class=M),
    ZeppSensorDescription(key="sleep_awake", name="Sveglio nella notte", icon="mdi:eye",
                          device_class=SensorDeviceClass.DURATION, native_unit_of_measurement=UnitOfTime.MINUTES, state_class=M),
    ZeppSensorDescription(key="sleep_start", name="Addormentato alle", device_class=SensorDeviceClass.TIMESTAMP),
    ZeppSensorDescription(key="sleep_end", name="Sveglia alle", device_class=SensorDeviceClass.TIMESTAMP),
    # Stress / SpO2
    ZeppSensorDescription(key="stress", name="Stress", icon="mdi:head-alert", state_class=M,
                          attrs=("stress_time",)),
    ZeppSensorDescription(key="stress_avg", name="Stress medio", icon="mdi:head-heart", state_class=M,
                          attrs=("stress_min", "stress_max", "stress_relax_pct", "stress_normal_pct",
                                 "stress_medium_pct", "stress_high_pct")),
    ZeppSensorDescription(key="spo2", name="SpO2", icon="mdi:water-percent",
                          native_unit_of_measurement=PERCENTAGE, state_class=M,
                          attrs=("spo2_time", "spo2_odi", "spo2_sleep_score")),
    # Diagnostica
    ZeppSensorDescription(key="last_sync", name="Ultima sincronizzazione",
                          device_class=SensorDeviceClass.TIMESTAMP, entity_category=EntityCategory.DIAGNOSTIC),
)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: ZeppCoordinator = entry.runtime_data
    async_add_entities(ZeppSensor(coordinator, d) for d in SENSORS)


class ZeppSensor(CoordinatorEntity[ZeppCoordinator], SensorEntity):
    _attr_has_entity_name = True
    entity_description: ZeppSensorDescription

    def __init__(self, coordinator: ZeppCoordinator, description: ZeppSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        uid = coordinator.entry.unique_id or coordinator.entry.entry_id
        self._attr_unique_id = f"{uid}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, uid)}, name="Amazfit T-Rex 3",
            manufacturer="Zepp Health", model="Cloud Zepp",
            entry_type=DeviceEntryType.SERVICE)

    @property
    def native_value(self):
        return (self.coordinator.data or {}).get(self.entity_description.key)

    @property
    def extra_state_attributes(self):
        d = self.coordinator.data or {}
        attrs = {a: d.get(a) for a in self.entity_description.attrs if d.get(a) is not None}
        return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in attrs.items()} or None
