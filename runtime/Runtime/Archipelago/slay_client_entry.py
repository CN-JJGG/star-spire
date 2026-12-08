



from __future__ import annotations



import multiprocessing

import os

# Show the native Windows IME candidate window before SDL initializes.
os.environ.setdefault("SDL_IME_SHOW_UI", "1")

import sys

import traceback

from pathlib import Path





def _portable_root() -> Path | None:

    raw = os.environ.get("SLAY_PORTABLE_ROOT", "").strip()

    return Path(raw).resolve() if raw else None





def _write_crash_log(text: str) -> None:

    root = _portable_root()

    if root is None:

        return

    try:

        path = root / "Runtime" / "Logs" / "SlayPythonCrash.log"

        path.parent.mkdir(parents=True, exist_ok=True)

        path.write_text(text, encoding="utf-8", errors="replace")

    except Exception:

        pass





def main() -> None:

    multiprocessing.freeze_support()
    # Save the launcher's incoming PATH before Kivy prepends ANGLE/SDL/GLEW.
    os.environ['SLAY_GAME_BASE_PATH'] = os.environ.get('PATH', '')
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='backslashreplace')

    # Resolve before Utils/world imports can initialize python-sc2's cached Paths.
    from slay_launch_api import select_initial_installation
    selected_root = select_initial_installation(_portable_root())
    if selected_root is not None:
        os.environ["SC2PATH"] = str(selected_root)







    if os.environ.get("SKIP_REQUIREMENTS_UPDATE", "").lower() not in {"1", "true", "yes"}:

        import ModuleUpdate

        ModuleUpdate.update()





    portable_root = _portable_root()

    if portable_root is not None:

        import Utils

        cache_root = portable_root / "Runtime" / "APCache"

        cache_root.mkdir(parents=True, exist_ok=True)

        try:

            Utils.cache_path.cached_path = str(cache_root)

        except Exception:

            pass



    import slay_display
    slay_display.bootstrap()
    import slay_zhcn

    slay_zhcn.activate()

    from worlds._sc2common.bot import logger as api_logger
    api_logger.remove()
    api_logger.add(sys.stderr, level="DEBUG" if os.environ.get("SLAY_SC2_VERBOSE") == "1" else "INFO")
    import slay_mapcache
    slay_mapcache.install()
    from worlds.sc2 import client as sc2_client
    from slay_launch import configure_launch_logging
    configure_launch_logging(sc2_client.SC2Context)
    import slay_messages
    slay_messages.install_parser(sc2_client.SC2JSONtoTextParser)











    if os.environ.get("SLAY_LAUNCHER_MODE", "").lower() in {"1", "true", "yes", "on"}:

        original_run_gui = sc2_client.SC2Context.run_gui



        def _slay_run_gui_with_failure_reporting(ctx):

            original_run_gui(ctx)

            task = getattr(ctx, "ui_task", None)

            if task is None:

                raise RuntimeError("Archipelago did not create the Kivy UI task")



            def _ui_done(done_task):

                if done_task.cancelled():

                    return

                try:

                    exc = done_task.exception()

                except BaseException:

                    exc = sys.exc_info()[1]

                if exc is None:

                    return

                detail = "Kivy UI task failed:\n" + "".join(

                    traceback.format_exception(type(exc), exc, exc.__traceback__)

                )

                _write_crash_log(detail)

                print(detail, file=sys.stderr, flush=True)

                try:

                    ctx.exit_event.set()

                except Exception:

                    pass



            task.add_done_callback(_ui_done)



        sc2_client.SC2Context.run_gui = _slay_run_gui_with_failure_reporting









    if os.environ.get("SLAY_ENTRY_SMOKE", "").lower() in {"1", "true", "yes"}:

        if not callable(getattr(sc2_client, "launch", None)):

            raise RuntimeError("worlds.sc2.client.launch is missing or not callable")

        print("Slay portable entry preflight passed")

        return



    sc2_client.launch()





if __name__ == "__main__":

    try:

        main()

    except BaseException:

        detail = traceback.format_exc()

        _write_crash_log(detail)

        print(detail, file=sys.stderr, flush=True)

        raise
