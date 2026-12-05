from pathlib import Path
import unittest

from app.detector import MAX_EMAIL_BYTES, scan

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


class DetectorTests(unittest.TestCase):
    def test_benign_fixture(self):
        result = scan((SAMPLES / "benign.txt").read_bytes())
        self.assertEqual((result.score, result.verdict), (0, "Low risk"))

    def test_suspicious_fixture(self):
        result = scan((SAMPLES / "suspicious.txt").read_bytes())
        self.assertEqual((result.score, result.verdict, result.attachment_count), (100, "Likely phishing", 1))
        self.assertTrue({"ip_link", "lookalike_sender", "link_mismatch", "credentials",
                         "double_extension", "reply_mismatch"} <= {item["code"] for item in result.indicators})

    def test_plain_body_and_duplicate_codes(self):
        result = scan(b"Act now! Act now! https://one.xyz/ https://two.xyz/")
        self.assertEqual(result.score, 30)
        self.assertEqual(result.verdict, "Review recommended")
        self.assertEqual([item["code"] for item in result.indicators], ["uncommon_tld", "urgency"])

    def test_domain_suffix_and_trusted_subdomain(self):
        result = scan(b"From: Staff <person@mail.paypal.com>\n\n"
                      b"https://mail.paypal.com/ https://paypal.com.example.test/")
        self.assertEqual([item["code"] for item in result.indicators], ["lookalike_link"])

    def test_mime_text_decoding_and_executable_magic(self):
        raw = (b'MIME-Version: 1.0\nContent-Type: multipart/mixed; boundary="test"\n\n'
               b'--test\nContent-Type: text/plain\nContent-Transfer-Encoding: base64\n\n'
               b'QWN0IG5vdyE=\n--test\nContent-Type: application/octet-stream; name="readme.txt"\n'
               b'Content-Transfer-Encoding: base64\n\nTVoAbWV0YQ==\n--test--\n')
        result = scan(raw)
        self.assertEqual((result.score, result.attachment_count), (55, 1))
        self.assertEqual([item["code"] for item in result.indicators], ["urgency", "active_attachment"])

    def test_ipv6_idn_reply_and_no_body(self):
        raw = ("From: Example <a@bücher.example>\nReply-To: Person <b@example.test>\n\n"
               "https://[2001:db8::1]/ https://bücher.example/").encode()
        self.assertEqual(scan(raw).score, 90)
        self.assertEqual(scan(b"Subject: A routine note\n\n").score, 0)

    def test_rejects_invalid_sizes_and_binary(self):
        for raw in (b"", b"  \n", b"a\0b", b"x" * (MAX_EMAIL_BYTES + 1)):
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                scan(raw)
