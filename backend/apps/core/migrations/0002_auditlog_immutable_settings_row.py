"""Audit log immutability trigger (ERD § 3.4) and the SystemSettings row (id = 1)."""

from django.db import migrations
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.migrations.state import StateApps

AUDITLOG_IMMUTABLE = """
CREATE OR REPLACE FUNCTION core_auditlog_refuse_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Le journal d''audit est en lecture seule (%).', TG_OP
        USING ERRCODE = 'restrict_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER auditlog_immutable
    BEFORE UPDATE OR DELETE ON core_auditlog
    FOR EACH ROW EXECUTE FUNCTION core_auditlog_refuse_change();
"""

DROP_AUDITLOG_IMMUTABLE = """
DROP TRIGGER IF EXISTS auditlog_immutable ON core_auditlog;
DROP FUNCTION IF EXISTS core_auditlog_refuse_change();
"""


def create_settings_row(apps: StateApps, schema_editor: BaseDatabaseSchemaEditor) -> None:
    SystemSettings = apps.get_model("core", "SystemSettings")
    SystemSettings.objects.get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]

    operations = [
        migrations.RunSQL(AUDITLOG_IMMUTABLE, reverse_sql=DROP_AUDITLOG_IMMUTABLE),
        migrations.RunPython(create_settings_row, migrations.RunPython.noop),
    ]
