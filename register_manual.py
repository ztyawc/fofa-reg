import csv
import re
import secrets
import string
import time
from pathlib import Path

import requests

from captcha_ocr import RecognitionResult, recognize_captcha


REGISTER_URL = "https://i.nosec.org/nosecusers"
CAPTCHA_URL = "https://i.nosec.org/rucaptcha/"
REGISTER_PAGE_URL = "https://i.nosec.org/register?service=https://fofa.info/f_login"
LOGIN_URL = "https://i.nosec.org/login?service=https://fofa.info/f_login"
SESSION_COOKIE = (
    "T2dXTU5mWUZkQXlZL25POE5QRW9WdDJtTjFCZHdxVjNhT3orNkozWSt2YVptMmg4MGh1KzJ4c2lo"
    "ejRQdkxDdUt4Qm9iUThQeEdCWDFLUGlCRy9abWdkZ3NhUm9yVHg4UUJRZVRqVC83YlE4WUdUQS9a"
    "OGZSN0ZoRkhEWDFrRHd4OCtuU3RoVmVQaWZmODVQOHBQbk9TUzBXOTJidTQzZ1pyUVhnVlBtS1lu"
    "TjdZUWRqTHFxTTloV1JKRm9INlBvTStNaUNaWE1OQW0vSXpxU1pCTFFOQXJOaVJFR0FqOGY5V1dk"
    "SU14ZVh1ND0tLXpCNSs4RDVBcnUyenRYWExMRDNPdlE9PQ%3D%3D--44defd652c8d4de87ba7b15"
    "f3c82bd2e64b5f022"
)
AUTHENTICITY_TOKEN = (
    "HEWl9r63G2gbMLwvQi5K6Ihn1RPiMnDcbOdQaSCXaAdQjWBwKTMr+ajMcdh4LY7JIYhippeyYI/"
    "OWcHgxQF9SQ=="
)
SERVICE = "https://fofa.info/f_login"
LANGUAGE = "zh-CN"
CAPTCHA_DIR = Path("captchas")
RESPONSE_DUMP = Path("last_register_response.html")
ACCOUNT_LOG = Path("registered_accounts.txt")
RETRY_DELAY_SECONDS = 1.0
FIXED_PASSWORD = "Zz1773553."
USERNAME_SUFFIX_LENGTH = 4


def content_type_to_suffix(content_type: str) -> str:
    value = content_type.lower()
    if "jpeg" in value or "jpg" in value:
        return ".jpg"
    if "gif" in value:
        return ".gif"
    if "svg" in value:
        return ".svg"
    if "webp" in value:
        return ".webp"
    if "avif" in value:
        return ".avif"
    return ".png"


def build_headers() -> dict[str, str]:
    return {
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,"
            "image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Cache-Control": "max-age=0",
        "Connection": "keep-alive",
        "Content-Type": "application/x-www-form-urlencoded",
        "Origin": "https://i.nosec.org",
        "Referer": REGISTER_PAGE_URL,
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-User": "?1",
        "Upgrade-Insecure-Requests": "1",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
        ),
        "sec-ch-ua": '"Chromium";v="146", "Not-A.Brand";v="24", "Google Chrome";v="146"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
    }


def build_captcha_headers() -> dict[str, str]:
    return {
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": REGISTER_PAGE_URL,
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
        ),
    }


def build_payload(email: str, username: str, password: str, captcha: str) -> dict[str, str]:
    return {
        "utf8": "\u2713",
        "authenticity_token": AUTHENTICITY_TOKEN,
        "service": SERVICE,
        "lname": LANGUAGE,
        "nosecuser[email]": email,
        "nosecuser[password]": password,
        "nosecuser[password_confirmation]": password,
        "nosecuser[username]": username,
        "_rucaptcha": captcha,
        "agree": "1",
        "commit": "\u6ce8\u518c",
    }


def read_required_input(prompt: str) -> str:
    value = input(prompt).strip()
    if not value:
        raise SystemExit(f"{prompt.rstrip(': ')} is required.")
    return value


def ask_yes_no(prompt: str) -> bool:
    while True:
        answer = input(prompt).strip().lower()
        if answer in {"y", "yes", "1"}:
            return True
        if answer in {"n", "no", "0", ""}:
            return False
        print("Please answer y or n.")


def sanitize_username_base(email: str, max_length: int = 10) -> str:
    local_part = email.split("@", 1)[0].lower()
    base = re.sub(r"[^a-z0-9]", "", local_part)
    if not base:
        base = "user"
    if not base[0].isalpha():
        base = f"u{base}"
    return base[:max_length]


def random_letters(length: int = USERNAME_SUFFIX_LENGTH) -> str:
    alphabet = string.ascii_lowercase
    return "".join(secrets.choice(alphabet) for _ in range(length))


def generate_username(email: str) -> str:
    return f"{sanitize_username_base(email)}{random_letters()}"


def generate_password() -> str:
    return FIXED_PASSWORD


def fetch_captcha(session: requests.Session, output_dir: Path) -> Path:
    timestamp = str(int(time.time() * 1000))
    response = session.get(
        CAPTCHA_URL,
        params={"t": timestamp},
        headers=build_captcha_headers(),
        timeout=30,
    )
    response.raise_for_status()

    output_dir.mkdir(parents=True, exist_ok=True)
    suffix = content_type_to_suffix(response.headers.get("Content-Type", ""))
    output_path = output_dir / f"captcha_{timestamp}{suffix}"
    output_path.write_bytes(response.content)
    return output_path


def format_candidates(result: RecognitionResult) -> str:
    if not result.candidates:
        return "(no candidates)"
    return ", ".join(
        f"{candidate.text}({candidate.score:.1f}/{candidate.hits})"
        for candidate in result.candidates[:5]
    )


def is_plausible_captcha(text: str) -> bool:
    return text.isalnum() and 4 <= len(text) <= 6


def detect_captcha(captcha_path: Path) -> tuple[str, RecognitionResult]:
    result = recognize_captcha(captcha_path)
    text = result.text.strip()
    return text, result


def response_chain(response: requests.Response) -> list[str]:
    chain = [item.url for item in response.history]
    chain.append(response.url)
    return chain


def has_success_redirect(response: requests.Response) -> bool:
    urls = [item.lower() for item in response_chain(response)]
    return any(
        url.startswith(LOGIN_URL.lower()) or "fofa.info/f_login" in url or "ticket=" in url
        for url in urls
    )


def is_login_page(response: requests.Response) -> bool:
    final_url = response.url.lower()
    if final_url.startswith(LOGIN_URL.lower()):
        return True

    body_lower = response.text.lower()
    login_markers = (
        'action="/login"',
        'id="new_session"',
        'name="lt"',
        'name="execution"',
        'name="_eventid"',
    )
    return sum(marker in body_lower for marker in login_markers) >= 2


def is_registration_page(response: requests.Response) -> bool:
    final_url = response.url.lower()
    body_lower = response.text.lower()
    if final_url.startswith(REGISTER_URL.lower()) or final_url.startswith(REGISTER_PAGE_URL.lower()):
        return True
    registration_markers = (
        'action="/nosecusers"',
        'id="new_nosecuser"',
        'name="_rucaptcha"',
        'class="rucaptcha-image"',
    )
    return sum(marker in body_lower for marker in registration_markers) >= 2


def is_registration_success(response: requests.Response) -> bool:
    body_lower = response.text.lower()

    if has_success_redirect(response):
        return True

    if is_login_page(response):
        return True

    if is_registration_page(response):
        return False

    if any(marker in body_lower for marker in ("captcha", "already", "error", "invalid")):
        return False

    return False


def analyze_failure(response: requests.Response) -> str:
    if has_success_redirect(response) or is_login_page(response):
        return "success_redirect"

    body_lower = response.text.lower()
    body_raw = response.text

    if "captcha" in body_lower or "\u9a8c\u8bc1\u7801" in body_raw:
        return "captcha_error"
    if (
        "username" in body_lower
        and any(marker in body_lower for marker in ("already", "taken", "exists"))
    ) or (
        "\u7528\u6237\u540d" in body_raw
        and any(marker in body_raw for marker in ("\u5df2", "\u5b58\u5728"))
    ):
        return "username_conflict"
    if (
        "email" in body_lower
        and any(marker in body_lower for marker in ("already", "taken", "exists"))
    ) or (
        "\u90ae\u7bb1" in body_raw
        and any(marker in body_raw for marker in ("\u5df2", "\u5b58\u5728"))
    ):
        return "email_conflict"
    if response.status_code >= 500:
        return "server_error"
    return "unknown_error"


def save_account(
    email: str,
    username: str,
    password: str,
    attempts: int,
    final_url: str,
) -> Path:
    is_new_file = not ACCOUNT_LOG.exists() or ACCOUNT_LOG.stat().st_size == 0
    with ACCOUNT_LOG.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if is_new_file:
            writer.writerow(["time", "email", "username", "password", "attempts", "final_url"])
        writer.writerow(
            [
                time.strftime("%Y-%m-%d %H:%M:%S"),
                email,
                username,
                password,
                attempts,
                final_url,
            ]
        )
    return ACCOUNT_LOG.resolve()


def main() -> None:
    session = requests.Session()
    session.trust_env = False
    session.cookies.set("_nosec_cas_session", SESSION_COOKIE)

    email = read_required_input("Email: ")
    attempt = 0

    while True:
        attempt += 1
        username = generate_username(email)
        password = generate_password()

        print(f"\n[attempt {attempt}] start")
        print(f"[attempt {attempt}] email: {email}")
        print(f"[attempt {attempt}] generated_username: {username}")
        print(f"[attempt {attempt}] generated_password: {password}")

        try:
            captcha_path = fetch_captcha(session, CAPTCHA_DIR)
            captcha, result = detect_captcha(captcha_path)
            print(f"[attempt {attempt}] captcha_image: {captcha_path.resolve()}")
            print(f"[attempt {attempt}] captcha_ocr: {captcha or '(empty)'}")
            print(f"[attempt {attempt}] captcha_candidates: {format_candidates(result)}")
        except requests.RequestException as exc:
            print(f"[attempt {attempt}] fetch_captcha_error: {exc}")
            time.sleep(RETRY_DELAY_SECONDS)
            continue

        if not is_plausible_captcha(captcha):
            print(f"[attempt {attempt}] captcha_invalid: retrying_with_new_captcha")
            time.sleep(RETRY_DELAY_SECONDS)
            continue

        try:
            response = session.post(
                REGISTER_URL,
                headers=build_headers(),
                data=build_payload(email, username, password, captcha),
                timeout=30,
                allow_redirects=True,
            )
        except requests.RequestException as exc:
            print(f"[attempt {attempt}] register_request_error: {exc}")
            time.sleep(RETRY_DELAY_SECONDS)
            continue

        RESPONSE_DUMP.write_text(response.text, encoding="utf-8")

        print(f"[attempt {attempt}] status: {response.status_code}")
        print(f"[attempt {attempt}] username: {username}")
        print(f"[attempt {attempt}] captcha_used: {captcha}")
        print(f"[attempt {attempt}] redirect_chain: {' -> '.join(response_chain(response))}")
        print(f"[attempt {attempt}] final_url: {response.url}")
        print(f"[attempt {attempt}] saved_response: {RESPONSE_DUMP.resolve()}")

        guessed_success = is_registration_success(response)
        if guessed_success:
            print(f"[attempt {attempt}] heuristic_result: success")
        else:
            print(f"[attempt {attempt}] heuristic_result: failed")
            print(f"[attempt {attempt}] failure_reason: {analyze_failure(response)}")

        if ask_yes_no("收到邮箱验证了吗？(y/N): "):
            saved_path = save_account(email, username, password, attempt, response.url)
            print(f"[attempt {attempt}] confirmed_success: yes")
            print(f"saved_account: {saved_path}")
            print(f"email: {email}")
            print(f"username: {username}")
            print(f"password: {password}")
            break

        print(f"[attempt {attempt}] confirmed_success: no")
        next_email = input("下一次要使用的邮箱（直接回车继续用当前邮箱）: ").strip()
        if next_email:
            email = next_email

        time.sleep(RETRY_DELAY_SECONDS)


if __name__ == "__main__":
    main()
