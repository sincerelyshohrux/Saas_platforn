import logging
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import DecimalField, F, Q, Sum
from django.db.models.functions import Coalesce, Lower
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit.services import record
from apps.core.errors import BusinessError
from apps.core.search import text_contains
from apps.core.units import is_fractional

from .importers.parsing import ParsedRow, parse_rows
from .importers.readers import ImportFileError, detect_kind, read_csv, read_xlsx
from .models import Category, ImportJob, ImportStatus, Product

logger = logging.getLogger(__name__)

PRICE_FIELDS = ("price", "cost_price")
AUDITED_FIELDS = (
    "code",
    "name",
    "price",
    "cost_price",
    "unit",
    "min_stock",
    "category_id",
    "weight_kg",
    "is_active",
)
BATCH_SIZE = 1000


def _snapshot(product: Product) -> dict:
    return {field: getattr(product, field) for field in AUDITED_FIELDS}


def _check_unit_change(product: Product, unit: str) -> None:
    if not is_fractional(unit) and product.stock != product.stock.to_integral_value():
        raise ValidationError({"unit": ["Qoldiq kasr son: avval qoldiqni butun songa keltiring."]})


@transaction.atomic
def create_product(user, data: dict, request=None) -> Product:
    try:
        with transaction.atomic():
            product = Product.objects.create(shop_id=user.shop_id, **data)
    except IntegrityError as exc:
        raise ValidationError({"code": ["Bu kod bilan mahsulot allaqachon mavjud."]}) from exc
    record("product.created", user=user, obj=product, new=_snapshot(product), request=request)
    return product


@transaction.atomic
def update_product(product: Product, data: dict, user, request=None) -> Product:
    product = Product.objects.select_for_update(no_key=True).get(pk=product.pk, shop_id=user.shop_id)
    if "unit" in data and data["unit"] != product.unit:
        _check_unit_change(product, data["unit"])
    old = _snapshot(product)
    for field, value in data.items():
        setattr(product, field, value)
    try:
        with transaction.atomic():
            product.save()
    except IntegrityError as exc:
        raise ValidationError({"code": ["Bu kod bilan mahsulot allaqachon mavjud."]}) from exc
    new = _snapshot(product)
    changed = {k: v for k, v in old.items() if new[k] != v}
    if changed:
        action = "product.price_changed" if set(changed) & set(PRICE_FIELDS) else "product.updated"
        record(action, user=user, obj=product, old=changed, new={k: new[k] for k in changed}, request=request)
    return product


@transaction.atomic
def set_active(product: Product, active: bool, user, request=None) -> Product:
    product = Product.objects.select_for_update(no_key=True).get(pk=product.pk, shop_id=user.shop_id)
    if product.is_active != active:
        product.is_active = active
        product.save(update_fields=["is_active", "updated_at"])
        record(
            "product.activated" if active else "product.deactivated",
            user=user,
            obj=product,
            old={"is_active": not active},
            new={"is_active": active},
            request=request,
        )
    return product


# --------------------------------------------------------------------------- categories


def resolve_category(shop_id, category_id) -> Category | None:
    """A category id from the request, resolved inside the caller's shop (404 otherwise)."""
    if category_id is None:
        return None
    category = Category.objects.filter(shop_id=shop_id, id=category_id).first()
    if category is None:
        raise NotFound()
    return category


def _save_category(category: Category) -> Category:
    try:
        with transaction.atomic():
            category.save()
    except IntegrityError as exc:
        raise ValidationError({"name": ["Bu nomli kategoriya allaqachon bor."]}) from exc
    return category


@transaction.atomic
def create_category(user, name: str, request=None) -> Category:
    category = _save_category(Category(shop_id=user.shop_id, name=name))
    record("category.created", user=user, obj=category, new={"name": name}, request=request)
    return category


@transaction.atomic
def rename_category(category: Category, name: str, user, request=None) -> Category:
    old = category.name
    category.name = name
    _save_category(category)
    if old != name:
        record(
            "category.renamed",
            user=user,
            obj=category,
            old={"name": old},
            new={"name": name},
            request=request,
        )
    return category


@transaction.atomic
def delete_category(category: Category, user, request=None) -> None:
    """Products keep existing (category cleared). Refused while a bonus rule refers to the category."""
    if category.bonus_rules.exists():
        raise BusinessError(
            "category_has_bonus_rules",
            "Bu kategoriya bonus qoidalarida ishlatilgan. O'chirib bo'lmaydi — nomini o'zgartirish mumkin.",
        )
    record("category.deleted", user=user, obj=category, old={"name": category.name}, request=request)
    category.delete()


@transaction.atomic
def bulk_set_category(user, product_ids: list, category: Category | None, request=None) -> int:
    updated = Product.objects.filter(shop_id=user.shop_id, id__in=product_ids).update(
        category=category, updated_at=timezone.now()
    )
    record(
        "product.bulk_category",
        user=user,
        object_type="catalog.product",
        new={"count": updated, "category_id": category.id if category else None},
        request=request,
    )
    return updated


def categories_by_name(shop_id, names: set[str]) -> dict[str, Category]:
    """Case-insensitive lookup that creates missing categories (used by the product import)."""
    wanted = {name.lower(): name for name in names if name}
    found = {
        c.name.lower(): c
        for c in Category.objects.filter(shop_id=shop_id)
        .annotate(lname=Lower("name"))
        .filter(lname__in=list(wanted))
    }
    for key, name in wanted.items():
        if key not in found:
            found[key] = Category.objects.get_or_create(
                shop_id=shop_id, name__iexact=name, defaults={"name": name}
            )[0]
    return found


def search_products(shop_id, query: str, *, limit: int = 10):
    """Autocomplete: exact code first, then code prefix, then name contains. Active products only."""
    from django.db.models import Case, IntegerField, Value, When

    query = query.strip()
    if not query:
        return Product.objects.none()
    return (
        Product.objects.filter(shop_id=shop_id, is_active=True)
        .filter(Q(code__iexact=query) | Q(code__istartswith=query) | text_contains("name", query))
        .annotate(
            rank=Case(
                When(code__iexact=query, then=Value(0)),
                When(code__istartswith=query, then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        )
        .order_by("rank", "code")[:limit]
    )


def catalog_stats(shop_id) -> dict:
    decimal = DecimalField(max_digits=20, decimal_places=3)
    active = Product.objects.filter(shop_id=shop_id, is_active=True)
    totals = active.aggregate(
        units=Coalesce(Sum("stock"), Decimal("0"), output_field=decimal),
        value=Coalesce(
            Sum(F("stock") * F("cost_price"), output_field=decimal), Decimal("0"), output_field=decimal
        ),
    )
    return {
        "active_count": active.count(),
        "units_in_stock": totals["units"],
        "stock_value_at_cost": totals["value"],
        "out_of_stock_count": active.filter(stock=0).count(),
        "low_stock_count": active.filter(min_stock__gt=0, stock__gt=0, stock__lte=F("min_stock")).count(),
    }


# --------------------------------------------------------------------------- import


def create_import_job(user, upload) -> ImportJob:
    if upload.size > settings.IMPORT_MAX_BYTES:
        raise ValidationError({"file": ["Fayl hajmi 10 MB dan oshmasligi kerak."]})
    head = upload.read(8192)
    upload.seek(0)
    try:
        detect_kind(upload.name, head)
    except ImportFileError as exc:
        raise ValidationError({"file": [str(exc)]}) from exc
    job = ImportJob(
        shop_id=user.shop_id,
        original_name=upload.name[:255],
        created_by=user,
    )
    job.file.save(f"{user.shop_id}-{timezone.now():%Y%m%d%H%M%S}-{upload.name[-60:]}", upload, save=False)
    job.save()
    return job


def _read(job: ImportJob):
    with job.file.open("rb") as handle:
        head = handle.read(8192)
        handle.seek(0)
        kind = detect_kind(job.original_name, head)
        if kind == "xlsx":
            mapping, rows, header_line = read_xlsx(handle)
            data_rows = list(_limited(rows))
        else:
            mapping, rows, header_line = read_csv(handle)
            data_rows = list(_limited(rows))
    return mapping, data_rows, header_line


def _limited(rows):
    for count, row in enumerate(rows, start=1):
        if count > settings.IMPORT_MAX_ROWS:
            raise ImportFileError(
                f"Faylda {settings.IMPORT_MAX_ROWS:,} tadan ortiq qator bor.".replace(",", " ")
            )
        yield row


def _apply_rows(job: ImportJob, rows: list[ParsedRow]) -> tuple[int, int, int]:
    """Bulk create/update. Never touches stock. Returns (created, updated, price_changes)."""
    created = updated = price_changes = 0
    categories = categories_by_name(job.shop_id, {row.category for row in rows if row.category})
    for start in range(0, len(rows), BATCH_SIZE):
        batch = rows[start : start + BATCH_SIZE]
        existing = {
            p.code: p
            for p in Product.objects.select_for_update(no_key=True).filter(
                shop_id=job.shop_id, code__in=[row.code for row in batch]
            )
        }
        to_create, to_update = [], []
        for row in batch:
            product = existing.get(row.code)
            if product is None:
                to_create.append(
                    Product(
                        shop_id=job.shop_id,
                        code=row.code,
                        name=row.name,
                        price=row.price,
                        cost_price=row.cost_price if row.cost_price is not None else Decimal("0.00"),
                        unit=row.unit or "dona",
                        category=categories.get(row.category.lower()) if row.category else None,
                    )
                )
                continue
            if product.price != row.price or (
                row.cost_price is not None and product.cost_price != row.cost_price
            ):
                price_changes += 1
            product.name = row.name
            product.price = row.price
            if row.cost_price is not None:
                product.cost_price = row.cost_price
            # A unit change is skipped when it would make a fractional stock invalid.
            unit_ok = row.unit is not None and (
                is_fractional(row.unit) or product.stock == product.stock.to_integral_value()
            )
            if unit_ok:
                product.unit = row.unit
            if row.category:
                product.category = categories[row.category.lower()]
            product.is_active = True
            product.updated_at = timezone.now()
            to_update.append(product)
        Product.objects.bulk_create(to_create, batch_size=BATCH_SIZE)
        Product.objects.bulk_update(
            to_update,
            ["name", "price", "cost_price", "unit", "category", "is_active", "updated_at"],
            batch_size=BATCH_SIZE,
        )
        created += len(to_create)
        updated += len(to_update)
    return created, updated, price_changes


def run_import(job_id) -> ImportJob:
    """Process a pending job. Safe to call twice: only a `pending` job is picked up."""
    with transaction.atomic():
        job = ImportJob.objects.select_for_update().filter(pk=job_id).first()
        if job is None or job.status != ImportStatus.PENDING:
            return job
        job.status = ImportStatus.PROCESSING
        job.save(update_fields=["status", "updated_at"])

    try:
        mapping, data_rows, header_line = _read(job)
        result = parse_rows(data_rows, mapping, first_line=header_line + 1)
        with transaction.atomic():
            created, updated, price_changes = _apply_rows(job, result.rows)
            job.total = result.total
            job.created = created
            job.updated = updated
            job.skipped = len(result.errors)
            job.errors = [e.as_dict() for e in result.errors[: settings.IMPORT_MAX_ERRORS_STORED]]
            job.preview_rows = [
                {"line": r.line, "code": r.code, "name": r.name, "price": f"{r.price:f}"}
                for r in result.rows[:10]
            ]
            job.status = ImportStatus.DONE
            job.finished_at = timezone.now()
            job.save()
            record(
                "product.import",
                user=job.created_by,
                shop=job.shop_id,
                obj=job,
                new={
                    "file": job.original_name,
                    "total": job.total,
                    "created": created,
                    "updated": updated,
                    "skipped": job.skipped,
                    "price_changes": price_changes,
                },
            )
    except ImportFileError as exc:
        _fail(job, str(exc))
    except Exception:
        logger.exception("Import job %s failed", job_id)
        _fail(job, "Faylni qayta ishlashda kutilmagan xatolik yuz berdi.")
    return job


def _fail(job: ImportJob, message: str) -> None:
    job.status = ImportStatus.FAILED
    job.error_message = message[:500]
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "error_message", "finished_at", "updated_at"])
