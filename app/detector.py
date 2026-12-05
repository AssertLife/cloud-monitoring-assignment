"""Check a .txt or .eml file for signs of phishing. The scan runs offline."""
import argparse
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from html.parser import HTMLParser
import ipaddress
import json
import re
import sys
from urllib.parse import urlsplit

MAX_EMAIL_BYTES = 1024 * 1024
DEFAULT_TRUSTED_DOMAINS = "google.com,microsoft.com,paypal.com,apple.com"
URL = re.compile(r"""https?://[^\s<>"']+""", re.I)
UNCOMMON_TLDS = {"click", "top", "xyz", "zip", "work", "country"}
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co"}
ACTIVE_SUFFIXES = {"exe", "scr", "bat", "cmd", "ps1", "vbs", "js", "hta", "lnk",
                   "msi", "iso", "html", "htm", "docm", "xlsm", "pptm"}
ARCHIVE_SUFFIXES = {"zip", "rar", "7z", "gz"}
RULES = {
    "ip_link": (35, "A link goes straight to a numeric IP address."),
    "uncommon_tld": (15, "A link uses a domain suffix on the watchlist."),
    "short_link": (15, "A link uses a URL shortener."),
    "idn_link": (20, "A link uses an internationalized domain name. Look closely at the spelling."),
    "http_link": (10, "A link uses HTTP without encryption."),
    "link_userinfo": (25, "A link puts user information before the actual host."),
    "link_mismatch": (35, "The link shows one domain and goes to another."),
    "lookalike_link": (25, "A link looks like it belongs to a trusted domain."),
    "lookalike_sender": (40, "The sender's domain looks similar to a trusted one."),
    "idn_sender": (20, "The sender uses an internationalized domain name."),
    "reply_mismatch": (15, "A reply would go to a different domain from the sender's."),
    "embedded_form": (25, "The email includes a form."),
    "urgency": (15, "The message pressures you to act quickly or says your account may be suspended."),
    "credentials": (30, "The message asks for login details or other sensitive information."),
    "payment": (25, "The message asks for a transfer, gift cards, or a change to payment details."),
    "active_attachment": (40, "An attachment has a file type or signature that can indicate runnable code."),
    "archive_attachment": (10, "An attachment looks like a compressed archive."),
    "double_extension": (15, "An attachment ends in two extensions, like .pdf.exe."),
}
WORDING = {
    "urgency": r"\b(urgent|act now|immediately|within 24 hours|account (?:will be |has been )?(?:closed|suspended))\b",
    "credentials": r"\b(?:verify|confirm|enter|provide|reset|update|send)\s+(?:your\s+)?(?:account|password|credentials|pin|security code|one.time code|social security|card details)\b",
    "payment": r"\b(?:wire transfer|gift cards?|updated bank details|new bank account|change of bank details)\b",
}


@dataclass(frozen=True)
class ScanResult:
    score: int
    verdict: str
    indicators: list
    attachment_count: int


def normalize_host(host):
    if not host:
        return ""
    try:
        return host.rstrip(".").lower().encode("idna").decode("ascii")
    except UnicodeError:
        return ""


def address_host(header):
    address = parseaddr(str(header or ""))[1]
    return normalize_host(address.rpartition("@")[2]) if "@" in address else ""


def matches_domain(host, domain):
    return host == domain or host.endswith("." + domain)


def lookalike(host, trusted):
    if not host or any(matches_domain(host, allowed) for allowed in trusted):
        return False
    labels = host.split(".")
    if len(labels) < 2:
        return False
    for domain in trusted:
        brand = domain.split(".")[0]
        if len(brand) < 4:
            continue
        for label in labels[:-1]:
            folded = label.translate(str.maketrans("01357", "oiest"))
            if (label == brand or folded == brand or
                    SequenceMatcher(None, brand, folded, autojunk=False).ratio() >= 0.82):
                return True
    return False


def url_parts(url):
    try:
        return urlsplit(url.rstrip(".,;!)]}"), allow_fragments=True)
    except ValueError:
        return None


class EmailHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls = []
        self.words = []
        self.anchor = None
        self.hidden = 0
        self.has_form = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if self.hidden:
            return
        if tag == "form":
            self.has_form = True
        if tag in {"a", "area", "form"}:
            value = dict(attrs).get("action" if tag == "form" else "href") or ""
            if value.startswith("//"):
                value = "https:" + value
            if tag == "a":
                self.finish_anchor()
                self.anchor = (value, [])
            elif value:
                self.urls.append((value, ""))

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1
        if tag == "a":
            self.finish_anchor()

    def handle_data(self, data):
        if self.hidden:
            return
        self.words.append(data)
        if self.anchor:
            self.anchor[1].append(data)

    def finish_anchor(self):
        if self.anchor:
            value, label = self.anchor
            if value:
                self.urls.append((value, "".join(label).strip()))
            self.anchor = None


def content_text(part):
    payload = part.get_payload(decode=True) or b""
    try:
        return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def link_indicators(value, label, trusted):
    parts = url_parts(value)
    if not parts or parts.scheme not in {"http", "https"}:
        return set()
    host = normalize_host(parts.hostname)
    if not host:
        return set()
    found = set()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if re.fullmatch(r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+)){0,3}", host):
            found.add("ip_link")
    else:
        found.add("ip_link")
    if host.split(".")[-1] in UNCOMMON_TLDS:
        found.add("uncommon_tld")
    if host in SHORTENERS:
        found.add("short_link")
    if any(label.startswith("xn--") for label in host.split(".")):
        found.add("idn_link")
    if parts.scheme == "http":
        found.add("http_link")
    if parts.username is not None:
        found.add("link_userinfo")
    if lookalike(host, trusted):
        found.add("lookalike_link")

    label_url = URL.match(label)
    bare_domain = re.fullmatch(r"[\w.-]+\.[a-z]{2,}(?:/[^\s]*)?", label, re.I)
    displayed = url_parts(label_url.group() if label_url else "https://" + label) if (label_url or bare_domain) else None
    expected = normalize_host(displayed.hostname) if displayed else ""
    if expected and host.removeprefix("www.") != expected.removeprefix("www."):
        found.add("link_mismatch")
    return found


def attachment_indicators(part):
    filename = (part.get_filename() or "").lower().rstrip(" .")
    suffixes = filename.split(".")
    suffix = suffixes[-1] if len(suffixes) > 1 else ""
    payload = part.get_payload(decode=True) or b""
    found = set()
    if suffix in ACTIVE_SUFFIXES or payload.startswith((b"MZ", b"\x7fELF")):
        found.add("active_attachment")
    if (suffix in ARCHIVE_SUFFIXES or
            (payload.startswith((b"PK\x03\x04", b"Rar!", b"7z\xbc\xaf", b"\x1f\x8b")) and
             suffix not in {"docx", "xlsx", "pptx", "docm", "xlsm", "pptm"})):
        found.add("archive_attachment")
    if (suffix in ACTIVE_SUFFIXES and len(suffixes) > 2 and
            suffixes[-2] in {"pdf", "doc", "docx", "xls", "xlsx", "png", "jpg", "txt"}):
        found.add("double_extension")
    return found


def message_parts(part):
    # Count an attached email as one file. Its contents belong to that attachment.
    if part.get_filename() or part.get_content_disposition() == "attachment":
        yield part, True
    elif part.is_multipart():
        for nested in part.iter_parts():
            yield from message_parts(nested)
    else:
        yield part, False


def scan(raw, trusted_domains=DEFAULT_TRUSTED_DOMAINS):
    if not raw.strip() or len(raw) > MAX_EMAIL_BYTES or b"\0" in raw:
        raise ValueError("Choose a non-empty text or .eml file up to 1 MiB.")
    trusted = tuple(filter(None, (normalize_host(item.strip()) for item in trusted_domains.split(","))))
    try:
        message = BytesParser(policy=policy.default).parsebytes(raw)
        sender = address_host(message.get("From"))
        reply = address_host(message.get("Reply-To"))
        text = [str(message.get("Subject", ""))]
        urls = []
        found = set()
        count = 0
        if lookalike(sender, trusted):
            found.add("lookalike_sender")
        if any(label.startswith("xn--") for label in sender.split(".")):
            found.add("idn_sender")
        if sender and reply and sender != reply:
            found.add("reply_mismatch")

        for part, is_attachment in message_parts(message):
            if is_attachment:
                count += 1
                found.update(attachment_indicators(part))
            elif part.get_content_type() == "text/html":
                html = EmailHTML()
                html.feed(content_text(part))
                html.close()
                html.finish_anchor()
                text.append(" ".join(html.words))
                urls.extend(html.urls)
                if html.has_form:
                    found.add("embedded_form")
            elif part.get_content_type() == "text/plain":
                text.append(content_text(part))
    except (RecursionError, ValueError, AssertionError, IndexError) as exc:
        raise ValueError("Couldn't read this email. Try exporting it again as a .txt or .eml file.") from exc

    body = "\n".join(text)
    urls.extend((match.group(), "") for match in URL.finditer(body))
    for value, label in set(urls):
        found.update(link_indicators(value, label, trusted))
    for name, expression in WORDING.items():
        if re.search(expression, body, re.I):
            found.add(name)

    indicators = [{"code": name, "points": points, "description": description}
                  for name, (points, description) in RULES.items() if name in found]
    score = min(100, sum(indicator["points"] for indicator in indicators))
    verdict = "Likely phishing" if score >= 55 else "Review recommended" if score >= 25 else "Low risk"
    return ScanResult(score, verdict, indicators, count)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", help="Path to a .txt or .eml file")
    parser.add_argument("--trusted-domains", default=DEFAULT_TRUSTED_DOMAINS)
    parser.add_argument("--json", action="store_true", help="Print the result as JSON")
    args = parser.parse_args()
    try:
        with open(args.file, "rb") as stream:
            result = scan(stream.read(MAX_EMAIL_BYTES + 1), args.trusted_domains)
    except (OSError, ValueError) as exc:
        print(f"Couldn't scan the file. {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(asdict(result), indent=2))
    else:
        print(f"{result.verdict} ({result.score}/100) | Attachments: {result.attachment_count}")
        for indicator in result.indicators:
            print(f"+{indicator['points']:2}  {indicator['description']}")
        if not result.indicators:
            print("No warning signs found by this scan.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
