from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
from xml.etree import ElementTree as ET

UBL_NS = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
CAC_NS = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
CBC_NS = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
EXT_NS = "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2"

NS = {"ubl": UBL_NS, "cac": CAC_NS, "cbc": CBC_NS, "ext": EXT_NS}
MONEY = Decimal("0.01")
DEFAULT_MAX_PAYABLE_ROUNDING = Decimal("1.00")
DEFAULT_EXEMPTION_CODE = "VATEX-SA-30"
DEFAULT_EXEMPTION_REASON = "التوريدات العقارية المعفاة من الضريبة"
STANDARD_VAT_RATES = {Decimal("5.00"), Decimal("15.00")}

ET.register_namespace("", UBL_NS)
ET.register_namespace("cac", CAC_NS)
ET.register_namespace("cbc", CBC_NS)
ET.register_namespace("ext", EXT_NS)


def _q(value: Any) -> Decimal:
    if value in (None, ""):
        value = 0
    try:
        return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0.00")


def _money_text(value: Decimal) -> str:
    return f"{_q(value):.2f}"


def _text_money(element: ET.Element | None) -> Decimal:
    if element is None:
        return Decimal("0.00")
    return _q(element.text)


def _set_money(element: ET.Element | None, value: Decimal, report: dict, label: str) -> None:
    if element is None:
        return
    old = _text_money(element)
    new = _q(value)
    if old != new:
        report["changes"].append({"field": label, "old": _money_text(old), "new": _money_text(new)})
        element.text = _money_text(new)
    elif element.text != _money_text(new):
        # Normalize representation (e.g. 0.0 -> 0.00) without counting it as a semantic change.
        element.text = _money_text(new)


def _direct_children(parent: ET.Element, namespace: str, tag: str) -> list[ET.Element]:
    return parent.findall(f"{{{namespace}}}{tag}")


def _find(parent: ET.Element | None, path: str) -> ET.Element | None:
    if parent is None:
        return None
    return parent.find(path, NS)


def _set_text(
    element: ET.Element,
    value: str,
    report: dict,
    label: str,
) -> bool:
    old = (element.text or "").strip()
    if old != value:
        report["changes"].append({"field": label, "old": old or "missing", "new": value})
        element.text = value
        return True
    return False


def _ensure_child_before(
    parent: ET.Element,
    namespace: str,
    tag: str,
    before_tags: tuple[str, ...],
) -> ET.Element:
    existing = parent.find(f"{{{namespace}}}{tag}")
    if existing is not None:
        return existing

    new_el = ET.Element(f"{{{namespace}}}{tag}")
    children = list(parent)
    insert_idx = len(children)
    for idx, child in enumerate(children):
        if child.tag in before_tags:
            insert_idx = idx
            break
    parent.insert(insert_idx, new_el)
    return new_el


def _is_zero_rated_standard_category(category_el: ET.Element | None) -> bool:
    if category_el is None:
        return False
    cat_id_el = _find(category_el, "cbc:ID")
    cat_id = (cat_id_el.text or "").strip() if cat_id_el is not None else ""
    if cat_id != "S":
        return False
    percent_el = _find(category_el, "cbc:Percent")
    return percent_el is None or _text_money(percent_el) == Decimal("0.00")


def _taxed_exempt_rate(category_el: ET.Element | None) -> Decimal | None:
    if category_el is None:
        return None
    cat_id_el = _find(category_el, "cbc:ID")
    cat_id = (cat_id_el.text or "").strip() if cat_id_el is not None else ""
    if cat_id != "E":
        return None
    percent_el = _find(category_el, "cbc:Percent")
    if percent_el is None:
        return None
    pct = _text_money(percent_el)
    return pct if pct in STANDARD_VAT_RATES else None


def _remove_child(parent: ET.Element, namespace: str, tag: str, report: dict, label: str) -> bool:
    child = parent.find(f"{{{namespace}}}{tag}")
    if child is None:
        return False
    old = (child.text or "").strip()
    parent.remove(child)
    report["changes"].append({"field": label, "old": old or "present", "new": "removed"})
    return True


def _convert_category_to_standard(
    category_el: ET.Element,
    rate: Decimal,
    report: dict,
    label: str,
) -> bool:
    """Convert an Exempt (E) TaxCategory carrying a standard VAT rate (5%/15%) to S."""
    changed = False

    id_el = _ensure_child_before(
        category_el,
        CBC_NS,
        "ID",
        (
            f"{{{CBC_NS}}}Percent",
            f"{{{CBC_NS}}}TaxExemptionReasonCode",
            f"{{{CBC_NS}}}TaxExemptionReason",
            f"{{{CAC_NS}}}TaxScheme",
        ),
    )
    if _set_text(id_el, "S", report, f"{label}.ID"):
        changed = True

    percent_el = _ensure_child_before(
        category_el,
        CBC_NS,
        "Percent",
        (
            f"{{{CBC_NS}}}TaxExemptionReasonCode",
            f"{{{CBC_NS}}}TaxExemptionReason",
            f"{{{CAC_NS}}}TaxScheme",
        ),
    )
    before_count = len(report["changes"])
    _set_money(percent_el, rate, report, f"{label}.Percent")
    if len(report["changes"]) > before_count:
        changed = True

    if _remove_child(category_el, CBC_NS, "TaxExemptionReasonCode", report, f"{label}.TaxExemptionReasonCode"):
        changed = True
    if _remove_child(category_el, CBC_NS, "TaxExemptionReason", report, f"{label}.TaxExemptionReason"):
        changed = True

    return changed


def _convert_category_to_exempt(
    category_el: ET.Element,
    exemption_code: str,
    exemption_reason: str,
    report: dict,
    label: str,
) -> bool:
    """Convert an invalid S (0%) TaxCategory/ClassifiedTaxCategory to Exempt (E)."""
    changed = False

    id_el = _ensure_child_before(
        category_el,
        CBC_NS,
        "ID",
        (
            f"{{{CBC_NS}}}Percent",
            f"{{{CBC_NS}}}TaxExemptionReasonCode",
            f"{{{CBC_NS}}}TaxExemptionReason",
            f"{{{CAC_NS}}}TaxScheme",
        ),
    )
    if _set_text(id_el, "E", report, f"{label}.ID"):
        changed = True

    percent_el = _ensure_child_before(
        category_el,
        CBC_NS,
        "Percent",
        (
            f"{{{CBC_NS}}}TaxExemptionReasonCode",
            f"{{{CBC_NS}}}TaxExemptionReason",
            f"{{{CAC_NS}}}TaxScheme",
        ),
    )
    before_count = len(report["changes"])
    _set_money(percent_el, Decimal("0.00"), report, f"{label}.Percent")
    if len(report["changes"]) > before_count:
        changed = True

    code_el = _ensure_child_before(
        category_el,
        CBC_NS,
        "TaxExemptionReasonCode",
        (
            f"{{{CBC_NS}}}TaxExemptionReason",
            f"{{{CAC_NS}}}TaxScheme",
        ),
    )
    if _set_text(code_el, exemption_code, report, f"{label}.TaxExemptionReasonCode"):
        changed = True

    reason_el = _ensure_child_before(
        category_el,
        CBC_NS,
        "TaxExemptionReason",
        (f"{{{CAC_NS}}}TaxScheme",),
    )
    if _set_text(reason_el, exemption_reason, report, f"{label}.TaxExemptionReason"):
        changed = True

    return changed


def _add_rule(report: dict, rule: str) -> None:
    if rule not in report["rules"]:
        report["rules"].append(rule)


def normalize_xml(
    xml_text: str,
    max_payable_rounding: Decimal | float | str = DEFAULT_MAX_PAYABLE_ROUNDING,
    exemption_code: str = DEFAULT_EXEMPTION_CODE,
    exemption_reason: str = DEFAULT_EXEMPTION_REASON,
) -> tuple[str, dict]:
    """Normalize RUKN-generated unsigned UBL XML before it is signed.

    The function intentionally changes only derived XML arithmetic fields and invalid
    zero-tax Standard (`S` at `0%`) category metadata when actual VAT is zero. It does
    not modify ERPNext accounting values, taxes, GL entries, or submitted Sales Invoices.

    Covered validation relationships:
      * BR-KSA-51: line amount with VAT = line net amount + line VAT amount
      * BR-KSA-EN16931-07: net item price = gross item price - price allowance
      * BR-CO-10: invoice line extension total = sum of invoice line net amounts
      * BR-CO-11: invoice allowance total = sum of document-level allowances
      * BR-CO-14: invoice VAT total = sum of VAT category tax amounts
      * BR-CO-15: tax inclusive amount = tax exclusive amount + invoice VAT amount
      * BR-CO-16: amount due = tax inclusive - prepaid + payable rounding
      * BR-S-05 / BR-S-06 / BR-KSA-84: fix invalid S (0%) tax categories
      * BR-E-05 / BR-E-06 / BR-E-09: fix invalid E (5%/15% or taxed) categories
    """

    report = {
        "changed": False,
        "changes": [],
        "warnings": [],
        "rules": [],
    }

    if not xml_text or "<Invoice" not in xml_text:
        report["warnings"].append("Input does not look like a UBL Invoice XML document.")
        return xml_text, report

    had_declaration = xml_text.lstrip().startswith("<?xml")
    root = ET.fromstring(xml_text)

    # Inspect top-level TaxTotal first so document-level allowances and lines know
    # whether the invoice has an active standard VAT rate (5% / 15%) or is zero-tax.
    top_tax_totals = _direct_children(root, CAC_NS, "TaxTotal")
    invoice_tax_total = Decimal("0.00")
    active_standard_rates: set[Decimal] = set()
    has_exempt_subtotal = False
    if top_tax_totals:
        invoice_tax = top_tax_totals[0]
        subtotal_nodes = _direct_children(invoice_tax, CAC_NS, "TaxSubtotal")
        tax_amount_el = _find(invoice_tax, "cbc:TaxAmount")
        if subtotal_nodes:
            subtotal_sum = sum(
                (_text_money(_find(subtotal, "cbc:TaxAmount")) for subtotal in subtotal_nodes),
                Decimal("0.00"),
            )
            before_count = len(report["changes"])
            _set_money(tax_amount_el, _q(subtotal_sum), report, "TaxTotal.TaxAmount")
            if len(report["changes"]) > before_count:
                _add_rule(report, "BR-CO-14")

            for idx, subtotal in enumerate(subtotal_nodes, start=1):
                sub_tax = _text_money(_find(subtotal, "cbc:TaxAmount"))
                sub_cat = _find(subtotal, "cac:TaxCategory")
                if sub_cat is None:
                    continue
                sub_id_el = _find(sub_cat, "cbc:ID")
                sub_id = (sub_id_el.text or "").strip() if sub_id_el is not None else ""
                sub_percent = _text_money(_find(sub_cat, "cbc:Percent"))
                exempt_standard_rate = _taxed_exempt_rate(sub_cat)
                if sub_id == "E" and sub_tax > Decimal("0.00") and exempt_standard_rate is not None:
                    if _convert_category_to_standard(
                        sub_cat,
                        exempt_standard_rate,
                        report,
                        f"TaxTotal.TaxSubtotal[{idx}].TaxCategory",
                    ):
                        _add_rule(report, "BR-E-09")
                    active_standard_rates.add(exempt_standard_rate)
                elif sub_id == "E":
                    has_exempt_subtotal = True
                elif sub_id == "S" and sub_percent in STANDARD_VAT_RATES and sub_tax > Decimal("0.00"):
                    active_standard_rates.add(sub_percent)
                elif sub_tax == Decimal("0.00") and _is_zero_rated_standard_category(sub_cat):
                    if _convert_category_to_exempt(
                        sub_cat,
                        exemption_code,
                        exemption_reason,
                        report,
                        f"TaxTotal.TaxSubtotal[{idx}].TaxCategory",
                    ):
                        _add_rule(report, "BR-KSA-84")
                        has_exempt_subtotal = True

        invoice_tax_total = _text_money(tax_amount_el)

    # 1) Normalize every invoice line using the values that will actually appear in XML.
    line_extension_sum = Decimal("0.00")
    line_nodes = _direct_children(root, CAC_NS, "InvoiceLine")

    for line in line_nodes:
        line_id = (_find(line, "cbc:ID").text if _find(line, "cbc:ID") is not None else "?")
        line_extension = _find(line, "cbc:LineExtensionAmount")
        line_net = _text_money(line_extension)
        _set_money(line_extension, line_net, report, f"InvoiceLine[{line_id}].LineExtensionAmount")
        line_extension_sum += line_net

        line_tax_total = _find(line, "cac:TaxTotal")
        line_tax = _text_money(_find(line_tax_total, "cbc:TaxAmount"))
        rounding_amount = _find(line_tax_total, "cbc:RoundingAmount")
        if rounding_amount is not None:
            expected_line_with_vat = _q(line_net + line_tax)
            before_count = len(report["changes"])
            _set_money(
                rounding_amount,
                expected_line_with_vat,
                report,
                f"InvoiceLine[{line_id}].RoundingAmount",
            )
            if len(report["changes"]) > before_count:
                _add_rule(report, "BR-KSA-51")

        classified_cat = _find(line, "cac:Item/cac:ClassifiedTaxCategory")
        exempt_standard_rate = _taxed_exempt_rate(classified_cat)
        if line_tax > Decimal("0.00") and exempt_standard_rate is not None:
            if _convert_category_to_standard(
                classified_cat,
                exempt_standard_rate,
                report,
                f"InvoiceLine[{line_id}].ClassifiedTaxCategory",
            ):
                _add_rule(report, "BR-E-05")
        elif (
            line_tax == Decimal("0.00")
            and exempt_standard_rate is not None
            and not has_exempt_subtotal
            and len(active_standard_rates) == 1
            and line_net == Decimal("0.00")
        ):
            if _convert_category_to_standard(
                classified_cat,
                exempt_standard_rate,
                report,
                f"InvoiceLine[{line_id}].ClassifiedTaxCategory",
            ):
                _add_rule(report, "BR-E-05")
        elif line_tax == Decimal("0.00") and exempt_standard_rate is not None and has_exempt_subtotal:
            percent_el = _find(classified_cat, "cbc:Percent")
            before_count = len(report["changes"])
            _set_money(percent_el, Decimal("0.00"), report, f"InvoiceLine[{line_id}].ClassifiedTaxCategory.Percent")
            if len(report["changes"]) > before_count:
                _add_rule(report, "BR-E-05")
        elif (
            line_tax == Decimal("0.00")
            and (has_exempt_subtotal or not active_standard_rates)
            and _is_zero_rated_standard_category(classified_cat)
        ):
            if _convert_category_to_exempt(
                classified_cat,
                exemption_code,
                exemption_reason,
                report,
                f"InvoiceLine[{line_id}].ClassifiedTaxCategory",
            ):
                _add_rule(report, "BR-S-05")
                _add_rule(report, "BR-KSA-84")

        # Price-level allowance arithmetic (BT-146 = BT-148 - BT-147).
        price = _find(line, "cac:Price")
        if price is not None:
            price_amount_el = _find(price, "cbc:PriceAmount")
            price_amount = _text_money(price_amount_el)
            _set_money(price_amount_el, price_amount, report, f"InvoiceLine[{line_id}].PriceAmount")

            price_allowances = _direct_children(price, CAC_NS, "AllowanceCharge")
            for allowance in price_allowances:
                charge_indicator = _find(allowance, "cbc:ChargeIndicator")
                is_allowance = charge_indicator is None or (charge_indicator.text or "").strip().lower() == "false"
                if not is_allowance:
                    continue

                allowance_amount_el = _find(allowance, "cbc:Amount")
                base_amount_el = _find(allowance, "cbc:BaseAmount")
                if allowance_amount_el is None or base_amount_el is None:
                    continue

                allowance_amount = _text_money(allowance_amount_el)
                _set_money(
                    allowance_amount_el,
                    allowance_amount,
                    report,
                    f"InvoiceLine[{line_id}].PriceAllowanceAmount",
                )
                expected_gross = _q(price_amount + allowance_amount)
                before_count = len(report["changes"])
                _set_money(
                    base_amount_el,
                    expected_gross,
                    report,
                    f"InvoiceLine[{line_id}].PriceBaseAmount",
                )
                if (
                    len(report["changes"]) > before_count
                    and "BR-KSA-EN16931-07" not in report["rules"]
                ):
                    report["rules"].append("BR-KSA-EN16931-07")
                # RUKN emits a single price allowance. If a future version emits more,
                # process each independently rather than combining unrelated bases.

    legal_total = _find(root, "cac:LegalMonetaryTotal")
    if legal_total is not None:
        line_extension_total = _find(legal_total, "cbc:LineExtensionAmount")
        if line_extension_total is not None:
            before_count = len(report["changes"])
            _set_money(line_extension_total, _q(line_extension_sum), report, "LegalMonetaryTotal.LineExtensionAmount")
            if len(report["changes"]) > before_count and "BR-CO-10" not in report["rules"]:
                report["rules"].append("BR-CO-10")

    # 2) Normalize document-level allowance total and invalid S (0%) allowance categories.
    doc_allowance_sum = Decimal("0.00")
    for idx, allowance in enumerate(_direct_children(root, CAC_NS, "AllowanceCharge"), start=1):
        charge_indicator = _find(allowance, "cbc:ChargeIndicator")
        is_allowance = charge_indicator is None or (charge_indicator.text or "").strip().lower() == "false"
        allowance_amount = _text_money(_find(allowance, "cbc:Amount"))
        if is_allowance:
            doc_allowance_sum += allowance_amount

        allowance_cat = _find(allowance, "cac:TaxCategory")
        allowance_cat_id_el = _find(allowance_cat, "cbc:ID")
        allowance_cat_id = (
            (allowance_cat_id_el.text or "").strip() if allowance_cat_id_el is not None else ""
        )
        exempt_standard_rate = _taxed_exempt_rate(allowance_cat)
        if exempt_standard_rate is not None and not has_exempt_subtotal and exempt_standard_rate in active_standard_rates:
            if _convert_category_to_standard(
                allowance_cat,
                exempt_standard_rate,
                report,
                f"AllowanceCharge[{idx}].TaxCategory",
            ):
                _add_rule(report, "BR-E-06" if is_allowance else "BR-KSA-84")
        elif (
            allowance_cat_id == "E"
            and not has_exempt_subtotal
            and len(active_standard_rates) == 1
            and allowance_amount == Decimal("0.00")
        ):
            target_rate = next(iter(active_standard_rates))
            if _convert_category_to_standard(
                allowance_cat,
                target_rate,
                report,
                f"AllowanceCharge[{idx}].TaxCategory",
            ):
                _add_rule(report, "BR-E-06" if is_allowance else "BR-KSA-84")
        elif exempt_standard_rate is not None and has_exempt_subtotal and not active_standard_rates:
            percent_el = _find(allowance_cat, "cbc:Percent")
            before_count = len(report["changes"])
            _set_money(percent_el, Decimal("0.00"), report, f"AllowanceCharge[{idx}].TaxCategory.Percent")
            if len(report["changes"]) > before_count:
                _add_rule(report, "BR-E-06" if is_allowance else "BR-KSA-84")
        elif _is_zero_rated_standard_category(allowance_cat):
            if len(active_standard_rates) == 1 and allowance_amount == Decimal("0.00"):
                target_rate = next(iter(active_standard_rates))
                percent_el = _ensure_child_before(
                    allowance_cat,
                    CBC_NS,
                    "Percent",
                    (
                        f"{{{CBC_NS}}}TaxExemptionReasonCode",
                        f"{{{CBC_NS}}}TaxExemptionReason",
                        f"{{{CAC_NS}}}TaxScheme",
                    ),
                )
                before_count = len(report["changes"])
                _set_money(
                    percent_el,
                    target_rate,
                    report,
                    f"AllowanceCharge[{idx}].TaxCategory.Percent",
                )
                if len(report["changes"]) > before_count:
                    _add_rule(report, "BR-S-06" if is_allowance else "BR-KSA-84")
                    _add_rule(report, "BR-KSA-84")
            elif not active_standard_rates and (
                invoice_tax_total == Decimal("0.00") or allowance_amount == Decimal("0.00")
            ):
                if _convert_category_to_exempt(
                    allowance_cat,
                    exemption_code,
                    exemption_reason,
                    report,
                    f"AllowanceCharge[{idx}].TaxCategory",
                ):
                    _add_rule(report, "BR-S-06" if is_allowance else "BR-KSA-84")
                    _add_rule(report, "BR-KSA-84")

    if legal_total is not None:
        allowance_total = _find(legal_total, "cbc:AllowanceTotalAmount")
        if allowance_total is not None:
            before_count = len(report["changes"])
            _set_money(allowance_total, _q(doc_allowance_sum), report, "LegalMonetaryTotal.AllowanceTotalAmount")
            if len(report["changes"]) > before_count:
                _add_rule(report, "BR-CO-11")

    # 3) Legal monetary totals. Preserve PayableAmount and express any small delta as
    # PayableRoundingAmount instead of changing VAT/accounting values.
    if legal_total is not None:
        tax_exclusive_el = _find(legal_total, "cbc:TaxExclusiveAmount")
        tax_inclusive_el = _find(legal_total, "cbc:TaxInclusiveAmount")
        payable_el = _find(legal_total, "cbc:PayableAmount")
        prepaid_el = _find(legal_total, "cbc:PrepaidAmount")
        rounding_el = _find(legal_total, "cbc:PayableRoundingAmount")

        tax_exclusive = _text_money(tax_exclusive_el)
        expected_tax_inclusive = _q(tax_exclusive + invoice_tax_total)
        payable = _text_money(payable_el) if payable_el is not None else expected_tax_inclusive
        prepaid = _text_money(prepaid_el)
        required_rounding = _q(payable + prepaid - expected_tax_inclusive)
        max_rounding = abs(_q(max_payable_rounding))

        if abs(required_rounding) <= max_rounding:
            before_count = len(report["changes"])
            _set_money(tax_inclusive_el, expected_tax_inclusive, report, "LegalMonetaryTotal.TaxInclusiveAmount")
            if len(report["changes"]) > before_count and "BR-CO-15" not in report["rules"]:
                report["rules"].append("BR-CO-15")

            if required_rounding == Decimal("0.00"):
                if rounding_el is not None:
                    old = _text_money(rounding_el)
                    legal_total.remove(rounding_el)
                    report["changes"].append(
                        {
                            "field": "LegalMonetaryTotal.PayableRoundingAmount",
                            "old": _money_text(old),
                            "new": "removed",
                        }
                    )
                    if "BR-CO-16" not in report["rules"]:
                        report["rules"].append("BR-CO-16")
            else:
                if rounding_el is None:
                    rounding_el = ET.Element(f"{{{CBC_NS}}}PayableRoundingAmount")
                    currency_id = None
                    if payable_el is not None:
                        currency_id = payable_el.attrib.get("currencyID")
                    elif tax_inclusive_el is not None:
                        currency_id = tax_inclusive_el.attrib.get("currencyID")
                    if currency_id:
                        rounding_el.set("currencyID", currency_id)

                    children = list(legal_total)
                    insert_before = prepaid_el if prepaid_el is not None else payable_el
                    if insert_before is not None and insert_before in children:
                        legal_total.insert(children.index(insert_before), rounding_el)
                    else:
                        legal_total.append(rounding_el)
                    rounding_el.text = "0.00"

                before_count = len(report["changes"])
                _set_money(
                    rounding_el,
                    required_rounding,
                    report,
                    "LegalMonetaryTotal.PayableRoundingAmount",
                )
                if len(report["changes"]) > before_count and "BR-CO-16" not in report["rules"]:
                    report["rules"].append("BR-CO-16")
        else:
            report["warnings"].append(
                "Skipped LegalMonetaryTotal auto-fix because the required payable rounding "
                f"({required_rounding}) exceeds the safety limit ({max_rounding})."
            )

    report["changed"] = bool(report["changes"])

    if had_declaration:
        normalized = ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
    else:
        normalized = ET.tostring(root, encoding="unicode")

    return normalized, report


def normalize_xml_copy(xml_text: str, **kwargs) -> str:
    """Compatibility helper returning only normalized XML."""
    normalized, _ = normalize_xml(xml_text, **kwargs)
    return normalized
