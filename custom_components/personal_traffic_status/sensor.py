"""Sensor: one per config entry （騎車/開車/...)."""
from __future__ import annotations
import time
from datetime import timedelta
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from .const import (CONF_NAME, CONF_VEHICLE_TRACKER, CONF_PHONE_TRACKER,
    CONF_PROXIMITY_M, CONF_MOVE_M, CONF_STATIONARY_MIN,
    DEFAULT_PROXIMITY_M, DEFAULT_MOVE_M, DEFAULT_STATIONARY_MIN)
from .logic import PairLogic

LABELS={"active":"執行中","inactive":"非執行中"}

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([PairStatusSensor(hass, entry)])

class PairStatusSensor(SensorEntity):
    _attr_has_entity_name=True
    _attr_icon="mdi:map-marker-distance"
    def __init__(self, hass, entry):
        self.hass=hass; self._entry=entry
        self._attr_unique_id=f"{entry.entry_id}_pair_status"
        d=entry.data
        self._attr_name=d.get(CONF_NAME,"個人交通狀態")
        self._roles={d[CONF_VEHICLE_TRACKER]:"vehicle", d[CONF_PHONE_TRACKER]:"phone"}
        self._logic=PairLogic(
            proximity_m=float(d.get(CONF_PROXIMITY_M,DEFAULT_PROXIMITY_M)),
            move_m=float(d.get(CONF_MOVE_M,DEFAULT_MOVE_M)),
            stationary_s=float(d.get(CONF_STATIONARY_MIN,DEFAULT_STATIONARY_MIN))*60)
        self._attr_native_value=LABELS["inactive"]
    async def async_added_to_hass(self):
        for eid in self._roles:
            st=self.hass.states.get(eid)
            if st: self._feed(eid,st)
        self.async_on_remove(async_track_state_change_event(self.hass,list(self._roles),self._handle))
        self.async_on_remove(async_track_time_interval(self.hass,self._tick,timedelta(seconds=30)))
        self._refresh()
    def _feed(self,eid,state):
        a=state.attributes
        # Feed the point's own timestamp, not arrival time: the logic
        # only judges distance on time-aligned points, and seeding both
        # trackers as "now" would fabricate alignment.
        ts=state.last_updated.timestamp() if state.last_updated else time.time()
        self._logic.update(self._roles[eid],a.get("latitude"),a.get("longitude"),a.get("gps_accuracy"),ts)
    @callback
    def _handle(self,event):
        ns=event.data.get("new_state")
        if ns is not None: self._feed(event.data["entity_id"],ns)
        self._refresh()
    @callback
    def _tick(self,_now): self._refresh()
    @callback
    def _refresh(self):
        v=LABELS[self._logic.status(time.time())]
        if v!=self._attr_native_value:
            self._attr_native_value=v; self.async_write_ha_state()
    @property
    def extra_state_attributes(self):
        d=self._logic.distance_m()
        aligned=self._logic.aligned_distance_m()
        return {"distance_m": round(d) if d is not None else None,
                "aligned_distance_m": round(aligned) if aligned is not None else None,
                "vehicle_tracker": self._entry.data.get(CONF_VEHICLE_TRACKER),
                "phone_tracker": self._entry.data.get(CONF_PHONE_TRACKER)}
