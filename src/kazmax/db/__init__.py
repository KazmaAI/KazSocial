"""The database: migrations for every table of every area, the register of tables, and their helpers.

``migrations/*.sql`` creates every table in docs/06-architecture.md, in order. :mod:`kazmax.db.registry`
says what each table is; :mod:`kazmax.db.runner` finds and applies the migrations;
:mod:`kazmax.db.repository` is the base of every Postgres store, binding the tenant to each transaction;
:mod:`kazmax.db.backup` dumps, restores and drills.
"""

from __future__ import annotations
