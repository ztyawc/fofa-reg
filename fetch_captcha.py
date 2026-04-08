import argparse
import json
import time
from pathlib import Path

from PIL import Image, ImageTk
import requests

from captcha_ocr import RecognitionResult, normalize_text, recognize_captcha


URL = 'https://i.nosec.org/rucaptcha/'
REFERER = 'https://i.nosec.org/register?service=https://fofa.info/f_login'
SESSION_COOKIE = (
    'bVkrdjlHQTFDaUpFSmFrbWo4enRidHBBNHE2dG1vcnh1V3lHdEcwdnM1aTNMUyt2THFFNFhITkdF'
    'OElkN1p2Z0lDL09SRDd3eDViOTJmRkF0TlpxSkg5cGJQS1hXTzJ0ZzJoT1hzdVFVcmEvOHd5Y2Ev'
    'bG9iMm5lNnNkYWdRSXQxQzBQSjY5SkNUbWRvbVlja1JjN0srazVWVFpHZjZxbHdJTTJZc0JKRHhH'
    'RWh4cWZKc3RiK0M1eWp2K2xRZW9tT3VlNFRmeDZ4OVQ2Z2IyZ2N2M0xzV0pMRU1ONjJkajBBdytB'
    'NHFiZjRvMD0tLXFEVlpBS241N2E1cGJRUG5TZUJ6N0E9PQ%3D%3D--5e156e148568b7ef11778650'
    'ff07d10be202aa51'
)


def build_headers() -> dict[str, str]:
    return {
        'Accept': 'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Referer': REFERER,
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36',
    }


def content_type_to_suffix(content_type: str) -> str:
    value = content_type.lower()
    if 'jpeg' in value or 'jpg' in value:
        return '.jpg'
    if 'gif' in value:
        return '.gif'
    if 'svg' in value:
        return '.svg'
    if 'webp' in value:
        return '.webp'
    if 'avif' in value:
        return '.avif'
    return '.png'


def fetch_captcha(output_dir: Path) -> Path:
    timestamp = str(int(time.time() * 1000))
    session = requests.Session()
    session.trust_env = False
    session.cookies.set('_nosec_cas_session', SESSION_COOKIE)

    response = session.get(
        URL,
        params={'t': timestamp},
        headers=build_headers(),
        timeout=30,
    )
    response.raise_for_status()

    content_type = response.headers.get('Content-Type', '')
    suffix = content_type_to_suffix(content_type)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f'captcha_{timestamp}{suffix}'
    output_path.write_bytes(response.content)

    print(f'status: {response.status_code}')
    print(f't: {timestamp}')
    print(f'content-type: {content_type}')
    print(f'saved: {output_path.resolve()}')
    return output_path


def format_candidates(result: RecognitionResult) -> str:
    if not result.candidates:
        return '(no candidates)'
    return ', '.join(
        f'{candidate.text}({candidate.score:.1f}/{candidate.hits})'
        for candidate in result.candidates[:5]
    )


def save_review(
    image_path: Path,
    result: RecognitionResult,
    review_status: str,
    actual_text: str,
) -> Path:
    review_path = image_path.parent / 'review_log.jsonl'
    record = {
        'time': time.strftime('%Y-%m-%d %H:%M:%S'),
        'image': str(image_path.resolve()),
        'predicted': result.text,
        'actual': actual_text,
        'status': review_status,
        'candidates': [
            {
                'text': candidate.text,
                'score': round(candidate.score, 3),
                'hits': candidate.hits,
            }
            for candidate in result.candidates[:5]
        ],
    }
    with review_path.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + '\n')
    return review_path


def review_in_console(result: RecognitionResult, image_path: Path) -> tuple[str, str]:
    print(f'image: {image_path.resolve()}')
    print(f'ocr: {result.text}')
    print(f'candidates: {format_candidates(result)}')
    print('回车表示识别正确；输入正确验证码表示纠正；输入 skip 跳过。')
    answer = input('verify> ').strip()
    if not answer:
        return 'confirmed', result.text
    if answer.lower() == 'skip':
        return 'skipped', ''
    actual_text = normalize_text(answer)
    if not actual_text:
        return 'skipped', ''
    if actual_text == result.text:
        return 'confirmed', actual_text
    return 'corrected', actual_text


def review_with_window(result: RecognitionResult, image_path: Path) -> tuple[str, str]:
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception:
        return review_in_console(result, image_path)

    state = {'status': 'skipped', 'text': ''}
    root = tk.Tk()
    root.title('Captcha Review')
    root.resizable(False, False)

    image = Image.open(image_path)
    scale = 2 if image.width < 260 else 1
    display_image = image.resize(
        (image.width * scale, image.height * scale),
        Image.Resampling.NEAREST,
    )
    photo = ImageTk.PhotoImage(display_image)

    frame = ttk.Frame(root, padding=12)
    frame.grid()

    ttk.Label(frame, text='请核对验证码').grid(row=0, column=0, sticky='w')
    ttk.Label(frame, image=photo).grid(row=1, column=0, pady=(8, 12))
    ttk.Label(frame, text=f'识别结果: {result.text}').grid(row=2, column=0, sticky='w')
    ttk.Label(frame, text=f'候选结果: {format_candidates(result)}').grid(
        row=3, column=0, sticky='w', pady=(4, 8)
    )
    ttk.Label(frame, text='正确就直接确认；如果不对，请输入正确验证码。').grid(
        row=4, column=0, sticky='w'
    )

    value = tk.StringVar(value=result.text)
    entry = ttk.Entry(frame, textvariable=value, width=24)
    entry.grid(row=5, column=0, sticky='we', pady=(8, 10))
    entry.focus_set()
    entry.selection_range(0, tk.END)

    buttons = ttk.Frame(frame)
    buttons.grid(row=6, column=0, sticky='e')

    def confirm() -> None:
        text = normalize_text(value.get()) or result.text
        state['status'] = 'confirmed' if text == result.text else 'corrected'
        state['text'] = text
        root.destroy()

    def skip() -> None:
        state['status'] = 'skipped'
        state['text'] = ''
        root.destroy()

    ttk.Button(buttons, text='确认', command=confirm).grid(row=0, column=0, padx=(0, 8))
    ttk.Button(buttons, text='跳过', command=skip).grid(row=0, column=1)

    root.bind('<Return>', lambda _event: confirm())
    root.protocol('WM_DELETE_WINDOW', skip)
    root.mainloop()
    return state['status'], state['text']


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Fetch, recognize, and review captcha images.'
    )
    parser.add_argument(
        '-o',
        '--output-dir',
        default='captchas',
        help='Directory to save captcha images. Default: captchas',
    )
    parser.add_argument(
        '--fetch-only',
        action='store_true',
        help='Only fetch and save the captcha image.',
    )
    parser.add_argument(
        '--no-review',
        action='store_true',
        help='Do not open the review window; just print OCR results.',
    )
    parser.add_argument(
        '--details',
        action='store_true',
        help='Print the top OCR candidates.',
    )
    args = parser.parse_args()
    output_path = fetch_captcha(Path(args.output_dir))

    if args.fetch_only:
        return

    result = recognize_captcha(output_path)
    print(f'ocr: {result.text}')
    if args.details:
        print(f'candidates: {format_candidates(result)}')

    if args.no_review:
        return

    status, actual_text = review_with_window(result, output_path)
    review_path = save_review(output_path, result, status, actual_text)
    print(f'review-status: {status}')
    if actual_text:
        print(f'actual: {actual_text}')
    print(f'review-log: {review_path.resolve()}')


if __name__ == '__main__':
    main()
