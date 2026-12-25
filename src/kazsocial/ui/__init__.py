"""The staff screens: their contract, and in ``web/`` the screens themselves.

KazSocial serves them itself (:mod:`kazsocial.api.web`): plain HTML, CSS and
JavaScript over the ``/v1`` API, one program to install. The modules here say
what the screens must offer, under which permission, with which title in
English and Arabic. How to add a screen: docs/12-staff-screens.md.

* :mod:`kazsocial.ui.pages`: every page (``ui.page.<id>``).
* :mod:`kazsocial.ui.components`: shared components (``ui.component.<id>``).
* :mod:`kazsocial.ui.features`: app-wide features such as dark mode, RTL and
  Hijri dates (``ui.<feature>``).
* :mod:`kazsocial.ui.accessibility`: the accessibility rules (``a11y.<rule>``).
"""

from __future__ import annotations
