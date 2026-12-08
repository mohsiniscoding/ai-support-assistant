from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from companies.models import Company, Guideline


class CompanyTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("owner")

    def test_name_is_unique_per_owner_ignoring_case(self):
        Company.objects.create(owner=self.owner, name="Bookshop")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Company.objects.create(owner=self.owner, name="bookshop")

    def test_name_is_unique_ignoring_case_beyond_ascii(self):
        Company.objects.create(owner=self.owner, name="Ärzte Online")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Company.objects.create(owner=self.owner, name="ärzte online")

    def test_two_owners_can_use_the_same_name(self):
        other = get_user_model().objects.create_user("other")
        Company.objects.create(owner=self.owner, name="Bookshop")
        Company.objects.create(owner=other, name="Bookshop")
        self.assertEqual(Company.objects.filter(name="Bookshop").count(), 2)

    def test_deleting_the_owner_deletes_their_companies(self):
        company = Company.objects.create(owner=self.owner, name="Bookshop")
        Guideline.objects.create(company=company, filename="a", content="t", version=1)
        self.owner.delete()
        self.assertFalse(Company.objects.exists())
        self.assertFalse(Guideline.objects.exists())

    def test_current_guideline_is_the_highest_version(self):
        company = Company.objects.create(owner=self.owner, name="Bookshop")
        self.assertIsNone(company.current_guideline)
        Guideline.objects.create(
            company=company, filename="b.txt", content="new", version=2
        )
        Guideline.objects.create(
            company=company, filename="a.txt", content="old", version=1
        )
        self.assertEqual(company.current_guideline.version, 2)


class GuidelineTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("owner")
        self.company = Company.objects.create(owner=self.owner, name="Bookshop")
        self.fields = {"filename": "a.txt", "content": "text", "version": 1}

    def test_version_is_unique_per_company(self):
        Guideline.objects.create(company=self.company, **self.fields)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Guideline.objects.create(company=self.company, **self.fields)

    def test_two_companies_can_share_a_version_number(self):
        other = Company.objects.create(owner=self.owner, name="VPN")
        Guideline.objects.create(company=self.company, **self.fields)
        Guideline.objects.create(company=other, **self.fields)
        self.assertEqual(Guideline.objects.filter(version=1).count(), 2)

    def test_deleting_the_uploader_keeps_the_guideline(self):
        user = get_user_model().objects.create_user("agent")
        guideline = Guideline.objects.create(
            company=self.company, uploaded_by=user, **self.fields
        )
        user.delete()
        guideline.refresh_from_db()
        self.assertIsNone(guideline.uploaded_by)
