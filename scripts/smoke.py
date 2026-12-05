"""Send the two sample emails through the web app and check the results."""
import argparse
from html.parser import HTMLParser
from http.cookiejar import CookieJar
import json
from pathlib import Path
import uuid
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


class FormToken(HTMLParser):
    value = ""

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "input" and attrs.get("name") == "csrf":
            self.value = attrs.get("value", "")


def request(opener, url, expected=200, **kwargs):
    try:
        response = opener.open(Request(url, **kwargs), timeout=15)
    except HTTPError as exc:
        response = exc
    with response:
        if response.status != expected:
            raise RuntimeError(f"Expected HTTP {expected}, received {response.status} for {url}")
        return response.url, response.read()


def run(base, instances):
    browser = build_opener(HTTPCookieProcessor(CookieJar()))
    request(browser, base + "/readyz")
    health = set()

    for _ in range(20 if instances == 2 else 1):
        _, content = request(browser, base + "/healthz")
        health.add(json.loads(content)["instance"])
        if len(health) >= instances:
            break
    if len(health) < instances:
        raise RuntimeError(f"Expected {instances} distinct application instances; saw {sorted(health)}")
    print("Health check:", ", ".join(sorted(health)))

    for filename, verdict in [("benign.txt", b"Low risk"), ("suspicious.txt", b"Likely phishing")]:
        _, home = request(browser, base + "/")
        parser = FormToken()
        parser.feed(home.decode())
        if not parser.value:
            raise RuntimeError("The scan form is missing its upload token.")
        boundary = uuid.uuid4().hex
        prefix = (f'--{boundary}\r\nContent-Disposition: form-data; name="csrf"\r\n\r\n'
                  f'{parser.value}\r\n--{boundary}\r\nContent-Disposition: form-data; name="email"; '
                  f'filename="{filename}"\r\nContent-Type: text/plain\r\n\r\n').encode()
        payload = prefix + (SAMPLES / filename).read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        scan_url, result = request(browser, base + "/scan", data=payload, headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        })
        if verdict not in result:
            raise RuntimeError(f"Unexpected detector result for {filename}")
        print(f"{filename}: {verdict.decode()}")
    _, history = request(browser, base + "/")
    if b"Low risk" not in history or b"Likely phishing" not in history:
        raise RuntimeError("Both scans should show up in history.")
    request(build_opener(), scan_url, expected=404)
    print("Both results stayed in history. A fresh session got the expected 404.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
    parser.add_argument("--instances", choices=[1, 2], type=int, default=1)
    args = parser.parse_args()
    run(args.base_url.rstrip("/"), args.instances)
