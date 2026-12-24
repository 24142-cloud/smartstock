"""Movements are immutable: PostgreSQL refuses UPDATE and DELETE (``erd.md`` § 3.4).

A mistake is corrected with an ``ADJUSTMENT``. Resetting the demo data uses TRUNCATE,
which row triggers do not see.
"""

from django.db import migrations

STOCKMOVEMENT_IMMUTABLE = """
CREATE FUNCTION inventory_stockmovement_refuse_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Les mouvements de stock sont immuables (%) : corrigez par un ajustement.',
        TG_OP USING ERRCODE = 'restrict_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER stockmovement_immutable
    BEFORE UPDATE OR DELETE ON inventory_stockmovement
    FOR EACH ROW EXECUTE FUNCTION inventory_stockmovement_refuse_change();
"""

DROP_STOCKMOVEMENT_IMMUTABLE = """
DROP TRIGGER IF EXISTS stockmovement_immutable ON inventory_stockmovement;
DROP FUNCTION IF EXISTS inventory_stockmovement_refuse_change();
"""


class Migration(migrations.Migration):
    dependencies = [("inventory", "0001_initial")]

    operations = [
        migrations.RunSQL(STOCKMOVEMENT_IMMUTABLE, reverse_sql=DROP_STOCKMOVEMENT_IMMUTABLE),
    ]
