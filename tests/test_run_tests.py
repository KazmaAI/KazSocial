"""The test runner's split. An install into this interpreter does not share it."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: Every test that installs into, or uninstalls from, ``sys.executable``.
_NAMED = (
    "tests/test_module_template.py::test_each_template_installs_and_checks_clean",
    "tests/test_module_template.py::test_the_old_deletion_body_fails_the_check",
    "tests/test_module_template.py::test_a_tombstone_that_accepts_text_fails_the_check",
    "tests/test_module_template.py::test_a_trigger_that_clears_every_row_fails_the_check",
    "tests/test_module_template.py::test_a_constrained_schema_is_placeable_with_a_declared_fixture",
    "tests/test_module_template.py::test_a_pattern_constrained_content_column_is_proved_with_its_value",
    "tests/test_module_template.py::test_the_whole_check_takes_a_module_that_keeps_copies",
    "tests/test_module_template.py::test_rows_does_not_exempt_a_content_column_from_the_deletion_proof",
    "tests/test_module_template.py::test_a_malformed_fixture_is_refused_in_both_languages",
    "tests/test_module_template.py::test_a_write_policy_that_ignores_the_tenant_fails_the_check",
    "tests/test_module_template.py::test_a_delete_the_owner_cannot_make_fails_the_check",
    "tests/test_module_template.py::test_an_outside_import_and_a_made_permit_fail_the_check",
    "tests/test_module_template.py::test_an_action_that_accepts_a_non_covering_permit_fails_the_check",
    "tests/test_module_template.py::test_a_refusal_that_is_not_row_security_fails_the_check",
    "tests/test_module_template.py::test_a_reassignment_refused_by_another_constraint_is_not_row_security",
    "tests/test_module_template.py::test_a_permission_error_is_not_row_security",
    "tests/test_module_template.py::test_a_table_the_check_did_not_see_fails_it",
    "tests/test_module_template.py::test_a_table_in_another_schema_is_refused",
    "tests/test_module_template.py::test_a_view_is_an_unsupported_relation",
    "tests/test_round9_guard.py::test_the_check_takes_a_module_whose_only_trigger_is_the_one_call",
)


def _runner():
    path = ROOT / "scripts" / "run_tests.py"
    spec = importlib.util.spec_from_file_location("later7_run_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_an_install_into_this_environment_has_one_of_its_own() -> None:
    """Each named test runs in a part with its own environment.

    A parametrized id counts as that test. A test that does not install stays
    in a part that uses the shared environment, including the other tests of
    ``test_round9_guard.py``.
    """
    runner = _runner()
    assert runner._INSTALLS == frozenset(_NAMED)
    ids = [
        *_NAMED,
        "tests/test_module_template.py::test_the_whole_check_takes_a_module_that_keeps_copies[text]",
        "tests/test_round9_guard.py::test_the_reading_of_the_files_takes_the_one_call",
        "tests/test_round5_check.py::test_the_install_line_installs_into_the_kazsocial_environment",
        "tests/test_gates.py::test_kept",
    ]
    parts = runner.split(ids)
    shared = []
    for item in ids:
        home = next(name for name, group in parts.items() if item in group)
        bare = item.split("[", 1)[0]
        if bare in runner._INSTALLS:
            if not runner.uses_own_environment(home):
                shared.append(f"{item} in {home}")
        else:
            assert not runner.uses_own_environment(home), (item, home)
    assert shared == []
