"""Config flow: one entry per activity （騎車/開車/...), add as many as needed."""
from __future__ import annotations
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from .const import (CONF_NAME, CONF_VEHICLE_TRACKER, CONF_PHONE_TRACKER,
    CONF_PROXIMITY_M, CONF_MOVE_M, CONF_STATIONARY_MIN,
    CONF_UPDATE_BUTTON, CONF_UPDATE_INTERVAL_MIN,
    DEFAULT_PROXIMITY_M, DEFAULT_MOVE_M, DEFAULT_STATIONARY_MIN,
    DEFAULT_UPDATE_INTERVAL_MIN, DOMAIN)

def _num(mn, mx, unit):
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=mn, max=mx, unit_of_measurement=unit))

def _schema(current, include_identity):
    """Form schema; `current` holds data+options for defaults."""
    fields = {}
    if include_identity:
        tracker = selector.EntitySelector(
            selector.EntitySelectorConfig(domain="device_tracker"))
        fields[vol.Required(CONF_NAME, default=current.get(CONF_NAME, ""))] = \
            selector.TextSelector()
        fields[vol.Required(CONF_VEHICLE_TRACKER,
                            default=current.get(CONF_VEHICLE_TRACKER))] = tracker
        fields[vol.Required(CONF_PHONE_TRACKER,
                            default=current.get(CONF_PHONE_TRACKER))] = tracker
    fields[vol.Optional(CONF_PROXIMITY_M,
                        default=current.get(CONF_PROXIMITY_M, DEFAULT_PROXIMITY_M))] = _num(10, 2000, "m")
    fields[vol.Optional(CONF_MOVE_M,
                        default=current.get(CONF_MOVE_M, DEFAULT_MOVE_M))] = _num(10, 2000, "m")
    fields[vol.Optional(CONF_STATIONARY_MIN,
                        default=current.get(CONF_STATIONARY_MIN, DEFAULT_STATIONARY_MIN))] = _num(1, 60, "min")
    button = selector.EntitySelector(selector.EntitySelectorConfig(domain="button"))
    if current.get(CONF_UPDATE_BUTTON):
        fields[vol.Optional(CONF_UPDATE_BUTTON,
                            default=current[CONF_UPDATE_BUTTON])] = button
    else:
        fields[vol.Optional(CONF_UPDATE_BUTTON)] = button
    fields[vol.Optional(CONF_UPDATE_INTERVAL_MIN,
                        default=current.get(CONF_UPDATE_INTERVAL_MIN,
                                            DEFAULT_UPDATE_INTERVAL_MIN))] = _num(1, 60, "min")
    return vol.Schema(fields)

class TrafficStatusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 2
    async def async_step_user(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
        return self.async_show_form(step_id="user",
                                    data_schema=_schema({}, include_identity=True))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return TrafficStatusOptionsFlow(config_entry)

class TrafficStatusOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry):
        self._config_entry = config_entry

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current = {**self._config_entry.data, **self._config_entry.options}
        return self.async_show_form(step_id="init",
                                    data_schema=_schema(current, include_identity=False))
