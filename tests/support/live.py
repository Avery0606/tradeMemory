"""Resolve only the configured model. Never open or migrate the real session store."""
from tradememory.models.settings import ModelSettings
from tradememory.workspace.location import Location


def active_config():
    location = Location()
    location._read()
    return ModelSettings(location.root, location.original).config()
