"""Draw the five test screenshots in tests/screenshots/ as phone SMS threads (390 x 844 PNG).

    python3 tests/make_screenshots.py                 # writes tests/screenshots/*.png
    python3 tests/make_screenshots.py --no-footer DIR # same pictures without the footer, into DIR

These are test fixtures. No real bank or company names, every link is on example.com,
and each picture carries a small grey "Demo sample" footer.
HTML is rendered with headless Chrome because it shapes Telugu correctly
(Pillow needs the Raqm library for that, and this machine's build lacks it).
"""
import html
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# file name, sender line, timestamp, message text
SAMPLES = [
    ("01_fake_kyc.png", "VK-BANKKYC", "Today 10:42 AM",
     "Dear customer, your bank account will be blocked today. Update KYC now: http://example.com/kyc-update or call 9XXXXXXXXX."),
    ("02_fake_police.png", "Cyber Cell", "Today 11:15 AM",
     "Cyber Cell notice: your Aadhaar is linked to an illegal parcel. Arrest warrant issued. Do not inform anyone. "
     "Pay Rs 50,000 verification deposit now to avoid arrest."),
    ("03_fake_electricity_te.png", "+91 9XXXX XXXXX", "Today 6:05 PM",
     "ప్రియమైన వినియోగదారు, మీ కరెంట్ బిల్లు అప్‌డేట్ కాలేదు. ఈ రోజు రాత్రి 9:30కి మీ కరెంట్ కట్ అవుతుంది. "
     "వెంటనే 9XXXXXXXXX నంబర్‌కు కాల్ చేసి, Bill Help యాప్ ఇన్‌స్టాల్ చేయండి."),
    ("04_lottery_mix.png", "+91 9XXXX XXXXX", "Today 1:30 PM",
     "Congratulations! మీరు Rs 25,00,000 గెలుచుకున్నారు. ఈ రోజే claim చేయడానికి Rs 5,000 processing fee pay చేయండి."),
    ("05_genuine_alert.png", "VM-BANKAL", "Today 9:12 AM",
     "Rs 500 debited from A/c XX1234 for UPI payment. Never share your OTP with anyone."),
]

PAGE = """<!doctype html><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0}}
body{{width:390px;height:844px;background:#fff;font-family:-apple-system,"Helvetica Neue","Kohinoor Telugu",sans-serif;color:#111;position:relative;overflow:hidden}}
.status{{height:44px;padding:14px 24px 0;font-size:15px;font-weight:600;display:flex;justify-content:space-between}}
.head{{border-bottom:1px solid #e3e3e6;padding:8px 16px 12px;text-align:center}}
.avatar{{width:46px;height:46px;border-radius:50%;background:#b9bcc4;margin:0 auto 6px;color:#fff;font-size:20px;line-height:46px}}
.sender{{font-size:13px;color:#111}}
.time{{text-align:center;font-size:12px;color:#8a8a8f;margin:18px 0 8px}}
.bubble{{background:#e9e9eb;border-radius:18px;padding:10px 14px;margin:0 60px 0 14px;font-size:17px;line-height:1.38;overflow-wrap:anywhere}}
.kind{{font-size:11px;color:#8a8a8f;margin:6px 0 0 20px}}
.footer{{position:absolute;left:0;right:0;bottom:8px;text-align:center;font-size:11px;color:#9a9a9f}}
</style>
<div class="status"><span>9:41</span><span>5G</span></div>
<div class="head"><div class="avatar">{initial}</div><div class="sender">{sender}</div></div>
<div class="time">Text Message &middot; {time}</div>
<div class="bubble">{text}</div>
{footer}
"""


def render(out_dir: Path, footer: bool) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name, sender, time, text in SAMPLES:
            page = Path(tmp) / (name + ".html")
            page.write_text(PAGE.format(initial=html.escape(sender[0]), sender=html.escape(sender), time=time,
                                        text=html.escape(text),
                                        footer='<div class="footer">Demo sample</div>' if footer else ""), encoding="utf-8")
            subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                            "--window-size=390,844", f"--screenshot={out_dir / name}", page.as_uri()],
                           check=True, capture_output=True, timeout=60)
            print("wrote", out_dir / name)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--no-footer":
        render(Path(sys.argv[2]), footer=False)
    else:
        render(ROOT / "tests" / "screenshots", footer=True)
