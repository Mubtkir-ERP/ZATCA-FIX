<!-- MUBTKIR-UNIFIED-README-START -->
## توافق الفوترة الإلكترونية (ZATCA) | ZATCA Fix

طبقة توافق وإصلاحات آمنة لمعالجة تقريب XML ومتطلبات هيئة الزكاة والضريبة والجمارك (المرحلة الثانية).
* **الفئة المستهدفة:** الشركات والمؤسسات في المملكة العربية السعودية المطبّقة للفوترة الإلكترونية.

Safe XML-level compatibility and rounding fixes for Saudi ZATCA Phase 2 e-invoicing on ERPNext.
* **Target Audience:** Businesses in Saudi Arabia using ERPNext with ZATCA Phase 2 compliance.

### تواصل معنا | Contact & Sales — [مبتكر للأنظمة السحابية | Mubtkir ERP](https://mubtkir.com)

* 🌐 **الموقع الرسمي | Website:** [Mubtkir ERP — حلول ERPNext السحابية](https://mubtkir.com)
* 📧 **البريد الإلكتروني | Email:** [sales@mubtkir.com](mailto:sales@mubtkir.com)
* 📱 **الجوال | Mobile:** [+966547706865](tel:+966547706865)
* 💬 **واتساب | WhatsApp:** [+966126810486](https://wa.me/966126810486)

<!-- MUBTKIR-UNIFIED-README-END -->

# ZATCA Fix 0.3.0

A safe compatibility layer for **RUKN / KSA Compliance** on ERPNext.

## What changed in 0.3.0

- Added safe XML normalization for `BR-S-05`, `BR-S-06`, and `BR-KSA-84` when an invoice has `0.00` VAT but RUKN emitted Standard category `S` with `0%` (converts it to Exempt `E` with `VATEX-SA-30` / `التوريدات العقارية المعفاة من الضريبة`, configurable via `site_config.json` keys `zatca_fix_exemption_code` and `zatca_fix_exemption_reason`), and aligns `0.00` document allowances on active `5%`/`15%` invoices to the active VAT rate.
- Added safe XML normalization for `BR-E-05`, `BR-E-06`, and `BR-E-09` when an invoice actually carries `5%`/`15%` VAT (`TaxAmount > 0`) while RUKN emitted Exempt category `E` (converts `E` back to `S` and strips exemption reason tags so the XML matches the invoice's actual accounting VAT).

## What changed in 0.2.0

Older versions of this app attempted to fix ZATCA validation errors by changing tax and total fields directly on submitted Sales Invoices. That approach has been removed.

This version fixes the generated **unsigned UBL XML before RUKN signs it**. It does not modify RUKN source code and it does not change submitted invoice accounting values or GL entries.

## Covered arithmetic & tax category validations

- `BR-KSA-51` — line amount with VAT = line net + line VAT
- `BR-KSA-EN16931-07` — net item price = gross item price - price allowance
- `BR-CO-10` — invoice line extension total = sum of lines
- `BR-CO-11` — allowance total = sum of document allowances
- `BR-CO-14` — invoice VAT = sum of VAT category VAT amounts
- `BR-CO-15` — tax inclusive total = tax exclusive total + VAT
- `BR-CO-16` — payable = tax inclusive - prepaid + payable rounding
- `BR-S-05` — item VAT category `S` with `0%` when line VAT is `0.00`
- `BR-S-06` — document allowance VAT category `S` with `0%`
- `BR-KSA-84` — Standard VAT category `S` rate restricted to `5%` or `15%`
- `BR-E-05` / `BR-E-06` / `BR-E-09` — Exempt VAT category `E` mismatched with active `5%`/`15%` VAT amounts and rates

## How it works

`zatca_fix.runtime.apply_patches` wraps RUKN's `generate_xml_file()` at runtime. The wrapper receives the unsigned XML, normalizes only derived arithmetic fields, and returns it to RUKN. RUKN then signs and sends the corrected XML normally.

The patch is installed for both:

- web requests (`before_request`)
- background jobs (`before_job`)

This also covers RUKN's built-in **Fix Rejection** flow.

## Rejected historical invoices

Open the submitted Sales Invoice and use:

**ZATCA Fix → إصلاح وإعادة إرسال المرفوض**

The button calls RUKN's official `Fix Rejection` backend. RUKN creates a new `Sales Invoice Additional Fields` attempt and ZATCA Fix normalizes the newly generated XML before signing.

The button only works when the latest RUKN integration status is `Rejected`.

## Upgrade commands

After replacing/updating the app code:

```bash
bench --site YOUR-SITE migrate
bench build --app zatca_fix
bench clear-cache
bench restart
```

## Safety

- No direct SQL updates to submitted Sales Invoices.
- No change to `total_taxes_and_charges`, `grand_total`, item tax amounts, or GL Entries.
- RUKN remains untouched and can continue to be updated from its own Git repository.
