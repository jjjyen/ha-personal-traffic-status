"""Sensor platform for Personal Traffic Status."""
from __future__ import annotations

import time

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from datetime import timedelta

from .const import (
    CONF_DISTANCE_M,
    CONF_DRIVING_ENTITY,
    CONF_REQUIRED,
    CONF_TRACKERS,
    CONF_WINDOW_MIN,
    DEFAULT_DISTANCE_M,
    DEFAULT_REQUIRED,
    DEFAULT_WINDOW_MIN,
)
from .logic import TrafficLogic

LABELS = {"riding": "騎車中", "driving": "開車中", "stationary": "非移動"}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([TrafficStatusSensor(hass, entry)])


class TrafficStatusSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_name = "個人交通狀態"
    _attr_icon = "mdi:motorbike"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_traffic_status"
        data = entry.data
        self._trackers: list[str] = list(data.get(CONF_TRACKERS, []))
        self._driving_entity = data.get(CONF_DRIVING_ENTITY)
        self._logic = TrafficLogic(
            distance_m=float(data.get(CONF_DISTANCE_M, DEFAULT_DISTANCE_M)),
            window_s=float(data.get(CONF_WINDOW_MIN, DEFAULT_WINDOW_MIN)) * 60,
            required=int(data.get(CONF_REQUIRED, DEFAULT_REQUIRED)),
        )
        self._attr_native_value = LABELS["stationary"]

    async def async_added_to_hass(self) -> None:
        for entity_id in self._trackers:
            state = self.hass.states.get(entity_id)
            if state:
                self._feed(entity_id, state)
        watch = list(self._trackers)
        if self._driving_entity:
            watch.append(self._driving_entity)
        self.async_on_remove(
            async_track_state_change_event(self.hass, watch, self._handle_event)
        )
        self.async_on_remove(
            async_track_time_interval(self.hass, self._tick, timedelta(seconds=30))
        )
        self._refresh()

    def _feed(self, entity_id: str, state) -> None:
        attrs = state.attributes
        self._logic.update(
            entity_id,
            attrs.get("latitude"),
            attrs.get("longitude"),
            attrs.get("gps_accuracy"),
            time.time(),
        )

    @callback
    def _handle_event(self, event: Event) -> None:
        entity_id = event.data["entity_id"]
        new_state = event.data.get("new_state")
        if new_state is not None and entity_id in self._trackers:
            self._feed(entity_id, new_state)
        self._refresh()

    @callback
    def _tick(self, _now) -> None:
        self._refresh()

    @callback
    def _refresh(self) -> None:
        driving = bool(
            self._driving_entity
            and self.hass.states.is_state(self._driving_entity, "on")
        )
        value = LABELS[self._logic.status(time.time(), driving=driving)]
        if value != self._attr_native_value:
            self._attr_native_value = value
            self.async_write_ha_state()

    @property
    def extra_state_attributes(self):
        return {"moving_count": self._logic.moving_count(time.time())}
