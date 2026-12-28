"""Compare a dashboard Server Key locally without sending requests or printing keys."""
from getpass import GetPassWarning, getpass
from pathlib import Path
import sys
import warnings

from dotenv import dotenv_values


def main():
    if not sys.stdin.isatty():
        raise SystemExit("대화형 터미널에서 실행해 주세요.")
    configured = dotenv_values(Path(__file__).resolve().parents[2] / ".env").get("ODSAY_API_KEY")
    if not configured:
        raise SystemExit("루트 .env에서 ODSAY_API_KEY를 확인해 주세요.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            server_key = getpass("ODsay 대시보드의 Server Key를 붙여넣으세요 (입력 숨김): ")
        except (GetPassWarning, EOFError):
            raise SystemExit("입력을 숨길 수 없어 중단합니다.") from None
    if not server_key:
        raise SystemExit("입력이 비어 있어 대조하지 않았습니다.")
    if server_key != configured:
        raise SystemExit("불일치")
    print("일치")


if __name__ == "__main__":
    main()
