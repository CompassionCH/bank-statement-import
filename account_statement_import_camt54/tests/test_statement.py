# Copyright 2020 Camptocamp SA
# Copyright 2020 Tecnativa - Pedro M. Baeza
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
import base64

from odoo.tests.common import TransactionCase
from odoo.tools.misc import file_path


class TestGenerateBankStatement(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        eur_currency = cls.env.ref("base.EUR")
        eur_currency.write({"active": True})
        bank = cls.env["res.partner.bank"].create(
            {
                # test-camt054's Ntry/NtryRef, not its Acct/IBAN: for camt.054
                # files the parser now matches the journal on NtryRef.
                "acc_number": "NL0000000000000000000",
                "partner_id": cls.env.ref("base.main_partner").id,
                "company_id": cls.env.ref("base.main_company").id,
                "bank_id": cls.env.ref("base.res_bank_1").id,
            }
        )
        cls.env["res.partner.bank"].create(
            {
                "acc_number": "NL46ABNA0499998748",
                "partner_id": cls.env.ref("base.main_partner").id,
                "company_id": cls.env.ref("base.main_company").id,
                "bank_id": cls.env.ref("base.res_bank_1").id,
            }
        )
        cls.journal = cls.env["account.journal"].create(
            {
                "name": "Bank Journal - (test camt)",
                "code": "TBNKCAMT",
                "type": "bank",
                "bank_account_id": bank.id,
                "currency_id": eur_currency.id,
            }
        )

    def _load_statement(self):
        testfile = file_path("account_statement_import_camt/tests/samples/test-camt054")
        with open(testfile, "rb") as datafile:
            camt_file = base64.b64encode(datafile.read())
            self.env["account.statement.import"].create(
                {
                    "statement_filename": "test import",
                    "statement_file": camt_file,
                }
            ).import_file_button()
            bank_st_record = self.env["account.bank.statement"].search(
                [
                    (
                        "name",
                        "in",
                        ["TBNKC Statement 2022-01-26", "20220120000000000000000"],
                    )
                ],
                limit=1,
            )
            statement_lines = bank_st_record.line_ids
            return statement_lines

    def test_statement_import(self):
        self.journal.transfer_line = True
        lines = self._load_statement()
        self.assertEqual(len(lines), 2)
        self.assertAlmostEqual(sum(lines.mapped("amount")), 0)
        self.journal.transfer_line = False
        lines = self._load_statement()
        self.assertEqual(len(lines), 1)
        self.assertAlmostEqual(sum(lines.mapped("amount")), 5.0)

    def test_statement_import_camt054_matches_journal_on_ntryref(self):
        """A camt.054 QR-bill notification must pick the journal whose
        account matches Ntry/NtryRef (the QR-IBAN), not the notification's
        own Acct/IBAN (the regular account both journals share)."""
        chf_currency = self.env.ref("base.CHF")
        chf_currency.write({"active": True})
        physical_account_bank = self.env["res.partner.bank"].create(
            {
                "acc_number": "CH0000000000000000001",
                "partner_id": self.env.ref("base.main_partner").id,
                "company_id": self.env.ref("base.main_company").id,
                "bank_id": self.env.ref("base.res_bank_1").id,
            }
        )
        self.env["account.journal"].create(
            {
                "name": "Test physical account journal (camt054)",
                "code": "TPH54",
                "type": "bank",
                "bank_account_id": physical_account_bank.id,
                "currency_id": chf_currency.id,
            }
        )
        qrr_account_bank = self.env["res.partner.bank"].create(
            {
                "acc_number": "CH0000000000000000002",
                "partner_id": self.env.ref("base.main_partner").id,
                "company_id": self.env.ref("base.main_company").id,
                "bank_id": self.env.ref("base.res_bank_1").id,
            }
        )
        qrr_journal = self.env["account.journal"].create(
            {
                "name": "Test QRR journal (camt054)",
                "code": "TQR54",
                "type": "bank",
                "bank_account_id": qrr_account_bank.id,
                "currency_id": chf_currency.id,
            }
        )

        testfile = file_path(
            "account_statement_import_camt54/tests/samples/test-camt054-qrr.xml"
        )
        with open(testfile, "rb") as datafile:
            camt_file = base64.b64encode(datafile.read())
            action = (
                self.env["account.statement.import"]
                .create(
                    {
                        "statement_filename": "test-camt054-qrr.xml",
                        "statement_file": camt_file,
                    }
                )
                .import_file_button()
            )

        statement = self.env["account.bank.statement"].browse(action["domain"][0][2])
        self.assertEqual(
            statement.journal_id,
            qrr_journal,
            "Statement should have been imported into the QRR journal, "
            f"got {statement.journal_id.display_name!r}",
        )
        self.assertAlmostEqual(sum(statement.line_ids.mapped("amount")), 184.0)

    def test_statement_import_camt054_ntryref_not_iban(self):
        """When NtryRef is a bank entry reference rather than an IBAN (as in
        Swedish camt.054 files), the journal is matched on Acct/Id."""
        sek_currency = self.env.ref("base.SEK")
        sek_currency.write({"active": True})
        bban_bank = self.env["res.partner.bank"].create(
            {
                "acc_number": "000000000000001",
                "partner_id": self.env.ref("base.main_partner").id,
                "company_id": self.env.ref("base.main_company").id,
            }
        )
        bban_journal = self.env["account.journal"].create(
            {
                "name": "Test BBAN journal (camt054)",
                "code": "TBB54",
                "type": "bank",
                "bank_account_id": bban_bank.id,
                "currency_id": sek_currency.id,
            }
        )
        testfile = file_path(
            "account_statement_import_camt54/tests/samples/"
            "test-camt054-ntryref-not-iban.xml"
        )
        with open(testfile, "rb") as datafile:
            action = (
                self.env["account.statement.import"]
                .create(
                    {
                        "statement_filename": "test-camt054-ntryref-not-iban.xml",
                        "statement_file": base64.b64encode(datafile.read()),
                    }
                )
                .import_file_button()
            )
        statement = self.env["account.bank.statement"].browse(action["domain"][0][2])
        self.assertEqual(statement.journal_id, bban_journal)
        self.assertAlmostEqual(sum(statement.line_ids.mapped("amount")), 355.75)

    def test_statement_import_camt054_chdd_creditor_id(self):
        """A CH-DD notification carries the creditor ID in NtryRef, not an
        IBAN: it must still go to the journal holding that creditor ID, not
        to the journal of the postal account in Acct/IBAN."""
        chf_currency = self.env.ref("base.CHF")
        chf_currency.write({"active": True})
        journals = self.env["account.journal"]
        for code, acc_number in (
            ("TPF54", "CH0000000000000000001"),
            ("TDD54", "41100000000000001"),
        ):
            bank = self.env["res.partner.bank"].create(
                {
                    "acc_number": acc_number,
                    "partner_id": self.env.ref("base.main_partner").id,
                    "company_id": self.env.ref("base.main_company").id,
                }
            )
            journals |= self.env["account.journal"].create(
                {
                    "name": f"Test {code} journal",
                    "code": code,
                    "type": "bank",
                    "bank_account_id": bank.id,
                    "currency_id": chf_currency.id,
                }
            )
        testfile = file_path(
            "account_statement_import_camt54/tests/samples/test-camt054-chdd.xml"
        )
        with open(testfile, "rb") as datafile:
            action = (
                self.env["account.statement.import"]
                .create(
                    {
                        "statement_filename": "test-camt054-chdd.xml",
                        "statement_file": base64.b64encode(datafile.read()),
                    }
                )
                .import_file_button()
            )
        statement = self.env["account.bank.statement"].browse(action["domain"][0][2])
        self.assertEqual(statement.journal_id, journals[1])
        self.assertAlmostEqual(sum(statement.line_ids.mapped("amount")), 150.0)

    def test_statement_import_camt054_qrr_fields(self):
        """The QRR goes in the reference, the additional remittance
        information in the label and the note; without additional
        remittance information, the label falls back to the QRR."""
        self.env.ref("base.CHF").write({"active": True})
        qrr_account_bank = self.env["res.partner.bank"].create(
            {
                "acc_number": "CH0000000000000000002",
                "partner_id": self.env.ref("base.main_partner").id,
                "company_id": self.env.ref("base.main_company").id,
                "bank_id": self.env.ref("base.res_bank_1").id,
            }
        )
        self.env["account.journal"].create(
            {
                "name": "Test QRR journal (camt054)",
                "code": "TQR54",
                "type": "bank",
                "bank_account_id": qrr_account_bank.id,
                "currency_id": self.env.ref("base.CHF").id,
            }
        )
        testfile = file_path(
            "account_statement_import_camt54/tests/samples/test-camt054-qrr.xml"
        )
        with open(testfile, "rb") as datafile:
            action = (
                self.env["account.statement.import"]
                .create(
                    {
                        "statement_filename": "test-camt054-qrr.xml",
                        "statement_file": base64.b64encode(datafile.read()),
                    }
                )
                .import_file_button()
            )
        lines = (
            self.env["account.bank.statement"].browse(action["domain"][0][2]).line_ids
        )
        line_1 = lines.filtered(lambda line: line.ref == "000000000000000000000000001")
        line_2 = lines.filtered(lambda line: line.ref == "000000000000000000000000002")
        self.assertEqual(line_1.payment_ref, "000000000000000000000000001")
        self.assertNotIn("AddtlRmtInf", line_1.narration)
        self.assertEqual(line_2.payment_ref, "Test remittance info")
        self.assertIn(
            "Additional Remittance Information (RmtInf/Strd/AddtlRmtInf): "
            "Test remittance info",
            line_2.narration,
        )

    def test_statement_import_camt054_bankgiro_label(self):
        """Without Ustrd (Swedish Bankgiro), the label is the payer's message
        from the structured remittance information, with the bank's
        transaction id."""
        self.env.ref("base.SEK").write({"active": True})
        bank = self.env["res.partner.bank"].create(
            {
                "acc_number": "000000000000002",
                "partner_id": self.env.ref("base.main_partner").id,
                "company_id": self.env.ref("base.main_company").id,
            }
        )
        self.env["account.journal"].create(
            {
                "name": "Test Bankgiro journal (camt054)",
                "code": "TBG54",
                "type": "bank",
                "bank_account_id": bank.id,
                "currency_id": self.env.ref("base.SEK").id,
            }
        )
        testfile = file_path(
            "account_statement_import_camt54/tests/samples/test-camt054-bankgiro.xml"
        )
        with open(testfile, "rb") as datafile:
            action = (
                self.env["account.statement.import"]
                .create(
                    {
                        "statement_filename": "test-camt054-bankgiro.xml",
                        "statement_file": base64.b64encode(datafile.read()),
                    }
                )
                .import_file_button()
            )
        lines = (
            self.env["account.bank.statement"]
            .browse(action["domain"][0][2])
            .line_ids.sorted("amount")
        )
        self.assertEqual(
            lines.mapped("payment_ref"),
            [
                "Fadder ID: XX000000001 (2000000000000001)",
                "KID nummer: 0000000000001 (2000000000000001)",
                "Kollekt 261101 Fadderbarn Test (2000000000000001)",
            ],
        )
        self.assertEqual(
            lines.mapped("partner_name"),
            ["TEST DEBTOR ONE", "TEST DEBTOR TWO", "TEST CHURCH"],
        )
