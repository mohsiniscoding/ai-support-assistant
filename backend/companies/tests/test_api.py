from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from assistant.models import Conversation
from companies.models import Company, Guideline
from companies.services import add_guideline

COMPANIES = "/api/companies/"


def text_file(content=b"1. Shipping Issues", name="guidelines.txt"):
    return SimpleUploadedFile(name, content, content_type="text/plain")


class CompanyApiTestCase(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("agent")
        self.client.force_authenticate(self.user)

    def make_company(self, name="Bookshop", owner=None):
        company = Company.objects.create(owner=owner or self.user, name=name)
        add_guideline(company, filename="v1.txt", content="old", user=self.user)
        return company

    def create(self, **data):
        return self.client.post(COMPANIES, data, format="multipart")

    def upload(self, company, file):
        return self.client.post(
            f"{COMPANIES}{company.pk}/guidelines/", {"file": file}, format="multipart"
        )


class CompanyListTests(CompanyApiTestCase):
    def test_shows_counts_and_the_latest_guidelines(self):
        company = self.make_company()
        add_guideline(company, filename="v2.txt", content="new", user=self.user)
        Conversation.objects.create(company=company)
        Conversation.objects.create(company=company)
        item = self.client.get(COMPANIES).data[0]
        self.assertEqual(item["conversation_count"], 2)
        self.assertEqual(item["guidelines_filename"], "v2.txt")
        self.assertEqual(item["guidelines_version"], 2)
        self.assertNotIn("content", item)

    def test_company_without_guidelines(self):
        Company.objects.create(owner=self.user, name="Empty")
        item = self.client.get(COMPANIES).data[0]
        self.assertEqual(item["conversation_count"], 0)
        self.assertIsNone(item["guidelines_version"])
        self.assertIsNone(item["guidelines_updated_at"])

    def test_sorted_by_name_ignoring_case(self):
        for name in ["Zoo", "apple", "Bookshop"]:
            self.make_company(name)
        names = [item["name"] for item in self.client.get(COMPANIES).data]
        self.assertEqual(names, ["apple", "Bookshop", "Zoo"])

    def test_query_count_does_not_grow_with_companies(self):
        for number in range(5):
            self.make_company(f"Company {number}")
        with self.assertNumQueries(1):
            self.client.get(COMPANIES)


class CompanyCreateTests(CompanyApiTestCase):
    def test_creates_the_company_and_version_1(self):
        response = self.create(
            name=" Bookshop ", description="Online bookstore", file=text_file()
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["name"], "Bookshop")
        self.assertEqual(response.data["guidelines_version"], 1)
        guideline = Guideline.objects.get()
        self.assertEqual(guideline.content, "1. Shipping Issues")
        self.assertEqual(guideline.uploaded_by, self.user)

    def test_file_is_required(self):
        response = self.create(name="Bookshop")
        self.assertEqual(response.status_code, 400)
        self.assertIn("file", response.data)

    def test_bad_file_leaves_no_company(self):
        response = self.create(name="Bookshop", file=text_file(b"  "))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Company.objects.exists())

    def test_duplicate_name_in_another_case(self):
        self.make_company("Bookshop")
        response = self.create(name="BOOKSHOP", file=text_file())
        self.assertEqual(response.status_code, 400)
        self.assertIn("You already have", response.data["name"][0])


class CompanyEditTests(CompanyApiTestCase):
    def edit(self, company, **data):
        return self.client.patch(f"{COMPANIES}{company.pk}/", data, format="json")

    def test_changes_name_and_description(self):
        company = self.make_company()
        response = self.edit(company, name="Books", description="New")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Books")
        self.assertEqual(response.data["guidelines_version"], 1)
        company.refresh_from_db()
        self.assertEqual(company.description, "New")

    def test_cannot_take_another_companys_name(self):
        company = self.make_company("Bookshop")
        self.make_company("VPN")
        self.assertEqual(self.edit(company, name="vpn").status_code, 400)

    def test_can_change_the_case_of_its_own_name(self):
        company = self.make_company("Bookshop")
        self.assertEqual(self.edit(company, name="BookShop").status_code, 200)

    def test_put_and_delete_are_not_allowed(self):
        url = f"{COMPANIES}{self.make_company().pk}/"
        self.assertEqual(self.client.put(url, {}).status_code, 405)
        self.assertEqual(self.client.delete(url).status_code, 405)


class GuidelineUploadTests(CompanyApiTestCase):
    def test_replacing_adds_a_version_and_keeps_the_old_one(self):
        company = self.make_company()
        response = self.upload(company, text_file(b"new", "v2.txt"))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["guidelines_version"], 2)
        self.assertEqual(company.guidelines.get(version=1).content, "old")
        self.assertEqual(company.current_guideline.content, "new")
        self.assertEqual(company.current_guideline.uploaded_by, self.user)

    def test_unknown_company(self):
        response = self.client.post(
            f"{COMPANIES}999/guidelines/", {"file": text_file()}, format="multipart"
        )
        self.assertEqual(response.status_code, 404)

    def test_accepts_a_bom_and_upper_case_extension(self):
        company = self.make_company()
        response = self.upload(
            company, text_file("\ufeffPrix : 10 €".encode(), "GUIDE.TXT")
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(company.current_guideline.content, "Prix : 10 €")

    @override_settings(MAX_GUIDELINE_BYTES=10)
    def test_size_limit(self):
        company = self.make_company()
        self.assertEqual(self.upload(company, text_file(b"x" * 10)).status_code, 201)
        response = self.upload(company, text_file(b"x" * 11))
        self.assertEqual(response.status_code, 400)
        self.assertIn("larger than", response.data["file"][0])

    def test_rejects_bad_files(self):
        company = self.make_company()
        bad_files = {
            "wrong extension": text_file(b"text", "guidelines.pdf"),
            "not UTF-8": text_file(b"\xff\xfe\x00"),
            "NUL byte": text_file(b"text\x00text"),
            "no bytes": text_file(b""),
            "only whitespace": text_file(b" \n\t "),
            "not a file": "just text",
        }
        for reason, file in bad_files.items():
            with self.subTest(reason):
                response = self.upload(company, file)
                self.assertEqual(response.status_code, 400)
                self.assertIn("file", response.data)
        self.assertEqual(company.guidelines.count(), 1)


class OwnershipTests(CompanyApiTestCase):
    def setUp(self):
        super().setUp()
        self.other_user = get_user_model().objects.create_user("other")
        self.theirs = self.make_company("Their Shop", owner=self.other_user)

    def test_list_shows_only_my_companies(self):
        self.make_company("My Shop")
        names = [item["name"] for item in self.client.get(COMPANIES).data]
        self.assertEqual(names, ["My Shop"])

    def test_another_agents_company_is_not_found(self):
        url = f"{COMPANIES}{self.theirs.pk}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.patch(url, {"name": "Mine"}, format="json").status_code, 404
        )
        self.assertEqual(self.upload(self.theirs, text_file()).status_code, 404)
        self.assertEqual(self.theirs.guidelines.count(), 1)

    def test_creating_a_company_makes_me_the_owner(self):
        response = self.create(name="My Shop", file=text_file())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Company.objects.get(pk=response.data["id"]).owner, self.user)

    def test_i_can_use_a_name_another_agent_uses(self):
        self.assertEqual(
            self.create(name="their shop", file=text_file()).status_code, 201
        )

    def test_renaming_checks_only_my_companies(self):
        mine = self.make_company("My Shop")
        self.make_company("Second Shop")
        url = f"{COMPANIES}{mine.pk}/"
        clash = self.client.patch(url, {"name": "second shop"}, format="json")
        self.assertEqual(clash.status_code, 400)
        self.assertIn("You already have", clash.data["name"][0])
        allowed = self.client.patch(url, {"name": "Their Shop"}, format="json")
        self.assertEqual(allowed.status_code, 200)
