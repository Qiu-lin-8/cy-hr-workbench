"""Windows-only adaptations for the local Frappe v15 demonstration process."""
import os
from pathlib import Path
import subprocess
import sys
from types import ModuleType, SimpleNamespace


def _restore_schema(verbose, target, source, user, password):
    """Install the bundled framework schema on the local demonstration DB only."""
    import frappe
    import frappe.database.mariadb.setup_db as setup

    bundled = Path(setup.__file__).with_name("framework_mariadb.sql")
    if Path(source).resolve() != bundled.resolve():
        raise ValueError("The Windows demo bootstrap accepts only the bundled Frappe schema")
    if frappe.conf.db_host not in ("localhost", "127.0.0.1") or int(frappe.conf.db_port) != 18306:
        raise ValueError("Expected the local demonstration MariaDB on port 18306")
    local = Path(__file__).resolve().parents[2] / "work/frappe15/local"
    client = next(local.glob("mariadb-*/bin/mariadb.exe"))
    args = [str(client), "--no-defaults", "--protocol=tcp", "--host=127.0.0.1",
            "--port=18306", "--default-character-set=utf8mb4", "--user=" + user,
            "--database=" + target]
    with bundled.open("rb") as schema:
        subprocess.run(args, env={**os.environ, "MYSQL_PWD": password}, stdin=schema,
                       check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    frappe.cache.delete_keys("")


def install():
    """After adding apps to sys.path, call this before frappe.init() on Windows."""
    if os.name != "nt":
        return
    # The renderer supplies OS path separators but the Jinja loader accepts only "/".
    import jinja2.loaders
    split_name = jinja2.loaders.split_template_path
    def normalize_name(template):
        return split_name(template.replace("\\", "/"))
    jinja2.loaders.split_template_path = normalize_name
    # Avoid competing Windows rotation locks between desk and site installer.
    os.environ["FRAPPE_STREAM_LOGGING"] = "1"
    if "resource" not in sys.modules:
        import psutil
        # Prepared Report only reads the peak working set in KiB.
        def usage(who):
            if who != 0:
                raise NotImplementedError("Only peak memory of this process is available")
            return SimpleNamespace(ru_maxrss=psutil.Process().memory_info().peak_wset // 1024)

        resource = ModuleType("resource")
        resource.RUSAGE_SELF = 0
        resource.getrusage = usage
        sys.modules["resource"] = resource

    import frappe
    from frappe.database.db_manager import DbManager

    # Faulthandler on Windows has no register(SIGUSR1).
    frappe._register_fault_handler = lambda: None
    DbManager.restore_database = staticmethod(_restore_schema)