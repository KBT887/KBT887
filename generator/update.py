import argparse

import data
import social


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh Kelvin's animated GitHub profile card and README.")
    parser.add_argument("--skip-fetch", action="store_true", help="Rebuild from existing generator/snapshot.json")
    parser.add_argument("--build-only", action="store_true", help="Skip Playwright still render and visual checks")
    parser.add_argument("--check-mode", default="local", choices=("local", "ci", "feature", "staging", "main"))
    args = parser.parse_args()

    if not args.skip_fetch:
        data.main()
    social.build_all()

    if not args.build_only:
        import check
        import render

        render.render_still()
        check.verify(args.check_mode)


if __name__ == "__main__":
    main()
