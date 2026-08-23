from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from api.services.government_data_service import (
    DATASET_MANIFEST,
    fetch_records_from_api,
    import_observations,
    load_records_from_file,
    normalize_records,
)


class Command(BaseCommand):
    help = "Import official data.gov.in aggregate observations without creating transaction rows."

    def add_arguments(self, parser):
        parser.add_argument("--dataset", choices=sorted(DATASET_MANIFEST), required=True)
        source = parser.add_mutually_exclusive_group(required=True)
        source.add_argument("--file", help="Path to an operator-downloaded CSV or JSON resource")
        source.add_argument("--url", help="HTTPS data.gov.in API URL; requires DATA_GOV_API_KEY")
        parser.add_argument("--resource-url", help="Override the catalog resource URL stored as provenance")

    def handle(self, *args, **options):
        dataset = options["dataset"]
        try:
            if options.get("file"):
                records = load_records_from_file(Path(options["file"]))
            else:
                records = fetch_records_from_api(options["url"])
            observations = normalize_records(records, dataset, options.get("resource_url"))
            result = import_observations(observations)
        except Exception as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(self.style.SUCCESS(
            f"Imported {dataset}: {result['created']} created, "
            f"{result['updated']} updated, {result['skipped']} skipped; "
            f"{len(observations)} normalized observations."
        ))
