"""Config flow for Personal Traffic Status."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from .const import (
    CONF_DISTANCE_M,
    CONF_DRIVING_ENTITY,
    CONF_REQUIRED,
    CONF_TRACKERS,
    CONF_WINDOW_MIN,
    DEFAULT_DISTANCE_M,
    DEFAULT_REQUIRED,
    DEFAULT_WINDOW_MIN,
    DOMAIN,
)


class TrafficStatusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="Personal Traffic Status", data=user_input)
        schema = vol.Schema(
            {
                vol.Required(CONF_TRACKERS): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="device_tracker", multiple=True)
                ),
                vol.Optional(CONF_DISTANCE_M, default=DEFAULT_DISTANCE_M): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=50, max=2000, unit_of_measurement="m")
                ),
                vol.Optional(CONF_WINDOW_MIN, default=DEFAULT_WINDOW_MIN): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=1, max=60, unit_of_measurement="min")
                ),
                vol.Optional(CONF_REQUIRED, default=DEFAULT_REQUIRED): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=1, max=10)
                ),
                vol.Optional(CONF_DRIVING_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="binary_sensor")
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)
