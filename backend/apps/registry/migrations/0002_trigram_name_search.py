"""
Trigram index for name search.

``search_name__contains`` compiles to ``LIKE '%term%'``, which a B-tree index
cannot serve. A GIN trigram index (pg_trgm, a trusted extension that a
database owner may enable) keeps substring search fast at national scale.
"""
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("registry", "0001_initial")]

    operations = [
        TrigramExtension(),
        migrations.AddIndex(
            model_name="citizen",
            index=GinIndex(fields=["search_name"], opclasses=["gin_trgm_ops"], name="citizen_search_name_trgm"),
        ),
    ]
