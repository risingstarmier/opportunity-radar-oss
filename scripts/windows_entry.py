import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) == 2 and sys.argv[1] in ("--setup-backup", "--uninstall-personal-data"):
        from opportunity_radar.maintenance import main as maintain

        raise SystemExit(maintain(sys.argv[1]))

    from opportunity_radar.desktop import main

    main()
