"""The admin web app's contract: its pages, shared components, features and accessibility rules.

The web app itself is a separate front end; this package says what it must
offer, under which permission, with which title in English and Arabic.

* :mod:`kazsocial.ui.pages`: every page (``ui.page.<id>``).
* :mod:`kazsocial.ui.components`: shared components (``ui.component.<id>``).
* :mod:`kazsocial.ui.features`: app-wide features such as dark mode, RTL and
  Hijri dates (``ui.<feature>``).
* :mod:`kazsocial.ui.accessibility`: the accessibility rules (``a11y.<rule>``).
"""

from __future__ import annotations
