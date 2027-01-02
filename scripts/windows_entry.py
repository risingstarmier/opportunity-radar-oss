import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    import os
    from pathlib import Path

    if Path(sys.executable).stem.lower() == "radarservice":
        os.environ["OR_NATIVE_HOST"] = "1"
        if sys.argv[1:] == ["--sidecar"]:
            from opportunity_radar.native_host import main as sidecar

            raise SystemExit(sidecar())
        if sys.argv[1:] not in (["--setup-backup"], ["--uninstall-personal-data"]):
            raise SystemExit(2)
    if len(sys.argv) == 2 and sys.argv[1] in ("--setup-backup", "--uninstall-personal-data"):
        from opportunity_radar.maintenance import main as maintain

        raise SystemExit(maintain(sys.argv[1]))

    from opportunity_radar.desktop import main

    main()
