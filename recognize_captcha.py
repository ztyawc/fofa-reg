import argparse
from pathlib import Path

from captcha_ocr import recognize_captcha


def expand_inputs(inputs: list[str]) -> list[Path]:
    paths: list[Path] = []
    for value in inputs:
        path = Path(value)
        if path.is_dir():
            paths.extend(sorted(p for p in path.iterdir() if p.is_file()))
        elif any(char in value for char in '*?[]'):
            paths.extend(sorted(Path().glob(value)))
        else:
            paths.append(path)
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Recognize captcha images with ddddocr.'
    )
    parser.add_argument(
        'inputs',
        nargs='*',
        default=['captchas'],
        help='Image files, glob patterns, or directories. Default: captchas',
    )
    parser.add_argument(
        '--details',
        action='store_true',
        help='Show the top candidate list for each image.',
    )
    args = parser.parse_args()

    images = expand_inputs(args.inputs)
    if not images:
        raise SystemExit('No images found.')

    for image_path in images:
        if not image_path.exists() or not image_path.is_file():
            print(f'{image_path}: skipped (not a file)')
            continue
        result = recognize_captcha(image_path)
        print(f'{image_path.resolve()}: {result.text}')
        if args.details:
            top_candidates = ', '.join(
                f'{candidate.text}({candidate.score:.1f}/{candidate.hits})'
                for candidate in result.candidates[:5]
            )
            print(f'  candidates: {top_candidates}')


if __name__ == '__main__':
    main()
