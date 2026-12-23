"""Config flow: one entry per activity （騎車/開車/...), add as many as needed."""
from __future__ import annotations
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from .const import (CONF_NAME, CONF_VEHICLE_TRACKER, CONF_PHONE_TRACKER,
    CONF_PROXIMITY_M, CONF_MOVE_M, CONF_STATIONARY_MIN,
    DEFAULT_PROXIMITY_M, DEFAULT_MOVE_M, DEFAULT_STATIONARY_MIN, DOMAIN)

class TrafficStatusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 2
    async def async_step_user(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
        tracker = selector.EntitySelector(selector.EntitySelectorConfig(domain="device_tracker"))
        num = lambda mn,mx,unit: selector.NumberSelector(selector.NumberSelectorConfig(min=mn,max=mx,unit_of_measurement=unit))
        schema = vol.Schema({
            vol.Required(CONF_NAME): selector.TextSelector(),
            vol.Required(CONF_VEHICLE_TRACKER): tracker,
            vol.Required(CONF_PHONE_TRACKER): tracker,
            vol.Optional(CONF_PROXIMITY_M, default=DEFAULT_PROXIMITY_M): num(10,2000,"m"),
            vol.Optional(CONF_MOVE_M, default=DEFAULT_MOVE_M): num(10,2000,"m"),
            vol.Optional(CONF_STATIONARY_MIN, default=DEFAULT_STATIONARY_MIN): num(1,60,"min"),
        })
        return self.async_show_form(step_id="user", data_schema=schema)
