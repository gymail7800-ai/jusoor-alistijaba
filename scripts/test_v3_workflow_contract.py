#!/usr/bin/env python3
"""Workflow contract tests for V3's synthetic, browser-local workflow.

These tests inspect the actual workflow handlers and guardrails in index.html.
They are not browser end-to-end tests and do not establish server-side security.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")


def function_source(name):
    marker = f"function {name}("
    start = HTML.find(marker)
    if start < 0:
        raise AssertionError(f"Missing function: {name}")
    end = HTML.find("\nfunction ", start + len(marker))
    return HTML[start:] if end < 0 else HTML[start:end]


class SyntheticWorkflowContractTests(unittest.TestCase):
    def test_duplicate_guard_uses_active_gaps_and_same_site_need(self):
        src = function_source("checkDuplicate")
        self.assertIn("g.status!=='delivered'", src)
        self.assertIn("sameNeed = g.need===n.need", src)
        self.assertIn("g.governorate===n.governorate", src)
        self.assertIn("norm(g.district)===norm(n.district)", src)
        self.assertIn("norm(g.site)===norm(n.site)", src)

    def test_duplicate_guard_checks_gps_radius(self):
        src = function_source("checkDuplicate")
        self.assertIn("g.gps && n.gps", src)
        self.assertIn("haversine(g.gps,n.gps)", src)
        self.assertIn("d<=DUP_RADIUS_M", src)

    def test_gap_creation_requires_field_role_and_valid_location(self):
        src = function_source("createGap")
        for token in ("if(!isRep())", "agent.length<3", "!governorate",
                      "district.length<2", "site.length<3", "!need",
                      "families>0", "est>0", "desc.length<15",
                      "!gps && manual.length<3", "checkDuplicate(n)"):
            with self.subTest(token=token):
                self.assertIn(token, src)
        self.assertIn("state.gaps.push(g)", src)
        self.assertIn("status:'verified'", src)

    def test_supplier_offer_rejects_invalid_and_duplicate_offers(self):
        src = function_source("addOffer")
        for token in ("g.status!=='verified'", "name.length<3", "price>0",
                      "dur>0", "norm(o.supplier)===norm(name)",
                      "g.offers.push(o)", "save()"):
            with self.subTest(token=token):
                self.assertIn(token, src)

    def test_funding_requires_donor_role_and_verified_gap(self):
        src = function_source("adopt")
        for token in ("if(!isDonor())", "g.status!=='verified'",
                      "donor.length<3", "selectedOfferObj(g)",
                      "if(!confirm(", "g.funding=", "g.status='funded'",
                      "save()"):
            with self.subTest(token=token):
                self.assertIn(token, src)

    def test_delivery_requires_field_role_and_funded_gap(self):
        src = function_source("deliver")
        for token in ("if(!isRep())", "g.status!=='funded'",
                      "rec>0", "rec>g.families", "notes.length<10",
                      "!gps && manual.length<3", "if(!confirm(",
                      "g.delivery=", "g.status='delivered'", "save()"):
            with self.subTest(token=token):
                self.assertIn(token, src)

    def test_delivery_records_count_and_location_evidence(self):
        src = function_source("deliver")
        self.assertIn("recipients:rec", src)
        self.assertIn("notes, gps, manualLocation:manual, agent", src)

    def test_workflow_does_not_enable_cloud_sync_in_preview(self):
        self.assertRegex(HTML, r"const\s+sb\s*=\s*null\s*;")
        self.assertIn("لا توجد مزامنة سحابية", HTML)


if __name__ == "__main__":
    unittest.main(verbosity=2)
