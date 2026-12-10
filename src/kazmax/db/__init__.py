"""The legacy migrations, and the register of every table.

``migrations/*.sql`` creates the tables that have not yet moved into a module (docs/08-modules.md).
:mod:`kazmax.db.registry` says what each table is, legacy or a module's. The storage module finds and
applies every migration (:mod:`kazmax.modules.storage.services.migrations`), binds the tenant to each
transaction (:mod:`kazmax.modules.storage.services.repository`) and dumps, restores and drills
(:mod:`kazmax.modules.storage.services.backup`).
"""

from __future__ import annotations
