"""``prepare_e2e_database`` never touches a database that is not an E2E one."""

import pytest
from django.core.management import CommandError, call_command


@pytest.mark.django_db
def test_refuses_a_database_that_is_not_for_e2e() -> None:
    # The test database is « test_smartstock », not « …_e2e ».
    with pytest.raises(CommandError, match="seule une base dont le nom finit par « _e2e »"):
        call_command("prepare_e2e_database")
