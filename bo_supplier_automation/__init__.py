# -*- coding: utf-8 -*-

from .hooks import patch_load_modules, post_init_hook  # noqa: F401

patch_load_modules()

from . import models
from . import tests
