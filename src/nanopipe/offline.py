"""Network boundaries shared by the CLI and stage entry points."""
import os
import subprocess
from urllib.parse import urlsplit


class OfflineError(RuntimeError):
    """A request would need a resource outside the local installation."""


def enabled():
    return os.environ.get("NANOPIPE_OFFLINE") == "1"


def require_online(resource):
    if enabled():
        raise OfflineError(f"NANOPIPE_OFFLINE=1: unavailable locally: {resource}")


def check_adapter(name, request):
    if not enabled():
        return
    if name in ("judge", "teacher"):
        url = urlsplit(request["url"])
        if url.scheme not in ("http", "https") or url.hostname not in ("127.0.0.1", "::1", "localhost"):
            require_online(f"{name} endpoint {url.hostname}")
        return

    operation = request["operation"]
    if operation == "trajectory_argv":
        runtime, image = request["engine"], request["image"]
    elif operation == "agent_argv":
        runtime, image = ["bashy", "oci"], request["config"]["image"]
    elif operation == "reward" and not request["tiny"]:
        runtime, image = os.environ.get("RLVR_CONTAINER_CMD", "podman").split(), request["image"]
    else:
        return
    # --network=none isolates a running container but does not prevent an
    # implicit pull. Check locally first, then force --pull=never at launch.
    try:
        subprocess.run([*runtime, "image", "inspect", image], check=True, timeout=15,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        raise OfflineError(f"NANOPIPE_OFFLINE=1: cannot inspect local sandbox image {image}") from exc
