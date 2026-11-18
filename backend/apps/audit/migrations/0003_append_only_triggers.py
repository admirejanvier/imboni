"""
Database-level append-only protection.

The application already refuses to update or delete these records; these
triggers make PostgreSQL itself refuse, even for the application's own
database role or a raw SQL session. Only someone able to drop the trigger
(a schema owner acting deliberately, which is itself visible) can bypass it.
"""
from django.db import migrations

PROTECTED = [
    "audit_auditlog",
    "audit_dataaccesslog",
    "services_requeststatushistory",
    "cases_caseevent",
    "geography_administrativechange",
]

FUNCTION = """
CREATE OR REPLACE FUNCTION imboni_forbid_modification() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Table % is append-only: % is not permitted', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;
"""


def forward_sql():
    statements = [FUNCTION]
    for table in PROTECTED:
        statements.append(
            f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION imboni_forbid_modification();"
        )
    return statements


def reverse_sql():
    statements = [f"DROP TRIGGER IF EXISTS {t}_append_only ON {t};" for t in PROTECTED]
    statements.append("DROP FUNCTION IF EXISTS imboni_forbid_modification();")
    return statements


class Migration(migrations.Migration):
    dependencies = [
        ("audit", "0002_dataaccesslog"),
        ("services", "0001_initial"),
        ("cases", "0002_case_asset"),
        ("geography", "0001_initial"),
    ]

    operations = [migrations.RunSQL(sql=forward_sql(), reverse_sql=reverse_sql())]
