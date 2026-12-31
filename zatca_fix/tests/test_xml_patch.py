import unittest
from xml.etree import ElementTree as ET

from zatca_fix.xml_patch import CAC_NS, CBC_NS, NS, normalize_xml


XML_TEMPLATE = '''<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
 <cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:Amount currencyID="SAR">0.00</cbc:Amount></cac:AllowanceCharge>
 <cac:TaxTotal><cbc:TaxAmount currencyID="SAR">68.85</cbc:TaxAmount><cac:TaxSubtotal><cbc:TaxableAmount currencyID="SAR">458.97</cbc:TaxableAmount><cbc:TaxAmount currencyID="SAR">68.85</cbc:TaxAmount></cac:TaxSubtotal></cac:TaxTotal>
 <cac:TaxTotal><cbc:TaxAmount currencyID="SAR">68.85</cbc:TaxAmount></cac:TaxTotal>
 <cac:LegalMonetaryTotal>
  <cbc:LineExtensionAmount currencyID="SAR">458.97</cbc:LineExtensionAmount>
  <cbc:TaxExclusiveAmount currencyID="SAR">458.97</cbc:TaxExclusiveAmount>
  <cbc:TaxInclusiveAmount currencyID="SAR">527.81</cbc:TaxInclusiveAmount>
  <cbc:AllowanceTotalAmount currencyID="SAR">0.00</cbc:AllowanceTotalAmount>
  <cbc:PayableAmount currencyID="SAR">527.81</cbc:PayableAmount>
 </cac:LegalMonetaryTotal>
 <cac:InvoiceLine>
  <cbc:ID>1</cbc:ID>
  <cbc:LineExtensionAmount currencyID="SAR">458.97</cbc:LineExtensionAmount>
  <cac:TaxTotal><cbc:TaxAmount currencyID="SAR">68.85</cbc:TaxAmount><cbc:RoundingAmount currencyID="SAR">527.81</cbc:RoundingAmount></cac:TaxTotal>
  <cac:Price><cbc:PriceAmount currencyID="SAR">458.97</cbc:PriceAmount></cac:Price>
 </cac:InvoiceLine>
</Invoice>'''


class XMLPatchTests(unittest.TestCase):
    def test_rounding_and_totals(self):
        fixed, report = normalize_xml(XML_TEMPLATE)
        root = ET.fromstring(fixed)
        legal = root.find('cac:LegalMonetaryTotal', NS)
        self.assertEqual(legal.find('cbc:TaxInclusiveAmount', NS).text, '527.82')
        self.assertEqual(legal.find('cbc:PayableRoundingAmount', NS).text, '-0.01')
        self.assertEqual(legal.find('cbc:PayableAmount', NS).text, '527.81')

        line = root.find('cac:InvoiceLine', NS)
        self.assertEqual(line.find('cac:TaxTotal/cbc:RoundingAmount', NS).text, '527.82')
        self.assertIn('BR-KSA-51', report['rules'])
        self.assertIn('BR-CO-15', report['rules'])
        self.assertIn('BR-CO-16', report['rules'])

    def test_positive_payable_rounding(self):
        xml = XML_TEMPLATE.replace('527.81</cbc:TaxInclusiveAmount>', '527.82</cbc:TaxInclusiveAmount>').replace(
            '527.81</cbc:PayableAmount>', '527.83</cbc:PayableAmount>'
        )
        fixed, _ = normalize_xml(xml)
        root = ET.fromstring(fixed)
        legal = root.find('cac:LegalMonetaryTotal', NS)
        self.assertEqual(legal.find('cbc:PayableRoundingAmount', NS).text, '0.01')

    def test_price_allowance_equation(self):
        xml = XML_TEMPLATE.replace(
            '<cac:Price><cbc:PriceAmount currencyID="SAR">458.97</cbc:PriceAmount></cac:Price>',
            '<cac:Price><cbc:PriceAmount currencyID="SAR">80.00</cbc:PriceAmount>'
            '<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator>'
            '<cbc:Amount currencyID="SAR">20.00</cbc:Amount>'
            '<cbc:BaseAmount currencyID="SAR">99.99</cbc:BaseAmount></cac:AllowanceCharge></cac:Price>'
        )
        fixed, report = normalize_xml(xml)
        root = ET.fromstring(fixed)
        base = root.find('cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cbc:BaseAmount', NS)
        self.assertEqual(base.text, '100.00')
        self.assertIn('BR-KSA-EN16931-07', report['rules'])

    def test_zero_tax_standard_category_converted_to_exempt(self):
        xml = '''<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
 <cac:AllowanceCharge>
  <cbc:ChargeIndicator>false</cbc:ChargeIndicator>
  <cbc:Amount currencyID="SAR">0.0</cbc:Amount>
  <cac:TaxCategory>
   <cbc:ID>S</cbc:ID>
   <cbc:Percent>0.0</cbc:Percent>
   <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
  </cac:TaxCategory>
 </cac:AllowanceCharge>
 <cac:TaxTotal>
  <cbc:TaxAmount currencyID="SAR">0.00</cbc:TaxAmount>
  <cac:TaxSubtotal>
   <cbc:TaxableAmount currencyID="SAR">1177.07</cbc:TaxableAmount>
   <cbc:TaxAmount currencyID="SAR">0.00</cbc:TaxAmount>
   <cac:TaxCategory>
    <cbc:ID>S</cbc:ID>
    <cbc:Percent>0.0</cbc:Percent>
    <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
   </cac:TaxCategory>
  </cac:TaxSubtotal>
 </cac:TaxTotal>
 <cac:TaxTotal><cbc:TaxAmount currencyID="SAR">0.00</cbc:TaxAmount></cac:TaxTotal>
 <cac:LegalMonetaryTotal>
  <cbc:LineExtensionAmount currencyID="SAR">1177.07</cbc:LineExtensionAmount>
  <cbc:TaxExclusiveAmount currencyID="SAR">1177.07</cbc:TaxExclusiveAmount>
  <cbc:TaxInclusiveAmount currencyID="SAR">1177.07</cbc:TaxInclusiveAmount>
  <cbc:AllowanceTotalAmount currencyID="SAR">0.00</cbc:AllowanceTotalAmount>
  <cbc:PayableAmount currencyID="SAR">1177.07</cbc:PayableAmount>
 </cac:LegalMonetaryTotal>
 <cac:InvoiceLine>
  <cbc:ID>1</cbc:ID>
  <cbc:LineExtensionAmount currencyID="SAR">1177.07</cbc:LineExtensionAmount>
  <cac:TaxTotal><cbc:TaxAmount currencyID="SAR">0.00</cbc:TaxAmount><cbc:RoundingAmount currencyID="SAR">1177.07</cbc:RoundingAmount></cac:TaxTotal>
  <cac:Item>
   <cbc:Name>Test Item</cbc:Name>
   <cac:ClassifiedTaxCategory>
    <cbc:ID>S</cbc:ID>
    <cbc:Percent>0.0</cbc:Percent>
    <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
   </cac:ClassifiedTaxCategory>
  </cac:Item>
  <cac:Price><cbc:PriceAmount currencyID="SAR">1177.07</cbc:PriceAmount></cac:Price>
 </cac:InvoiceLine>
</Invoice>'''

        fixed, report = normalize_xml(xml)
        root = ET.fromstring(fixed)

        for cat_path in (
            'cac:AllowanceCharge/cac:TaxCategory',
            'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory',
            'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory',
        ):
            cat = root.find(cat_path, NS)
            self.assertEqual(cat.find('cbc:ID', NS).text, 'E')
            self.assertEqual(cat.find('cbc:Percent', NS).text, '0.00')
            self.assertEqual(cat.find('cbc:TaxExemptionReasonCode', NS).text, 'VATEX-SA-30')
            self.assertEqual(
                cat.find('cbc:TaxExemptionReason', NS).text,
                'التوريدات العقارية المعفاة من الضريبة',
            )
            child_tags = [child.tag for child in cat]
            self.assertLess(
                child_tags.index(f'{{{CBC_NS}}}TaxExemptionReason'),
                child_tags.index(f'{{{CAC_NS}}}TaxScheme'),
            )

        self.assertIn('BR-S-05', report['rules'])
        self.assertIn('BR-S-06', report['rules'])
        self.assertIn('BR-KSA-84', report['rules'])

    def test_taxed_exempt_category_converted_to_standard(self):
        xml = '''<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
 <cac:AllowanceCharge>
  <cbc:ChargeIndicator>false</cbc:ChargeIndicator>
  <cbc:Amount currencyID="SAR">0.00</cbc:Amount>
  <cac:TaxCategory>
   <cbc:ID>E</cbc:ID>
   <cbc:Percent>15.0</cbc:Percent>
   <cbc:TaxExemptionReasonCode>VATEX-SA-30</cbc:TaxExemptionReasonCode>
   <cbc:TaxExemptionReason>التوريدات العقارية المعفاة من الضريبة</cbc:TaxExemptionReason>
   <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
  </cac:TaxCategory>
 </cac:AllowanceCharge>
 <cac:TaxTotal>
  <cbc:TaxAmount currencyID="SAR">15.00</cbc:TaxAmount>
  <cac:TaxSubtotal>
   <cbc:TaxableAmount currencyID="SAR">100.00</cbc:TaxableAmount>
   <cbc:TaxAmount currencyID="SAR">15.00</cbc:TaxAmount>
   <cac:TaxCategory>
    <cbc:ID>E</cbc:ID>
    <cbc:Percent>15.0</cbc:Percent>
    <cbc:TaxExemptionReasonCode>VATEX-SA-30</cbc:TaxExemptionReasonCode>
    <cbc:TaxExemptionReason>التوريدات العقارية المعفاة من الضريبة</cbc:TaxExemptionReason>
    <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
   </cac:TaxCategory>
  </cac:TaxSubtotal>
 </cac:TaxTotal>
 <cac:LegalMonetaryTotal>
  <cbc:LineExtensionAmount currencyID="SAR">100.00</cbc:LineExtensionAmount>
  <cbc:TaxExclusiveAmount currencyID="SAR">100.00</cbc:TaxExclusiveAmount>
  <cbc:TaxInclusiveAmount currencyID="SAR">115.00</cbc:TaxInclusiveAmount>
  <cbc:AllowanceTotalAmount currencyID="SAR">0.00</cbc:AllowanceTotalAmount>
  <cbc:PayableAmount currencyID="SAR">115.00</cbc:PayableAmount>
 </cac:LegalMonetaryTotal>
 <cac:InvoiceLine>
  <cbc:ID>1</cbc:ID>
  <cbc:LineExtensionAmount currencyID="SAR">100.00</cbc:LineExtensionAmount>
  <cac:TaxTotal><cbc:TaxAmount currencyID="SAR">15.00</cbc:TaxAmount><cbc:RoundingAmount currencyID="SAR">115.00</cbc:RoundingAmount></cac:TaxTotal>
  <cac:Item>
   <cbc:Name>Taxed Item</cbc:Name>
   <cac:ClassifiedTaxCategory>
    <cbc:ID>E</cbc:ID>
    <cbc:Percent>15.0</cbc:Percent>
    <cbc:TaxExemptionReasonCode>VATEX-SA-30</cbc:TaxExemptionReasonCode>
    <cbc:TaxExemptionReason>التوريدات العقارية المعفاة من الضريبة</cbc:TaxExemptionReason>
    <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
   </cac:ClassifiedTaxCategory>
  </cac:Item>
  <cac:Price><cbc:PriceAmount currencyID="SAR">100.00</cbc:PriceAmount></cac:Price>
 </cac:InvoiceLine>
</Invoice>'''

        fixed, report = normalize_xml(xml)
        root = ET.fromstring(fixed)

        for cat_path in (
            'cac:AllowanceCharge/cac:TaxCategory',
            'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory',
            'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory',
        ):
            cat = root.find(cat_path, NS)
            self.assertEqual(cat.find('cbc:ID', NS).text, 'S')
            self.assertEqual(cat.find('cbc:Percent', NS).text, '15.00')
            self.assertIsNone(cat.find('cbc:TaxExemptionReasonCode', NS))
            self.assertIsNone(cat.find('cbc:TaxExemptionReason', NS))

        self.assertIn('BR-E-05', report['rules'])
        self.assertIn('BR-E-06', report['rules'])
        self.assertIn('BR-E-09', report['rules'])

    def test_standard_invoice_zero_allowance_inherits_active_vat_rate(self):
        xml = '''<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
 <cac:AllowanceCharge>
  <cbc:ChargeIndicator>false</cbc:ChargeIndicator>
  <cbc:Amount currencyID="SAR">0.00</cbc:Amount>
  <cac:TaxCategory>
   <cbc:ID>S</cbc:ID>
   <cbc:Percent>0.0</cbc:Percent>
   <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
  </cac:TaxCategory>
 </cac:AllowanceCharge>
 <cac:TaxTotal>
  <cbc:TaxAmount currencyID="SAR">15.00</cbc:TaxAmount>
  <cac:TaxSubtotal>
   <cbc:TaxableAmount currencyID="SAR">100.00</cbc:TaxableAmount>
   <cbc:TaxAmount currencyID="SAR">15.00</cbc:TaxAmount>
   <cac:TaxCategory>
    <cbc:ID>S</cbc:ID>
    <cbc:Percent>15.00</cbc:Percent>
    <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
   </cac:TaxCategory>
  </cac:TaxSubtotal>
 </cac:TaxTotal>
 <cac:LegalMonetaryTotal>
  <cbc:LineExtensionAmount currencyID="SAR">100.00</cbc:LineExtensionAmount>
  <cbc:TaxExclusiveAmount currencyID="SAR">100.00</cbc:TaxExclusiveAmount>
  <cbc:TaxInclusiveAmount currencyID="SAR">115.00</cbc:TaxInclusiveAmount>
  <cbc:AllowanceTotalAmount currencyID="SAR">0.00</cbc:AllowanceTotalAmount>
  <cbc:PayableAmount currencyID="SAR">115.00</cbc:PayableAmount>
 </cac:LegalMonetaryTotal>
 <cac:InvoiceLine>
  <cbc:ID>1</cbc:ID>
  <cbc:LineExtensionAmount currencyID="SAR">100.00</cbc:LineExtensionAmount>
  <cac:TaxTotal><cbc:TaxAmount currencyID="SAR">15.00</cbc:TaxAmount><cbc:RoundingAmount currencyID="SAR">115.00</cbc:RoundingAmount></cac:TaxTotal>
  <cac:Item>
   <cbc:Name>Taxed Item</cbc:Name>
   <cac:ClassifiedTaxCategory>
    <cbc:ID>S</cbc:ID>
    <cbc:Percent>15.00</cbc:Percent>
    <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
   </cac:ClassifiedTaxCategory>
  </cac:Item>
  <cac:Price><cbc:PriceAmount currencyID="SAR">100.00</cbc:PriceAmount></cac:Price>
 </cac:InvoiceLine>
</Invoice>'''

        fixed, report = normalize_xml(xml)
        root = ET.fromstring(fixed)
        allowance_cat = root.find('cac:AllowanceCharge/cac:TaxCategory', NS)
        self.assertEqual(allowance_cat.find('cbc:ID', NS).text, 'S')
        self.assertEqual(allowance_cat.find('cbc:Percent', NS).text, '15.00')
        self.assertIn('BR-S-06', report['rules'])
        self.assertIn('BR-KSA-84', report['rules'])

    def test_taxed_exempt_category_converted_to_standard(self):
        xml = '''<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
 <cac:AllowanceCharge>
  <cbc:ChargeIndicator>false</cbc:ChargeIndicator>
  <cbc:Amount currencyID="SAR">0.00</cbc:Amount>
  <cac:TaxCategory>
   <cbc:ID>E</cbc:ID>
   <cbc:Percent>15.0</cbc:Percent>
   <cbc:TaxExemptionReasonCode>VATEX-SA-30</cbc:TaxExemptionReasonCode>
   <cbc:TaxExemptionReason>التوريدات العقارية المعفاة من الضريبة</cbc:TaxExemptionReason>
   <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
  </cac:TaxCategory>
 </cac:AllowanceCharge>
 <cac:TaxTotal>
  <cbc:TaxAmount currencyID="SAR">15.00</cbc:TaxAmount>
  <cac:TaxSubtotal>
   <cbc:TaxableAmount currencyID="SAR">100.00</cbc:TaxableAmount>
   <cbc:TaxAmount currencyID="SAR">15.00</cbc:TaxAmount>
   <cac:TaxCategory>
    <cbc:ID>E</cbc:ID>
    <cbc:Percent>15.0</cbc:Percent>
    <cbc:TaxExemptionReasonCode>VATEX-SA-30</cbc:TaxExemptionReasonCode>
    <cbc:TaxExemptionReason>التوريدات العقارية المعفاة من الضريبة</cbc:TaxExemptionReason>
    <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
   </cac:TaxCategory>
  </cac:TaxSubtotal>
 </cac:TaxTotal>
 <cac:LegalMonetaryTotal>
  <cbc:LineExtensionAmount currencyID="SAR">100.00</cbc:LineExtensionAmount>
  <cbc:TaxExclusiveAmount currencyID="SAR">100.00</cbc:TaxExclusiveAmount>
  <cbc:TaxInclusiveAmount currencyID="SAR">115.00</cbc:TaxInclusiveAmount>
  <cbc:AllowanceTotalAmount currencyID="SAR">0.00</cbc:AllowanceTotalAmount>
  <cbc:PayableAmount currencyID="SAR">115.00</cbc:PayableAmount>
 </cac:LegalMonetaryTotal>
 <cac:InvoiceLine>
  <cbc:ID>1</cbc:ID>
  <cbc:LineExtensionAmount currencyID="SAR">100.00</cbc:LineExtensionAmount>
  <cac:TaxTotal><cbc:TaxAmount currencyID="SAR">15.00</cbc:TaxAmount><cbc:RoundingAmount currencyID="SAR">115.00</cbc:RoundingAmount></cac:TaxTotal>
  <cac:Item>
   <cbc:Name>Taxed Item</cbc:Name>
   <cac:ClassifiedTaxCategory>
    <cbc:ID>E</cbc:ID>
    <cbc:Percent>15.0</cbc:Percent>
    <cbc:TaxExemptionReasonCode>VATEX-SA-30</cbc:TaxExemptionReasonCode>
    <cbc:TaxExemptionReason>التوريدات العقارية المعفاة من الضريبة</cbc:TaxExemptionReason>
    <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
   </cac:ClassifiedTaxCategory>
  </cac:Item>
  <cac:Price><cbc:PriceAmount currencyID="SAR">100.00</cbc:PriceAmount></cac:Price>
 </cac:InvoiceLine>
</Invoice>'''

        fixed, report = normalize_xml(xml)
        root = ET.fromstring(fixed)

        for cat_path in (
            'cac:AllowanceCharge/cac:TaxCategory',
            'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory',
            'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory',
        ):
            cat = root.find(cat_path, NS)
            self.assertEqual(cat.find('cbc:ID', NS).text, 'S')
            self.assertEqual(cat.find('cbc:Percent', NS).text, '15.00')
            self.assertIsNone(cat.find('cbc:TaxExemptionReasonCode', NS))
            self.assertIsNone(cat.find('cbc:TaxExemptionReason', NS))

        self.assertIn('BR-E-05', report['rules'])
        self.assertIn('BR-E-06', report['rules'])
        self.assertIn('BR-E-09', report['rules'])


if __name__ == '__main__':
    unittest.main()
