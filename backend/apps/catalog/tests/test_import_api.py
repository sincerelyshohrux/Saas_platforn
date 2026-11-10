import io
import time
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook

from apps.audit.models import AuditLog
from apps.catalog.models import ImportJob, Product
from apps.catalog.tests.factories import ProductFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/products/import/"


def xlsx_bytes(rows, *, title_rows=0) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    for _ in range(title_rows):
        sheet.append(["Narxlar ro'yxati — 2026"])
    for row in rows:
        sheet.append(list(row))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def upload(client, name, content, content_type="application/octet-stream"):
    return client.post(
        URL, {"file": SimpleUploadedFile(name, content, content_type=content_type)}, format="multipart"
    )


@pytest.fixture
def run_upload(auth_client, shop_admin, django_capture_on_commit_callbacks):
    """Upload a file and run the (eager) Celery task scheduled on commit. Returns the job JSON."""

    def run(name, content, user=None):
        client = auth_client(user or shop_admin)
        with django_capture_on_commit_callbacks(execute=True):
            response = upload(client, name, content)
        assert response.status_code == 202, response.json()
        job_id = response.json()["job_id"]
        return client.get(f"{URL}{job_id}/").json()

    return run


class TestImportFlow:
    def test_xlsx_create_update_and_never_touch_stock(self, run_upload, shop_admin):
        existing = ProductFactory(
            shop=shop_admin.shop, code="A1", name="Eski", price=Decimal("100.00"), is_active=False
        )
        Product.objects.filter(pk=existing.pk).update(stock=Decimal("7"))
        content = xlsx_bytes(
            [
                ("Kod", "Nomi", "Narx", "Tannarx", "Birlik"),
                ("A1", "Daftar 48 varaq", 12500, 9000, "dona"),
                (101.0, "Ruchka", "3 000,50", None, None),
                ("A3", "", 1000, None, None),
            ],
            title_rows=2,
        )
        job = run_upload("narxlar.xlsx", content)

        assert job["status"] == "done"
        assert (job["total"], job["created"], job["updated"], job["skipped"]) == (3, 1, 1, 1)
        assert job["errors_url"] == f"products/import/{job['job_id']}/errors/"
        assert [r["code"] for r in job["preview_rows"]] == ["A1", "101"]

        existing.refresh_from_db()
        assert existing.name == "Daftar 48 varaq"
        assert existing.price == Decimal("12500.00")
        assert existing.cost_price == Decimal("9000.00")
        assert existing.is_active is True
        assert existing.stock == Decimal("7.000")  # untouched
        pen = Product.objects.get(shop=shop_admin.shop, code="101")
        assert pen.price == Decimal("3000.50") and pen.stock == 0 and pen.unit == "dona"
        log = AuditLog.objects.get(action="product.import")
        assert log.new["price_changes"] == 1

    def test_csv_cp1251_semicolon_russian_headers(self, run_upload, shop_admin):
        content = "Артикул;Наименование;Цена;Ед. изм.\nК-1;Сахар;15000;кг\n".encode("cp1251")
        job = run_upload("prices.csv", content)
        assert job["status"] == "done" and job["created"] == 1
        product = Product.objects.get(shop=shop_admin.shop, code="К-1")
        assert product.name == "Сахар" and product.unit == "kg"

    def test_csv_utf8_bom_comma(self, run_upload, shop_admin):
        content = '﻿kod,nom,narx\nB1,Qalam,"1 500"\n'.encode()
        job = run_upload("x.csv", content)
        assert job["created"] == 1

    def test_existing_cost_and_unit_kept_when_columns_missing(self, run_upload, shop_admin):
        ProductFactory(shop=shop_admin.shop, code="A1", cost_price=Decimal("50.00"), unit="kg")
        run_upload("x.csv", b"kod,nom,narx\nA1,Yangi,100\n")
        product = Product.objects.get(shop=shop_admin.shop, code="A1")
        assert product.cost_price == Decimal("50.00") and product.unit == "kg"

    def test_import_only_touches_own_shop(self, run_upload, shop_admin, other_shop):
        foreign = ProductFactory(shop=other_shop, code="A1", name="Begona", price=Decimal("1.00"))
        run_upload("x.csv", b"kod,nom,narx\nA1,Meniki,100\n")
        foreign.refresh_from_db()
        assert foreign.name == "Begona"
        assert Product.objects.filter(shop=shop_admin.shop, code="A1").exists()

    def test_missing_required_columns_fails_job(self, run_upload):
        job = run_upload("x.csv", b"kod,nom\nA1,X\n")
        assert job["status"] == "failed"
        assert "narx" in job["error_message"] or "price" in job["error_message"]

    def test_corrupt_xlsx(self, run_upload):
        job = run_upload("broken.xlsx", b"PK\x03\x04" + b"garbage" * 100)
        assert job["status"] == "failed"
        assert job["error_message"]

    def test_too_many_rows(self, run_upload, settings):
        settings.IMPORT_MAX_ROWS = 3
        content = "kod,nom,narx\n" + "".join(f"A{i},X,1\n" for i in range(5))
        job = run_upload("x.csv", content.encode())
        assert job["status"] == "failed"
        assert not Product.objects.exists()

    def test_error_csv_download(self, run_upload, auth_client, shop_admin):
        job = run_upload("x.csv", b"kod,nom,narx\n=CMD(),Hack,\nA2,Ok,5\n")
        response = auth_client(shop_admin).get(f"{URL}{job['job_id']}/errors/")
        assert response.status_code == 200
        assert response["Content-Type"].startswith("text/csv")
        assert "attachment" in response["Content-Disposition"]
        text = response.content.decode("utf-8-sig")
        assert "'=CMD()" in text

    def test_performance_6000_rows(self, run_upload, shop_admin):
        rows = [("kod", "nom", "narx", "tannarx")] + [
            (f"S{i:05d}", f"Mahsulot {i}", 1000 + i, 800) for i in range(6000)
        ]
        started = time.perf_counter()
        job = run_upload("big.xlsx", xlsx_bytes(rows))
        elapsed = time.perf_counter() - started
        assert job["status"] == "done" and job["created"] == 6000
        assert elapsed < 20, f"6000-row import took {elapsed:.1f}s"
        # second run updates everything in place
        job = run_upload("big.xlsx", xlsx_bytes(rows))
        assert job["updated"] == 6000 and job["created"] == 0
        assert Product.objects.filter(shop=shop_admin.shop).count() == 6000


class TestUploadValidation:
    @pytest.mark.parametrize(
        ("name", "content", "fragment"),
        [
            ("old.xls", b"\xd0\xcf\x11\xe0", ".xls"),
            ("doc.pdf", b"%PDF-1.7", "PDF"),
            ("fake.xlsx", b"not a zip", ".xlsx"),
            ("image.png", b"\x89PNG", ".xlsx"),
        ],
    )
    def test_rejected_files(self, auth_client, shop_admin, name, content, fragment):
        response = upload(auth_client(shop_admin), name, content)
        assert response.status_code == 400
        assert fragment in response.json()["fields"]["file"][0]
        assert not ImportJob.objects.exists()

    def test_size_limit(self, auth_client, shop_admin, settings):
        settings.IMPORT_MAX_BYTES = 10
        response = upload(auth_client(shop_admin), "x.csv", b"kod,nom,narx\nA,B,1\n")
        assert response.status_code == 400

    def test_missing_file(self, auth_client, shop_admin):
        assert auth_client(shop_admin).post(URL, {}, format="multipart").status_code == 400


class TestImportPermissions:
    def test_agent_forbidden(self, auth_client, agent):
        assert upload(auth_client(agent), "x.csv", b"kod,nom,narx\n").status_code == 403

    def test_jobs_are_tenant_scoped(self, run_upload, auth_client, other_shop_admin):
        job = run_upload("x.csv", b"kod,nom,narx\n,X,1\n")
        client = auth_client(other_shop_admin)
        assert client.get(f"{URL}{job['job_id']}/").status_code == 404
        assert client.get(f"{URL}{job['job_id']}/errors/").status_code == 404

    def test_import_route_is_not_a_product_id(self, auth_client, shop_admin):
        response = auth_client(shop_admin).get(URL)
        assert response.status_code == 405  # POST-only endpoint, not "product 'import' not found"
