#!/usr/bin/env python3
"""Remove personal data from a CSV export before analysis.

Usage:
    python3 anonymize.py input.csv output.csv [--keep COLUMN ...]

Drops columns whose header looks personal (name, email, phone, address, IBAN,
birth date, in English and Dutch) and masks email addresses, phone numbers and IBANs
found in any remaining cell. Prints a short report. Standard library only.
"""
import argparse
import csv
import io
import re
import sys

PERSONAL_HEADER = re.compile(
    r"(^|[\s_\-])(first ?name|last ?name|full ?name|name|naam|voornaam|achternaam|"
    r"contact|e-?mail|mail|phone|telefoon|tel|mobile|mobiel|gsm|address|adres|street|straat|"
    r"postcode|zip|iban|bank|bsn|ssn|birth|geboorte|dob|klant|klantnaam|customer|client|cliënt|patient|patiënt|relatie|lid|member|deelnemer|participant|medewerker|employee|werknemer)([\s_\-]|$)",
    re.IGNORECASE,
)
# Parts of compound headers that always point at a person ("Contactpersoon", "E-mailadres", "customerPhone")
PERSONAL_PART = re.compile(
    r"contactp|persoon|person(?!al ?computer)|e-?mail|telefoon|phone|geboorte|birth|voornaam|achternaam|tussenvoegsel|roepnaam|"
    r"firstname|lastname|surname|fullname|klantnaam|huisn|housen|woonplaats|postcode|postal|zipcode|adres|address|"
    r"rekeningn|accountn|iban|burgerservice|paspoort|passport|rijbewijs|kenteken|polisn|handtekening|signature",
    re.IGNORECASE,
)
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,3})?\b")
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<!\d)(\+?\d[\d\s\-().]{7,}\d)(?!\d)")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}([ T]\d{2}:\d{2}(:\d{2})?)?")


def is_personal(header):
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", header or "")  # customerName -> customer Name
    return bool(PERSONAL_HEADER.search(text) or PERSONAL_PART.search(header or ""))


def read_text(path):
    """Excel often saves CSV files in the Windows encoding instead of UTF-8."""
    with open(path, "rb") as fh:
        raw = fh.read()
    for encoding in ("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def mask_phone(match):
    text = match.group(0)
    if DATE.fullmatch(text.strip()) or sum(c.isdigit() for c in text) < 9:
        return text
    return "[phone]"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--keep", nargs="*", default=[],
                        help="column names to keep even if they look personal")
    args = parser.parse_args()

    with io.StringIO(read_text(args.input), newline="") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(fh, dialect=dialect)
        headers = reader.fieldnames or []
        keep_set = {k.lower() for k in args.keep}
        dropped = [h for h in headers if is_personal(h) and h.lower() not in keep_set]
        kept = [h for h in headers if h not in dropped]

        masked = 0
        rows = []
        for row in reader:
            out = {}
            for h in kept:
                value = row.get(h) or ""
                new = IBAN.sub("[iban]", EMAIL.sub("[email]", value))
                dates = []
                new = DATE.sub(lambda m: dates.append(m.group(0)) or f"\x00{len(dates) - 1}\x00", new)
                new = PHONE.sub(mask_phone, new)
                new = re.sub("\x00(\\d+)\x00", lambda m: dates[int(m.group(1))], new)
                if new != value:
                    masked += 1
                out[h] = new
            rows.append(out)

    with open(args.output, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=kept, dialect=dialect)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Rows: {len(rows)}")
    print(f"Dropped columns: {', '.join(dropped) if dropped else 'none'}")
    print(f"Cells with masked email, phone or IBAN: {masked}")
    print("Check the output before sharing: free-text fields can still contain names.", file=sys.stderr)


if __name__ == "__main__":
    main()
