"""Sensor: one per config entry （騎車/開車/...)."""
from __future__ import annotations
import logging
import time
from datetime import datetime, timedelta, timezone
from homeassistant.components.sensor import SensorEntity
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from .const import (CONF_NAME, CONF_VEHICLE_TRACKER, CONF_PHONE_TRACKER,
    CONF_PROXIMITY_M, CONF_MOVE_M, CONF_STATIONARY_MIN,
    CONF_UPDATE_BUTTON, CONF_UPDATE_INTERVAL_MIN,
    DEFAULT_PROXIMITY_M, DEFAULT_MOVE_M, DEFAULT_STATIONARY_MIN,
    DEFAULT_UPDATE_INTERVAL_MIN)
from .logic import PairLogic, RefreshLogic, haversine_m

_LOGGER = logging.getLogger(__name__)
LABELS={"active":"執行中","inactive":"非執行中"}

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([PairStatusSensor(hass, entry),
                        PairDistanceSensor(hass, entry)])

class PairDistanceSensor(SensorEntity):
    """Vehicle-phone distance in metres (2026-12-24 user ask:
    a dedicated White-phone distance sensor). Raw latest-point
    distance; aligned value rides as an attribute on the status
    sensor."""
    _attr_has_entity_name=True
    _attr_icon="mdi:map-marker-distance"
    _attr_native_unit_of_measurement="m"
    _attr_device_class="distance"
    _attr_state_class="measurement"
    def __init__(self,hass,entry):
        self.hass=hass
        d={**entry.data,**entry.options}
        self._attr_unique_id=f"{entry.entry_id}_pair_distance"
        self._attr_name=f"{d.get(CONF_NAME,'個人交通狀態')}距離"
        self._trackers=[d[CONF_VEHICLE_TRACKER],d[CONF_PHONE_TRACKER]]
        self._attr_native_value=None
    async def async_added_to_hass(self):
        self.async_on_remove(async_track_state_change_event(
            self.hass,self._trackers,self._handle))
        self._recompute()
    @callback
    def _handle(self,_event):
        self._recompute()
    @callback
    def _recompute(self):
        pts=[]
        for eid in self._trackers:
            st=self.hass.states.get(eid)
            if st is None: return
            lat=st.attributes.get("latitude"); lon=st.attributes.get("longitude")
            if lat is None or lon is None: return
            pts.append((lat,lon))
        v=round(haversine_m(*pts[0],*pts[1]))
        if v!=self._attr_native_value:
            self._attr_native_value=v; self.async_write_ha_state()

class PairStatusSensor(SensorEntity):
    _attr_has_entity_name=True
    _attr_icon="mdi:map-marker-distance"
    def __init__(self, hass, entry):
        self.hass=hass; self._entry=entry
        self._attr_unique_id=f"{entry.entry_id}_pair_status"
        d={**entry.data, **entry.options}
        self._config=d
        self._attr_name=d.get(CONF_NAME,"個人交通狀態")
        self._roles={d[CONF_VEHICLE_TRACKER]:"vehicle", d[CONF_PHONE_TRACKER]:"phone"}
        self._logic=PairLogic(
            proximity_m=float(d.get(CONF_PROXIMITY_M,DEFAULT_PROXIMITY_M)),
            move_m=float(d.get(CONF_MOVE_M,DEFAULT_MOVE_M)),
            stationary_s=float(d.get(CONF_STATIONARY_MIN,DEFAULT_STATIONARY_MIN))*60)
        self._update_button=d.get(CONF_UPDATE_BUTTON) or None
        interval_min=float(d.get(CONF_UPDATE_INTERVAL_MIN,DEFAULT_UPDATE_INTERVAL_MIN))
        self._refresh=RefreshLogic(interval_s=interval_min*60) if self._update_button else None
        # Update-location button per role, derived from tracker id
        # (device_tracker.white -> button.white_update_location);
        # configured vehicle button wins for the vehicle role.
        self._role_buttons={}
        for eid,role in self._roles.items():
            self._role_buttons[role]=f"button.{eid.split('.',1)[1]}_update_location"
        if self._update_button:
            self._role_buttons["vehicle"]=self._update_button
        self._last_candidate_press={}
        self._attr_native_value=LABELS["inactive"]
    async def async_added_to_hass(self):
        for eid in self._roles:
            st=self.hass.states.get(eid)
            if st: self._feed(eid,st)
        self.async_on_remove(async_track_state_change_event(self.hass,list(self._roles),self._handle))
        self.async_on_remove(async_track_time_interval(self.hass,self._tick,timedelta(seconds=30)))
        self._refresh_status()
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
        self._refresh_status()
    @callback
    def _tick(self,_now):
        self._press_before_stationary_check()
        self._refresh_status()
        self._maybe_press_refresh()
    @callback
    def _press_before_stationary_check(self):
        """While active and a tracker looks stopped, press its
        update-location button (throttled 2 min/role) so a fresh
        point arrives before the 5-min stationary exit check."""
        now=time.time()
        for role in self._logic.refresh_candidates(now):
            if now-self._last_candidate_press.get(role,0)<120:
                continue
            btn=self._role_buttons.get(role)
            st=self.hass.states.get(btn) if btn else None
            # unknown is normal for SmartThings buttons; only
            # missing/unavailable skips
            if st is None or st.state==STATE_UNAVAILABLE:
                continue
            self._last_candidate_press[role]=now
            _LOGGER.debug("pressing %s before stationary check (%s)",btn,role)
            self.hass.async_create_task(self.hass.services.async_call(
                "button","press",{"entity_id":btn}))
    @callback
    def _refresh_status(self):
        v=LABELS[self._logic.status(time.time())]
        if v!=self._attr_native_value:
            self._attr_native_value=v; self.async_write_ha_state()
    @callback
    def _maybe_press_refresh(self):
        """Press the vehicle update-location button while 非執行中."""
        if self._refresh is None:
            return
        st=self.hass.states.get(self._update_button)
        available=st is not None and st.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
        if not available:
            _LOGGER.debug("refresh button %s unavailable, skipping", self._update_button)
        if self._refresh.should_press(time.time(),
                                      active=self._logic.active,
                                      button_available=available):
            _LOGGER.debug("pressing %s (entry inactive)", self._update_button)
            self.hass.async_create_task(self.hass.services.async_call(
                "button", "press", {"entity_id": self._update_button}))
            self.async_write_ha_state()
    @property
    def extra_state_attributes(self):
        d=self._logic.distance_m()
        aligned=self._logic.aligned_distance_m()
        attrs={"distance_m": round(d) if d is not None else None,
                "aligned_distance_m": round(aligned) if aligned is not None else None,
                "vehicle_tracker": self._config.get(CONF_VEHICLE_TRACKER),
                "phone_tracker": self._config.get(CONF_PHONE_TRACKER)}
        if self._update_button:
            attrs["update_button"]=self._update_button
            last=self._refresh.last_press_ts if self._refresh else None
            attrs["last_refresh_press"]=(
                datetime.fromtimestamp(last, tz=timezone.utc).isoformat()
                if last is not None else None)
        return attrs
